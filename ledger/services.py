"""All money logic. Views stay thin; tests call these functions directly."""
import csv
import hashlib
import io
from dataclasses import dataclass
from datetime import date, timedelta

from django.db import IntegrityError, transaction
from django.db.models import Sum

from .models import (AuditEvent, Charge, ChargeAllocation, ExceptionCase, ImportBatch, IntakeLog,
                     PayerAccess, PaymentDeclaration, PaymentEvidence, VerifiedMatch)

CHANNELS = ("mpesa", "bank")


class Refused(Exception):
    """A business-rule refusal; the message is safe to show the user."""


def audit(actor, action, obj="", old="", new="", reason="", outcome="ok"):
    AuditEvent.objects.create(actor=actor, action=action, obj=obj, old=old, new=new,
                              reason=reason, outcome=outcome)


def in_group(user, name):
    return user.groups.filter(name=name).exists()


def deny(user, action, why):
    audit(user, action, reason=why, outcome="denied")
    raise Refused(why)


# ---- balances -------------------------------------------------------------

def charge_paid(charge):
    q = charge.allocations
    credits = q.filter(kind=ChargeAllocation.CREDIT).aggregate(s=Sum("amount"))["s"] or 0
    reversals = q.filter(kind=ChargeAllocation.REVERSAL).aggregate(s=Sum("amount"))["s"] or 0
    return credits - reversals


def charge_balance(charge):
    return charge.amount - charge_paid(charge)


def current_term():
    # shortcut: the latest-starting term counts as current; add an explicit flag if terms ever overlap.
    from .models import Term
    return Term.objects.order_by("-start").first()


def registration_status(student, term):
    """Unit-registration gate: threshold% (60% per AIU proforma) of the term's full tuition, posted credit only."""
    t = Charge.objects.filter(student=student, term=term, kind=Charge.TUITION).first()
    if not t:
        return {"applicable": False, "ok": False, "need": 0, "short": 0}
    need = t.amount * term.registration_threshold_pct // 100
    return {"applicable": True, "ok": charge_paid(t) >= need, "need": need, "short": max(0, need - charge_paid(t))}


def exam_card_status(student, term):
    """Exam-card gate. AIU Head of Finance notice to all students, 2 Dec 2026: "If you have any fees
    outstanding, you will not be allowed to sit your exams." So every charge, any term, must be cleared."""
    arrears = sum(charge_balance(c) for c in student.charges.all())
    return {"ok": arrears == 0, "arrears": arrears}


@dataclass
class Option:
    purpose: str
    charge: Charge
    label: str
    suggested: int


