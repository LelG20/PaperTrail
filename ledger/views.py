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
from django.utils import timezone

from .models import (AuditEvent, Charge, ChargeAllocation, EvidenceSource, ExceptionCase, IntakeLog,
                     PayerAccess, PaymentDeclaration, PaymentEvidence, Student, Term, VerifiedMatch)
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
        kids.append({"st": st, "who": person(st), "charges": charges, "pending": pending,
                     "billed": sum(c["c"].amount for c in charges), "paid": sum(c["paid"] for c in charges),
                     "owed": sum(c["bal"] for c in charges),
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


STATUS = {"posted": ("Posted", "ok"), "awaiting": ("Awaiting approval", "vi"), "held": ("Held for review", "bad"),
          "declared": ("Declared", "warn"), "reversed": ("Reversed", "mu"), "unclaimed": ("Unclaimed evidence", "bad")}


def person(st):
    if st is None:
        return {"name": "Unassigned", "no": "no declaration", "ini": "?", "hue": 215}
    return {"pk": st.pk, "name": st.name, "no": st.student_no, "ini": "".join(w[0] for w in st.name.split()[:2]).upper(),
            "hue": (st.pk * 47) % 360}


def txn_rows(student=None):
    """One row per declaration plus unclaimed evidence, newest first. Student is its own column."""
    rows = []
    decls = PaymentDeclaration.objects.select_related("student", "charge", "payer")
    for d in decls.filter(student=student) if student else decls:
        key, note, alloc, mid = "declared", "", None, None
        m = VerifiedMatch.objects.filter(declaration=d).first()
        if m and m.state == "approved":
            a = ChargeAllocation.objects.filter(match=m, kind="credit").first()
            key = "reversed" if a and hasattr(a, "reversed_by") else "posted"
            alloc = a.pk if key == "posted" else None
            if key == "reversed":
                note = "Reversed: " + a.reversed_by.reason
        elif m:
            key, mid = "awaiting", m.pk
        else:
            case = ExceptionCase.objects.filter(declaration=d, status="open").first()
            if case:
                key, note = "held", case.detail
        rows.append({"when": d.created_at, "who": person(d.student), "charge": d.charge.label,
                     "payer": d.payer.first_name, "channel": d.channel, "ref": d.provider_ref,
                     "amount": d.amount, "key": key, "label": STATUS[key][0], "tone": STATUS[key][1], "note": note,
                     "alloc": alloc, "match": mid, "proposer": m.proposed_by_id if m else None})
    for ev in ([] if student else PaymentEvidence.objects.filter(state="imported").select_related("source", "batch")):
        if not PaymentDeclaration.objects.filter(channel=ev.source.channel, provider_ref=ev.provider_ref).exists():
            rows.append({"when": ev.batch.uploaded_at, "who": person(None), "charge": "-", "payer": "-",
                         "channel": ev.source.channel, "ref": ev.provider_ref, "amount": ev.amount,
                         "key": "unclaimed", "label": "Unclaimed evidence", "tone": "bad", "note": ""})
    return sorted(rows, key=lambda r: r["when"], reverse=True)


@role("accountant", "checker", "admin")
def desk(request):
    credits = money(ChargeAllocation.objects.filter(kind="credit"))
    posted = credits - money(ChargeAllocation.objects.filter(kind="reversal"))
    candidate = money(VerifiedMatch.objects.filter(state="proposed"), "declaration__amount")
    declared = money(PaymentDeclaration.objects.filter(status="submitted"))
    billed = money(Charge.objects.all())
    pct = lambda v: round(100 * v / billed, 1) if billed else 0
    decl_total = PaymentDeclaration.objects.count()
    decl_ok = PaymentDeclaration.objects.filter(status__in=["matched", "closed"]).count()
    ev_total = PaymentEvidence.objects.count()
    ev_claimed = PaymentEvidence.objects.exclude(state="imported").count()
    term, studs = s.current_term(), list(Student.objects.all())
    reg_rate = round(100 * sum(s.registration_status(x, term)["ok"] for x in studs) / len(studs)) if studs else 0
    card_rate = round(100 * sum(s.exam_card_status(x, term)["ok"] for x in studs) / len(studs)) if studs else 0
    ctx = staff_ctx(request, "desk") | {
        "title": "Dashboard", "posted": posted, "candidate": candidate, "declared": declared, "billed": billed,
        "outstanding": max(billed - posted - candidate - declared, 0),
        "p_posted": pct(posted), "p_cand": pct(candidate), "p_decl": pct(declared),
        "p_out": round(max(100 - pct(posted) - pct(candidate) - pct(declared), 0), 1),
        "collected": round(pct(posted)),
        "open_cases": ExceptionCase.objects.filter(status="open").count(),
        "pending": VerifiedMatch.objects.filter(state="proposed").count(),
        "match_rate": round(100 * decl_ok / decl_total) if decl_total else 0,
        "claim_rate": round(100 * ev_claimed / ev_total) if ev_total else 0,
        "rows": txn_rows()[:6], "reg_rate": reg_rate, "card_rate": card_rate,
        "feed": [{"who": a.actor.username if a.actor else "system", "what": a.action.replace("_", " "),
                  "detail": a.new or a.reason, "denied": a.outcome == "denied"}
                 for a in AuditEvent.objects.select_related("actor").order_by("-id")[:6]],
    }
    return render(request, "ledger/desk.html", ctx)


@role("accountant", "checker", "admin")
def transactions(request):
    rows = txn_rows()
    counts = {k: sum(1 for r in rows if r["key"] == k) for k in STATUS}
    sel = request.GET.get("status", "all")
    if sel in STATUS:
        rows = [r for r in rows if r["key"] == sel]
    return render(request, "ledger/transactions.html", staff_ctx(request, "transactions") | {
        "title": "Transactions", "rows": rows, "counts": counts, "sel": sel, "statuses": STATUS,
        "all_count": sum(counts.values()), "total": sum(r["amount"] for r in rows)})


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
    return render(request, "ledger/import.html", staff_ctx(request, "import") | {
        "title": "Evidence intake", "blurb": "Import a statement CSV. The same file or transaction code can never be counted twice, and one bad row rejects the whole file.",
        "sources": sources, "text": text})


@role("accountant", "checker")
def matches(request):
    proposed = VerifiedMatch.objects.filter(state="proposed").select_related(
        "declaration__student", "declaration__charge", "declaration__payer", "evidence")
    posted = ChargeAllocation.objects.filter(kind="credit", reversed_by__isnull=True).select_related(
        "charge__student", "evidence").order_by("-id")[:10]
    return render(request, "ledger/matches.html", staff_ctx(request, "matches") | {
        "title": "Reconciliation", "blurb": "Maker proposes, checker approves. Credit exists only after both.", "proposed": proposed, "posted": posted, "me": request.user})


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
    return back(request, "matches")


@role("checker")
@require_POST
def reverse(request, pk):
    try:
        s.reverse_allocation(request.user, get_object_or_404(ChargeAllocation, pk=pk), request.POST.get("reason", ""))
        messages.success(request, "Reversed with a compensating entry. History is kept.")
    except s.Refused as e:
        messages.error(request, str(e))
    return back(request, "matches")


def back(request, default):
    nxt = request.POST.get("next", "")
    return redirect(nxt if nxt.startswith("/desk/") and not nxt.startswith("//") else default)


def when(x):
    return timezone.localtime(x).strftime("%d %b %Y, %H:%M")


def table_page(request, active, title, blurb, cols, rows, mono=()):
    return render(request, "ledger/table.html", staff_ctx(request, active) | {
        "title": title, "blurb": blurb, "cols": cols, "rows": rows, "mono": mono})


@role("accountant", "checker", "admin")
def exceptions(request):
    qs = ExceptionCase.objects.select_related("declaration__student", "declaration__payer", "evidence").order_by("status", "-id")
    return render(request, "ledger/exceptions.html", staff_ctx(request, "exceptions") | {
        "title": "Review queue", "cases": [{"e": e, "label": e.kind.replace("_", " ").capitalize(), "who": person(e.declaration.student if e.declaration else None)}
                                           for e in qs],
        "blurb": "Unmatched declarations and unclaimed evidence are separate cases. Nothing is guessed; every decision is logged."})


@role("accountant", "checker")
@require_POST
def resolve(request, pk):
    try:
        s.resolve_case(request.user, get_object_or_404(ExceptionCase, pk=pk), request.POST.get("action", ""),
                       request.POST.get("note", ""))
        messages.success(request, "Case resolved and logged. Run matching to pick up any correction.")
    except s.Refused as e:
        messages.error(request, str(e))
    return redirect("exceptions")


@role("accountant", "checker", "admin")
def audit_view(request):
    rows = [(when(a.created_at), a.actor.username if a.actor else "system", a.action.replace("_", " "), a.obj,
             a.new or a.reason, a.outcome) for a in AuditEvent.objects.select_related("actor").order_by("-id")[:200]]
    return table_page(request, "audit", "Audit log",
                      "Append-only record of every change. Denied attempts are recorded too.",
                      ["When", "Actor", "Action", "Object", "Detail", "Outcome"], rows, mono=(3,))


@role("accountant", "checker", "admin")
def intake(request):
    rows = [(when(i.created_at), i.kind.replace("_", " "), i.actor.username if i.actor else "system", i.payload,
             i.outcome) for i in IntakeLog.objects.select_related("actor").order_by("-id")[:200]]
    return table_page(request, "intake", "Source log",
                      "Every inbound item as it arrived, including rejected and duplicate ones. Never edited or deleted.",
                      ["Received", "Kind", "By", "Item", "Outcome"], rows, mono=(3,))


def student_summary(st, term):
    """Everything the accounts page and profile need, one student at a time."""
    charges = []
    for c in st.charges.select_related("term").order_by("-term__start", "kind"):
        paid = s.charge_paid(c)
        charges.append({"id": c.pk, "label": c.label, "term": c.term.name, "kind": c.kind, "billed": c.amount,
                        "paid": paid, "owed": c.amount - paid, "pct": round(100 * paid / c.amount),
                        "current": c.term_id == term.pk})
    billed, paid = sum(c["billed"] for c in charges), sum(c["paid"] for c in charges)
    reg, card = s.registration_status(st, term), s.exam_card_status(st, term)
    pending = PaymentDeclaration.objects.filter(student=st, status__in=["submitted", "matched"])
    return {"st": st, "who": person(st), "charges": charges, "billed": billed, "paid": paid, "owed": billed - paid,
            "pct": round(100 * paid / billed) if billed else 0, "reg": reg, "card": card,
            "pending": money(pending), "pending_n": pending.count(), "threshold": term.registration_threshold_pct}


@role("accountant", "checker", "admin")
def reports(request):
    term = s.current_term()
    rows = [student_summary(st, term) for st in Student.objects.order_by("student_no")]
    summary = {"n": len(rows), "reg": sum(r["reg"]["ok"] for r in rows), "card": sum(r["card"]["ok"] for r in rows),
               "owed": sum(r["owed"] for r in rows)}
    return render(request, "ledger/accounts.html", staff_ctx(request, "reports") | {
        "title": "Student accounts", "term": term, "rows": rows, "summary": summary,
        "blurb": "One row per student. Pick a charge to see just that balance. Only posted payments count."})


@role("accountant", "checker", "admin")
def student_view(request, pk):
    st = get_object_or_404(Student, pk=pk)
    sm = student_summary(st, s.current_term())
    payers = PayerAccess.objects.filter(student=st, status="approved").select_related("user")
    rows = txn_rows(student=st)
    return render(request, "ledger/student.html", staff_ctx(request, "reports") | {
        "title": st.name, "blurb": f"{st.student_no} · {st.programme_name} · Year {st.year}", "sm": sm,
        "payers": payers, "term": s.current_term(), "me": request.user,
        "pending": [r for r in rows if r["key"] in ("declared", "awaiting", "held")],
        "posted": [r for r in rows if r["key"] in ("posted", "reversed")]})
