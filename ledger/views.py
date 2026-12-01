from functools import wraps

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.core.exceptions import PermissionDenied
from django.db.models import Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from . import services as s
from .models import (AuditEvent, Charge, ChargeAllocation, EvidenceSource, ExceptionCase, IntakeLog,
                     PayerAccess, PaymentDeclaration, Student, Term, VerifiedMatch)
from .seed import SAMPLE_CSV

DEMO_USERS = {"accountant": "wanjiru", "checker": "otieno", "payer": "mama_amani", "payer2": "baba_amani"}


def role(*groups):
    def deco(fn):
        @wraps(fn)
        @login_required
        def inner(request, *a, **k):
            if not request.user.groups.filter(name__in=groups).exists():
                s.audit(request.user, "access", request.path, outcome="denied")
                raise PermissionDenied
            return fn(request, *a, **k)
        return inner
    return deco


def staff_ctx(request, active):
    return {"active": active, "who": request.user.first_name or request.user.username,
            "is_checker": s.in_group(request.user, "checker"),
            "is_accountant": s.in_group(request.user, "accountant")}


def login_view(request):
    if request.user.is_authenticated:
        return redirect("home")
    return render(request, "ledger/login.html", {"demo": settings.DEMO_MODE})


def demo_login(request, who):
    if not settings.DEMO_MODE or who not in DEMO_USERS:
        raise PermissionDenied
    login(request, User.objects.get(username=DEMO_USERS[who]),
          backend="django.contrib.auth.backends.ModelBackend")
    return redirect("home")


def logout_view(request):
    logout(request)
    return redirect("login")


@login_required
def home(request):
    return redirect("pay" if s.in_group(request.user, "payer") else "desk")


# ---- payer ----------------------------------------------------------------

@role("payer")
def pay(request):
    term = Term.objects.order_by("-start").first()
    kids = []
    for acc in PayerAccess.objects.filter(user=request.user, status="approved").select_related("student"):
        st = acc.student
        charges = []
        for c in Charge.objects.filter(student=st).select_related("term").order_by("-term__start", "kind"):
            paid = s.charge_paid(c)
            allocs = c.allocations.filter(kind="credit").select_related("evidence", "match__declaration__payer")
            charges.append({
                "c": c, "paid": paid, "bal": c.amount - paid, "pct": round(100 * paid / c.amount),
                "rows": [{"a": a, "reversed": hasattr(a, "reversed_by"),
                          "by": a.match.declaration.payer.first_name} for a in allocs],
            })
        pending = PaymentDeclaration.objects.filter(student=st, status__in=["submitted", "matched"])
        kids.append({"st": st, "charges": charges, "pending": pending,
                     "options": s.payment_options(st, term)})
    return render(request, "ledger/pay.html", {"kids": kids, "who": request.user.first_name})


@role("payer")
@require_POST
def declare(request):
    st = get_object_or_404(Student, pk=request.POST.get("student"))
    try:
        purpose, charge_id = request.POST["option"].split(":")
        s.declare(request.user, st, get_object_or_404(Charge, pk=charge_id), purpose,
                  request.POST["channel"], request.POST["ref"], int(request.POST["amount"]))
        messages.success(request, "Declared. It will credit only after matching and approval.")
    except s.Refused as e:
        messages.error(request, str(e))
    except (ValueError, KeyError):
        messages.error(request, "Please complete every field with valid values.")
    return redirect("pay")


# ---- staff ----------------------------------------------------------------

def money(qs, field="amount"):
    return qs.aggregate(t=Sum(field))["t"] or 0


@role("accountant", "checker", "admin")
def desk(request):
    credits = money(ChargeAllocation.objects.filter(kind="credit"))
    reversed_ = money(ChargeAllocation.objects.filter(kind="reversal"))
    posted = credits - reversed_
    candidate = money(VerifiedMatch.objects.filter(state="proposed"), "declaration__amount")
    declared = money(PaymentDeclaration.objects.filter(status="submitted"))
    total_due = money(Charge.objects.all())
    by_kind = [(k, label, money(ChargeAllocation.objects.filter(kind="credit", charge__kind=k))
                - money(ChargeAllocation.objects.filter(kind="reversal", charge__kind=k)))
               for k, label in Charge.KINDS]
    mx = max([v for _, _, v in by_kind] + [1])
    ctx = staff_ctx(request, "desk") | {
        "posted": posted, "candidate": candidate, "declared": declared, "total_due": total_due,
        "pct": round(100 * posted / total_due) if total_due else 0,
        "bars": [(l, v, round(100 * v / mx)) for _, l, v in by_kind],
        "open_cases": ExceptionCase.objects.filter(status="open").count(),
        "pending": VerifiedMatch.objects.filter(state="proposed").count(),
        "feed": AuditEvent.objects.select_related("actor").order_by("-id")[:8],
    }
    return render(request, "ledger/desk.html", ctx)


