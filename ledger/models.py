from django.conf import settings
from django.db import models
from django.db.models import Q, UniqueConstraint


class AppendOnly(models.Model):
    """Rows can be created but never changed or removed (audit / ledger integrity)."""

    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        if self.pk is not None and not self._state.adding:
            raise RuntimeError(f"{type(self).__name__} is append-only")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise RuntimeError(f"{type(self).__name__} is append-only")


class Term(models.Model):
    name = models.CharField(max_length=60, unique=True)
    start = models.DateField()
    end = models.DateField()
    # AIU fee proforma (S1/SEPT/26): "Expected Minimum Semester Payment (60%)" of full semester fees.
    registration_threshold_pct = models.PositiveSmallIntegerField(default=60)
    reference_validity_days = models.PositiveSmallIntegerField(default=120)

    def __str__(self):
        return self.name


# Synthetic programme codes for the demo; replace with the real list once Finance supplies it.
PROGRAMMES = {"BSIT": "BSc Information Technology", "BBIT": "BSc Business Information Technology"}


class Student(models.Model):
    student_no = models.CharField(max_length=20, unique=True)
    name = models.CharField(max_length=100)
    programme = models.CharField(max_length=8, default="BSIT")
    year = models.PositiveSmallIntegerField(default=1)

    @property
    def programme_name(self):
        return PROGRAMMES.get(self.programme, self.programme)

    def __str__(self):
        return f"{self.name} ({self.student_no})"


class Charge(models.Model):
    TUITION, EXAM, TRIP, OTHER = "tuition", "exam", "trip", "other"
    KINDS = [(TUITION, "Tuition"), (EXAM, "Exam"), (TRIP, "Trip"), (OTHER, "Other")]
    student = models.ForeignKey(Student, on_delete=models.PROTECT, related_name="charges")
    term = models.ForeignKey(Term, on_delete=models.PROTECT)
    kind = models.CharField(max_length=10, choices=KINDS)
    label = models.CharField(max_length=80)
    amount = models.PositiveIntegerField()
    due = models.DateField(null=True, blank=True)

    class Meta:
        constraints = [models.CheckConstraint(condition=Q(amount__gt=0), name="charge_amount_positive")]

    def __str__(self):
        return f"{self.student.student_no} {self.label}"


class PayerAccess(models.Model):
    REQUESTED, APPROVED, REVOKED = "requested", "approved", "revoked"
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    student = models.ForeignKey(Student, on_delete=models.CASCADE)
    status = models.CharField(max_length=10, default=REQUESTED)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                    on_delete=models.SET_NULL, related_name="+")

    class Meta:
        unique_together = [("user", "student")]


class EvidenceSource(models.Model):
    name = models.CharField(max_length=60, unique=True)
    channel = models.CharField(max_length=20)  # mpesa | bank
    receiving_account = models.CharField(max_length=40)
    active = models.BooleanField(default=True)

    def __str__(self):
        return self.name


class ImportBatch(models.Model):
    source = models.ForeignKey(EvidenceSource, on_delete=models.PROTECT)
    filename = models.CharField(max_length=200)
    file_sha256 = models.CharField(max_length=64)
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    uploaded_at = models.DateTimeField(auto_now_add=True)
    accepted = models.PositiveIntegerField(default=0)
    duplicates = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [UniqueConstraint(fields=["source", "file_sha256"], name="uniq_file_per_source")]


class PaymentEvidence(models.Model):
    IMPORTED, CLAIMED, POSTED = "imported", "claimed", "posted"
    batch = models.ForeignKey(ImportBatch, on_delete=models.PROTECT)
    source = models.ForeignKey(EvidenceSource, on_delete=models.PROTECT)
    provider_ref = models.CharField(max_length=40)
    amount = models.PositiveIntegerField()
    currency = models.CharField(max_length=3, default="KES")
    paid_at = models.DateField()
    line_no = models.PositiveIntegerField()
    raw_line = models.TextField()
    state = models.CharField(max_length=10, default=IMPORTED)

    class Meta:
        constraints = [
            UniqueConstraint(fields=["source", "provider_ref"], name="uniq_evidence_ref_per_source"),
            models.CheckConstraint(condition=Q(amount__gt=0), name="evidence_amount_positive"),
        ]