def payment_options(student, term):
    """Dropdown content, computed from posted allocations only."""
    opts = []
    tuition = Charge.objects.filter(student=student, term=term, kind=Charge.TUITION).first()
    if tuition:
        paid, bal = charge_paid(tuition), charge_balance(tuition)
        need = max(0, tuition.amount * term.registration_threshold_pct // 100 - paid)
        if need > 0:
            opts.append(Option("registration_deposit", tuition,
                               f"Registration minimum ({term.registration_threshold_pct}%)", need))
        if bal > 0:
            opts.append(Option("clear_fees", tuition, "Clear fees (full balance)", bal))
    for c in Charge.objects.filter(student=student).exclude(kind=Charge.TUITION, term=term):
        if charge_balance(c) > 0:
            opts.append(Option("charge", c, f"{c.label} ({c.term.name})", charge_balance(c)))
    return opts


# ---- declarations ---------------------------------------------------------

def declare(user, student, charge, purpose, channel, provider_ref, amount, reference=""):
    payload = f"student={student.student_no} charge={charge.pk} {channel}:{provider_ref} KES {amount}"

    def reject(why):
        IntakeLog.objects.create(kind="declaration", actor=user, payload=payload, outcome=f"rejected: {why}")
        raise Refused(why)

    if not PayerAccess.objects.filter(user=user, student=student, status=PayerAccess.APPROVED).exists():
        IntakeLog.objects.create(kind="declaration", actor=user, payload=payload, outcome="denied: not linked")
        deny(user, "declare", "You are not linked to that student.")
    if charge.student_id != student.pk:
        reject("Charge does not belong to this student.")
    if channel not in CHANNELS:
        reject("Unsupported channel.")
    provider_ref = provider_ref.strip().upper()
    if not provider_ref.isalnum() or not 6 <= len(provider_ref) <= 20:
        reject("Transaction reference must be 6-20 letters/digits.")
    if not isinstance(amount, int) or amount <= 0:
        reject("Amount must be a positive whole number of shillings.")
    if reference:
        term = charge.term
        try:
            issued = date.fromisoformat(reference.strip()[-10:])  # reference ends with its ISO issue date
        except ValueError:
            reject("Unrecognised PaperTrail reference.")
        if date.today() > issued + timedelta(days=term.reference_validity_days):
            reject("That PaperTrail reference has expired; request a new one.")
    try:
        with transaction.atomic():
            d = PaymentDeclaration.objects.create(
                payer=user, student=student, charge=charge, purpose=purpose, channel=channel,
                provider_ref=provider_ref, amount=amount, reference=reference)
    except IntegrityError:
        reject("This transaction reference was already declared.")
    IntakeLog.objects.create(kind="declaration", actor=user, payload=payload, outcome="accepted")
    audit(user, "declare", f"declaration:{d.pk}", new=f"KES {amount:,} via {channel} · {provider_ref}")
    return d


# ---- statement import -----------------------------------------------------

@dataclass
class ImportResult:
    accepted: int = 0
    duplicates: int = 0


def import_statement(user, source, filename, text):
    if not in_group(user, "accountant"):
        deny(user, "import", "Only accountants can import statements.")
    digest = hashlib.sha256(text.encode()).hexdigest()
    if ImportBatch.objects.filter(source=source, file_sha256=digest).exists():
        IntakeLog.objects.create(kind="file", actor=user, payload=f"{filename} {digest[:12]}",
                                 outcome="rejected: file already imported")
        raise Refused("This exact file was already imported.")

    rows, errors = [], []
    reader = csv.DictReader(io.StringIO(text))
    for n, row in enumerate(reader, start=2):
        try:
            ref = row["provider_ref"].strip().upper()
            amount = int(row["amount"])
            if row.get("currency", "KES").strip() != "KES" or amount <= 0 or not ref.isalnum():
                raise ValueError
            rows.append((n, ref, amount, date.fromisoformat(row["paid_at"].strip()), ",".join(row.values())))
        except (KeyError, ValueError, AttributeError):
            errors.append(f"line {n}")
    if errors or not rows:
        IntakeLog.objects.create(kind="file", actor=user, payload=f"{filename} {digest[:12]}",
                                 outcome="rejected: bad rows " + ", ".join(errors or ["empty"]))
        raise Refused("File rejected, nothing imported. Fix: " + (", ".join(errors) or "file is empty"))

    result = ImportResult()
    with transaction.atomic():
        batch = ImportBatch.objects.create(source=source, filename=filename, file_sha256=digest,
                                           uploaded_by=user)
        for n, ref, amount, paid_at, raw in rows:
            try:
                with transaction.atomic():
                    PaymentEvidence.objects.create(batch=batch, source=source, provider_ref=ref, amount=amount,
                                                   paid_at=paid_at, line_no=n, raw_line=raw)
                result.accepted += 1
                IntakeLog.objects.create(kind="evidence_line", actor=user, payload=f"{ref} {amount}",
                                         outcome="accepted")
            except IntegrityError:
                result.duplicates += 1
                IntakeLog.objects.create(kind="evidence_line", actor=user, payload=f"{ref} {amount}",
                                         outcome="skipped: duplicate reference")
        batch.accepted, batch.duplicates = result.accepted, result.duplicates
        batch.save()
    audit(user, "import", f"batch:{batch.pk}", new=f"{filename}: {result.accepted} new, {result.duplicates} dup")
    return result


# ---- matching and posting -------------------------------------------------

def _open_case(kind, detail, declaration=None, evidence=None):
    exists = ExceptionCase.objects.filter(kind=kind, declaration=declaration, evidence=evidence,
                                          status="open").exists()
    if not exists:
        ExceptionCase.objects.create(kind=kind, detail=detail, declaration=declaration, evidence=evidence)


def propose_matches(user):
    """Exact channel+reference match. Never posts credit. Returns matches proposed."""
    if not in_group(user, "accountant"):
        deny(user, "propose_matches", "Only accountants can run matching.")
    proposed = 0
    for d in PaymentDeclaration.objects.filter(status=PaymentDeclaration.SUBMITTED):
        ev = PaymentEvidence.objects.filter(source__channel=d.channel, provider_ref=d.provider_ref,
                                            state=PaymentEvidence.IMPORTED).first()
        if ev is None:
            continue
        if ev.amount != d.amount:
            _open_case(ExceptionCase.MISMATCH,
                       f"Declared KES {d.amount} but evidence shows KES {ev.amount}", d, ev)
            continue
        if d.amount > charge_balance(d.charge):
            _open_case(ExceptionCase.OVERPAY, f"KES {d.amount} exceeds balance on {d.charge.label}", d, ev)
            continue
        VerifiedMatch.objects.create(declaration=d, evidence=ev, proposed_by=user)
        d.status, ev.state = PaymentDeclaration.MATCHED, PaymentEvidence.CLAIMED
        d.save(); ev.save()
        audit(user, "propose_match", f"declaration:{d.pk}", new=f"{d.provider_ref} · KES {d.amount:,}")
        # Evidence that arrived before its declaration was flagged unclaimed; that case is now settled.
        ExceptionCase.objects.filter(kind=ExceptionCase.UNCLAIMED, evidence=ev, status="open").update(
            status="resolved", resolution=f"claimed by declaration {d.pk} (matched automatically)")
        proposed += 1
    for ev in PaymentEvidence.objects.filter(state=PaymentEvidence.IMPORTED):
        if not PaymentDeclaration.objects.filter(channel=ev.source.channel, provider_ref=ev.provider_ref).exists():
            _open_case(ExceptionCase.UNCLAIMED, f"{ev.provider_ref} KES {ev.amount}: no declaration", None, ev)
    return proposed


def approve_match(user, match):
    if not in_group(user, "checker"):
        deny(user, "approve_match", "Only checkers can approve postings.")
    with transaction.atomic():
        match = VerifiedMatch.objects.select_for_update().get(pk=match.pk)
        if match.state != VerifiedMatch.PROPOSED:
            raise Refused("This match was already decided.")
        if match.proposed_by_id == user.pk:
            deny(user, "approve_match", "You cannot approve a match you proposed.")
        if match.declaration.amount > charge_balance(match.declaration.charge):
            raise Refused("Posting would exceed the charge balance.")
        alloc = ChargeAllocation.objects.create(
            charge=match.declaration.charge, evidence=match.evidence, match=match,
            amount=match.evidence.amount, kind=ChargeAllocation.CREDIT, created_by=user)
        match.state, match.approved_by = VerifiedMatch.APPROVED, user
        match.save()
        match.evidence.state = PaymentEvidence.POSTED
        match.evidence.save()
        match.declaration.status = PaymentDeclaration.CLOSED
        match.declaration.save()
    audit(user, "approve_match", f"match:{match.pk}", new=f"credit KES {alloc.amount:,}")
    return alloc


def reverse_allocation(user, allocation, reason):
    if not in_group(user, "checker"):
        deny(user, "reverse", "Only checkers can reverse postings.")
    if not reason.strip():
        raise Refused("A reason is required.")
    if allocation.kind != ChargeAllocation.CREDIT or hasattr(allocation, "reversed_by"):
        raise Refused("Only an un-reversed credit can be reversed.")
    rev = ChargeAllocation.objects.create(
        charge=allocation.charge, evidence=allocation.evidence, match=allocation.match,
        amount=allocation.amount, kind=ChargeAllocation.REVERSAL, reverses=allocation,
        reason=reason, created_by=user)
    audit(user, "reverse", f"allocation:{allocation.pk}", old=f"credit KES {allocation.amount}",
          new="reversed", reason=reason)
    return rev


def resolve_case(user, case, action, note):
    """Close a review case. `accept_evidence` corrects a mismatched declaration to the bank/M-Pesa figure
    (old value kept in the audit log); `close` records a decision with no money effect."""
    if not (in_group(user, "accountant") or in_group(user, "checker")):
        deny(user, "resolve_case", "Only accountants or checkers can resolve cases.")
    if case.status != "open":
        raise Refused("This case is already resolved.")
    if not note.strip():
        raise Refused("A note is required.")
    with transaction.atomic():
        if action == "accept_evidence":
            d, ev = case.declaration, case.evidence
            if case.kind != ExceptionCase.MISMATCH or d.status != PaymentDeclaration.SUBMITTED or ev.state != PaymentEvidence.IMPORTED:
                raise Refused("Only an open amount mismatch can be corrected this way.")
            audit(user, "correct_declaration", f"declaration:{d.pk}", old=f"KES {d.amount:,}",
                  new=f"KES {ev.amount:,}", reason=note)
            d.amount = ev.amount
            d.save()
        elif action != "close":
            raise Refused("Unknown action.")
        case.status, case.resolution = "resolved", f"{action}: {note}"[:300]
        case.save()
    audit(user, "resolve_case", f"case:{case.pk}", new=action, reason=note)