@role("accountant")
def import_view(request):
    sources = EvidenceSource.objects.filter(active=True)
    text = SAMPLE_CSV if request.GET.get("sample") else ""
    if request.method == "POST":
        text = request.POST.get("csv", "")
        if request.FILES.get("file"):
            text = request.FILES["file"].read().decode("utf-8", "replace")
        try:
            r = s.import_statement(request.user, get_object_or_404(EvidenceSource, pk=request.POST["source"]),
                                   request.POST.get("name", "pasted.csv"), text)
            messages.success(request, f"Imported {r.accepted} new line(s); {r.duplicates} duplicate(s) skipped.")
            return redirect("matches")
        except s.Refused as e:
            messages.error(request, str(e))
    return render(request, "ledger/import.html", staff_ctx(request, "import") | {"sources": sources, "text": text})


@role("accountant", "checker")
def matches(request):
    proposed = VerifiedMatch.objects.filter(state="proposed").select_related(
        "declaration__student", "declaration__charge", "declaration__payer", "evidence")
    posted = ChargeAllocation.objects.filter(kind="credit", reversed_by__isnull=True).select_related(
        "charge__student", "evidence").order_by("-id")[:10]
    return render(request, "ledger/matches.html", staff_ctx(request, "matches") | {
        "proposed": proposed, "posted": posted, "me": request.user})


@role("accountant")
@require_POST
def run_matching(request):
    n = s.propose_matches(request.user)
    messages.success(request, f"{n} match(es) proposed. Nothing is credited until a checker approves.")
    return redirect("matches")


@role("checker")
@require_POST
def approve(request, pk):
    try:
        a = s.approve_match(request.user, get_object_or_404(VerifiedMatch, pk=pk))
        messages.success(request, f"Posted KES {a.amount:,} to {a.charge.label}.")
    except s.Refused as e:
        messages.error(request, str(e))
    return redirect("matches")


@role("checker")
@require_POST
def reverse(request, pk):
    try:
        s.reverse_allocation(request.user, get_object_or_404(ChargeAllocation, pk=pk), request.POST.get("reason", ""))
        messages.success(request, "Reversed with a compensating entry. History is kept.")
    except s.Refused as e:
        messages.error(request, str(e))
    return redirect("matches")


def table_page(request, active, title, blurb, cols, rows):
    return render(request, "ledger/table.html", staff_ctx(request, active) | {
        "title": title, "blurb": blurb, "cols": cols, "rows": rows})


@role("accountant", "checker", "admin")
def exceptions(request):
    rows = [(e.created_at, e.get_kind_display() if hasattr(e, "get_kind_display") else e.kind.replace("_", " "),
             e.detail, e.status) for e in ExceptionCase.objects.order_by("-id")]
    return table_page(request, "exceptions", "Exception queue",
                      "Unmatched declarations and unclaimed evidence are separate cases. Nothing is guessed.",
                      ["Raised", "Type", "Detail", "Status"], rows)


@role("accountant", "checker", "admin")
def audit_view(request):
    rows = [(a.created_at, a.actor.username if a.actor else "-", a.action, a.obj, a.new or a.reason, a.outcome)
            for a in AuditEvent.objects.select_related("actor").order_by("-id")[:200]]
    return table_page(request, "audit", "Audit trail",
                      "Append-only. Denied attempts are recorded too.",
                      ["When", "Actor", "Action", "Object", "Detail", "Outcome"], rows)


@role("accountant", "checker", "admin")
def intake(request):
    rows = [(i.created_at, i.kind, i.actor.username if i.actor else "-", i.payload, i.outcome)
            for i in IntakeLog.objects.select_related("actor").order_by("-id")[:200]]
    return table_page(request, "intake", "Intake backlog",
                      "Every inbound item as it arrived, including rejected and duplicate ones. Never edited or deleted.",
                      ["When", "Kind", "By", "Item", "Outcome"], rows)


@role("accountant", "checker", "admin")
def reports(request):
    rows = []
    for c in Charge.objects.select_related("student", "term").order_by("student__student_no", "-term__start"):
        paid = s.charge_paid(c)
        cand = money(VerifiedMatch.objects.filter(state="proposed", declaration__charge=c), "declaration__amount")
        decl = money(PaymentDeclaration.objects.filter(charge=c, status="submitted"))
        rows.append((c.student.name, f"{c.label} · {c.term.name}", f"{c.amount:,}", f"{decl:,}", f"{cand:,}",
                     f"{paid:,}", f"{c.amount - paid:,}"))
    return table_page(request, "reports", "Simulated balances",
                      "Declared and candidate amounts are shown apart from posted. Only posted reduces a balance.",
                      ["Student", "Charge", "Due", "Declared", "Candidate", "Posted", "Balance"], rows)
