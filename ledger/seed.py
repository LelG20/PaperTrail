"""Synthetic demo data only. Nothing here comes from AIU or any real payer."""
from datetime import date

from django.contrib.auth.models import Group, User

from . import services as s
from .models import (Charge, EvidenceSource, PayerAccess, PaymentDeclaration, Student, Term)

# Evidence lines for the "Load sample statement" button: they match the pending
# declarations below, plus one amount mismatch and one line nobody claimed.
SAMPLE_CSV = """provider_ref,amount,currency,paid_at
SGH7K2M9QA,24000,KES,2027-01-14
SGH7K2M9QB,3500,KES,2027-01-15
SGH7K2M9QC,30000,KES,2027-01-15
SGH7K2M9QD,9999,KES,2027-01-16
"""


def make_user(username, group, first):
    u, _ = User.objects.get_or_create(username=username, defaults={"first_name": first})
    u.set_unusable_password()
    u.save()
    u.groups.add(Group.objects.get_or_create(name=group)[0])
    return u


def seed():
    if Student.objects.exists():
        return
    for g in ("accountant", "checker", "payer", "admin"):
        Group.objects.get_or_create(name=g)
    acc = make_user("wanjiru", "accountant", "Wanjiru")
    chk = make_user("otieno", "checker", "Otieno")
    make_user("admin", "admin", "Admin")
    mama = make_user("mama_amani", "payer", "Grace")
    baba = make_user("baba_amani", "payer", "Peter")

    old = Term.objects.create(name="Sep-Dec 2026", start=date(2026, 9, 1), end=date(2026, 12, 15))
    term = Term.objects.create(name="Jan-Apr 2027", start=date(2027, 1, 5), end=date(2027, 4, 30))
    mpesa = EvidenceSource.objects.create(name="M-Pesa Paybill 400200", channel="mpesa", receiving_account="400200")
    EvidenceSource.objects.create(name="Equity Bank 0123", channel="bank", receiving_account="0123")

    names = ["Amani Kamau", "Zuri Kamau", "Baraka Kamau", "Neema Wekesa", "Jabari Mwangi", "Imani Njeri"]
    studs = [Student.objects.create(student_no=f"25{1190 + i}BSIT", name=n) for i, n in enumerate(names)]
    for st in studs:
        Charge.objects.create(student=st, term=term, kind="tuition", label="Tuition", amount=120000,
                              due=date(2027, 4, 30))
    Charge.objects.create(student=studs[0], term=term, kind="trip", label="Mombasa field trip", amount=3500)
    Charge.objects.create(student=studs[0], term=old, kind="exam", label="Exam fee (arrears)", amount=4000)
    for st in studs[:3]:
        for p in (mama, baba) if st is studs[0] else (mama,):
            PayerAccess.objects.create(user=p, student=st, status="approved", approved_by=acc)

    amani, zuri = studs[0], studs[1]
    tu = amani.charges.get(kind="tuition")
    ztu = zuri.charges.get(kind="tuition")

    def post(payer, stu, charge, purpose, chan, ref, amt):
        d = s.declare(payer, stu, charge, purpose, chan, ref, amt)
        csv_text = f"provider_ref,amount,currency,paid_at\n{ref},{amt},KES,2027-01-0{6 + PaymentDeclaration.objects.count() % 3}\n"
        s.import_statement(acc, mpesa, f"seed_{ref}.csv", csv_text)
        s.propose_matches(acc)
        s.approve_match(chk, d.verifiedmatch)

    # Two parents, two channels, one child: instalments by father (M-Pesa) and mother (bank).
    post(baba, amani, tu, "registration_deposit", "mpesa", "RFT4X8LP01", 48000)
    post(mama, amani, tu, "charge", "mpesa", "RFT4X8LP02", 36000)
    post(mama, zuri, ztu, "registration_deposit", "mpesa", "RFT4X8LP03", 48000)

    # Pending (declared, evidence arrives with the sample statement).
    s.declare(baba, amani, tu, "charge", "mpesa", "SGH7K2M9QA", 24000)
    s.declare(mama, amani, amani.charges.get(kind="trip"), "charge", "mpesa", "SGH7K2M9QB", 3500)
    s.declare(mama, zuri, ztu, "charge", "mpesa", "SGH7K2M9QC", 24000)  # evidence says 30,000 -> mismatch
