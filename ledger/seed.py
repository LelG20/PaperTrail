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

    # Synthetic cohort (AIU-style programmes/years). Numbers are invented; none belongs to a real student.
    cohort = [
        ("260101BSIT", "Amani Kamau", "BSIT", 2), ("260102BBIT", "Zuri Kamau", "BBIT", 1),
        ("260103BSIT", "Baraka Kamau", "BSIT", 3), ("260104BBIT", "Neema Wekesa", "BBIT", 2),
        ("260105BSIT", "Jabari Mwangi", "BSIT", 4), ("260106BBIT", "Imani Njeri", "BBIT", 3),
        ("260107BSIT", "Kevin Mwangi", "BSIT", 1), ("260108BSIT", "Faith Njeri", "BSIT", 2),
        ("260109BBIT", "Daniel Otieno", "BBIT", 1), ("260110BBIT", "Mercy Achieng", "BBIT", 4),
        ("260111BSIT", "Brian Kiprop", "BSIT", 3), ("260112BBIT", "Ruth Chebet", "BBIT", 2),
    ]
    S = {n.split()[0]: Student.objects.create(student_no=no, name=n, programme=pg, year=y)
         for no, n, pg, y in cohort}
    for st in S.values():
        Charge.objects.create(student=st, term=term, kind="tuition", label="Tuition", amount=120000,
                              due=date(2027, 4, 30))
    Charge.objects.create(student=S["Amani"], term=term, kind="trip", label="Mombasa field trip", amount=3500)
    Charge.objects.create(student=S["Amani"], term=old, kind="exam", label="Exam fee (arrears)", amount=4000)
    Charge.objects.create(student=S["Mercy"], term=old, kind="exam", label="Exam fee (arrears)", amount=4000)
    Charge.objects.create(student=S["Neema"], term=old, kind="other", label="Library fine", amount=2500)

    njeri = make_user("mama_njeri", "payer", "Lucy")
    mwangi = make_user("baba_mwangi", "payer", "Samuel")
    fund = make_user("mission_fund", "payer", "Hope Mission Fund")
    links = [(mama, "Amani"), (baba, "Amani"), (mama, "Zuri"), (mama, "Baraka"), (njeri, "Imani"),
             (njeri, "Faith"), (mwangi, "Jabari"), (mwangi, "Kevin"), (fund, "Ruth"), (fund, "Mercy"), (njeri, "Neema"), (mwangi, "Brian")]
    for p, n in links:
        PayerAccess.objects.create(user=p, student=S[n], status="approved", approved_by=acc)

    bank = EvidenceSource.objects.get(channel="bank")
    n = [0]

    def post(payer, name, amt, chan="mpesa", purpose="charge"):
        st = S[name]
        ch = st.charges.get(kind="tuition")
        n[0] += 1
        ref = f"RFT4X8{n[0]:04d}"
        d = s.declare(payer, st, ch, purpose, chan, ref, amt)
        csv_text = f"provider_ref,amount,currency,paid_at\n{ref},{amt},KES,2027-01-{6 + n[0] % 20:02d}\n"
        s.import_statement(acc, mpesa if chan == "mpesa" else bank, f"seed_{ref}.csv", csv_text)
        s.propose_matches(acc)
        s.approve_match(chk, d.verifiedmatch)

    # Two parents, two payments, one child (and instalments), then a spread of states.
    post(baba, "Amani", 48000, purpose="registration_deposit")
    post(mama, "Amani", 36000)
    post(mama, "Zuri", 48000, purpose="registration_deposit")
    post(fund, "Mercy", 48000, "bank", "registration_deposit")
    post(njeri, "Imani", 60000, "bank")
    post(mwangi, "Jabari", 120000, "bank")
    post(mwangi, "Kevin", 120000)
    post(njeri, "Faith", 96000)
    post(fund, "Ruth", 120000, "bank")
    post(njeri, "Neema", 30000)
    post(mwangi, "Brian", 24000)

    # Pending (declared, evidence arrives with the sample statement).
    tu, ztu = S["Amani"].charges.get(kind="tuition"), S["Zuri"].charges.get(kind="tuition")
    s.declare(baba, S["Amani"], tu, "charge", "mpesa", "SGH7K2M9QA", 24000)
    s.declare(mama, S["Amani"], S["Amani"].charges.get(kind="trip"), "charge", "mpesa", "SGH7K2M9QB", 3500)
    s.declare(mama, S["Zuri"], ztu, "charge", "mpesa", "SGH7K2M9QC", 24000)  # evidence says 30,000 -> mismatch