class PaymentDeclaration(models.Model):
    SUBMITTED, MATCHED, CLOSED, REJECTED = "submitted", "matched", "closed", "rejected"
    payer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    student = models.ForeignKey(Student, on_delete=models.PROTECT)
    charge = models.ForeignKey(Charge, on_delete=models.PROTECT)
    purpose = models.CharField(max_length=20)  # registration_deposit | clear_fees | charge
    channel = models.CharField(max_length=20)
    provider_ref = models.CharField(max_length=40)
    amount = models.PositiveIntegerField()
    reference = models.CharField(max_length=40, blank=True)
    status = models.CharField(max_length=10, default=SUBMITTED)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            UniqueConstraint(fields=["channel", "provider_ref"], name="uniq_declared_ref_per_channel"),
            models.CheckConstraint(condition=Q(amount__gt=0), name="declaration_amount_positive"),
        ]


class VerifiedMatch(models.Model):
    PROPOSED, APPROVED, REJECTED = "proposed", "approved", "rejected"
    declaration = models.OneToOneField(PaymentDeclaration, on_delete=models.PROTECT)
    evidence = models.OneToOneField(PaymentEvidence, on_delete=models.PROTECT)
    proposed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                    on_delete=models.PROTECT, related_name="+")
    state = models.CharField(max_length=10, default=PROPOSED)
    created_at = models.DateTimeField(auto_now_add=True)


class ChargeAllocation(AppendOnly):
    CREDIT, REVERSAL = "credit", "reversal"
    charge = models.ForeignKey(Charge, on_delete=models.PROTECT, related_name="allocations")
    evidence = models.ForeignKey(PaymentEvidence, on_delete=models.PROTECT)
    match = models.ForeignKey(VerifiedMatch, on_delete=models.PROTECT, null=True)
    amount = models.PositiveIntegerField()
    kind = models.CharField(max_length=10)
    reverses = models.OneToOneField("self", null=True, blank=True, on_delete=models.PROTECT,
                                    related_name="reversed_by")
    reason = models.CharField(max_length=200, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            # One posting per evidence item, enforced by the database.
            UniqueConstraint(fields=["evidence"], condition=Q(kind="credit"), name="one_credit_per_evidence"),
            models.CheckConstraint(condition=Q(amount__gt=0), name="allocation_amount_positive"),
        ]


class ExceptionCase(models.Model):
    UNMATCHED_DECL, UNCLAIMED, MISMATCH, DUPLICATE, OVERPAY = (
        "unmatched_declaration", "unclaimed_evidence", "amount_mismatch", "duplicate_ref", "overpayment")
    kind = models.CharField(max_length=30)
    declaration = models.ForeignKey(PaymentDeclaration, null=True, blank=True, on_delete=models.PROTECT)
    evidence = models.ForeignKey(PaymentEvidence, null=True, blank=True, on_delete=models.PROTECT)
    detail = models.CharField(max_length=300)
    status = models.CharField(max_length=10, default="open")  # open | resolved
    resolution = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


class AuditEvent(AppendOnly):
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)
    action = models.CharField(max_length=60)
    obj = models.CharField(max_length=120, blank=True)
    old = models.CharField(max_length=200, blank=True)
    new = models.CharField(max_length=200, blank=True)
    reason = models.CharField(max_length=200, blank=True)
    outcome = models.CharField(max_length=10, default="ok")  # ok | denied


class IntakeLog(AppendOnly):
    """Backlog of every inbound item, including rejected and duplicate ones."""
    created_at = models.DateTimeField(auto_now_add=True)
    kind = models.CharField(max_length=20)  # declaration | evidence_line | file
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT)
    payload = models.TextField()
    outcome = models.CharField(max_length=60)
