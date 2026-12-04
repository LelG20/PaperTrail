from datetime import date, timedelta

from django.contrib.auth.models import Group, User
from django.db import IntegrityError, transaction
from django.test import TestCase

from . import services as s
from .models import (AuditEvent, Charge, ChargeAllocation, EvidenceSource, ExceptionCase, IntakeLog, PayerAccess,
                     PaymentEvidence, Student, Term, VerifiedMatch)


def user(name, group):
    u = User.objects.create_user(name, password="x")
    u.groups.add(Group.objects.get_or_create(name=group)[0])
    return u


class Base(TestCase):
    def setUp(self):
        self.acc, self.chk, self.adm = user("acc", "accountant"), user("chk", "checker"), user("adm", "admin")
        self.payer = user("payer", "payer")
        self.term = Term.objects.create(name="T1", start=date(2027, 1, 1), end=date(2027, 4, 30))
        self.stu = Student.objects.create(student_no="S1", name="Amani")
        self.other = Student.objects.create(student_no="S2", name="Zuri")
        self.tuition = Charge.objects.create(student=self.stu, term=self.term, kind="tuition",
                                             label="Tuition", amount=100000)
        self.trip = Charge.objects.create(student=self.stu, term=self.term, kind="trip",
                                          label="Trip", amount=3000)
        PayerAccess.objects.create(user=self.payer, student=self.stu, status="approved")
        self.src = EvidenceSource.objects.create(name="MPESA", channel="mpesa", receiving_account="123")

    def declare(self, ref="QJK4ABC123", amount=40000, charge=None, purpose="registration_deposit"):
        return s.declare(self.payer, self.stu, charge or self.tuition, purpose, "mpesa", ref, amount)

    def csv(self, *rows):
        return "provider_ref,amount,currency,paid_at\n" + "\n".join(f"{r},{a},KES,2027-01-10" for r, a in rows)

    def post(self, ref="QJK4ABC123", amount=40000, **kw):
        d = self.declare(ref, amount, **kw)
        s.import_statement(self.acc, self.src, f"{ref}.csv", self.csv((ref, amount)))
        s.propose_matches(self.acc)
        return s.approve_match(self.chk, VerifiedMatch.objects.get(declaration=d))


class ModelGuards(Base):
    def test_second_credit_for_same_evidence_rejected(self):
        a = self.post()
        with self.assertRaises(IntegrityError), transaction.atomic():
            ChargeAllocation.objects.create(charge=self.tuition, evidence=a.evidence, amount=1,
                                            kind="credit", created_by=self.chk)

    def test_allocation_cannot_be_edited_or_deleted(self):
        a = self.post()
        a.amount = 1
        with self.assertRaises(RuntimeError):
            a.save()
        with self.assertRaises(RuntimeError):
            a.delete()


class Balances(Base):
    def test_balance_and_reversal(self):
        a = self.post()
        self.assertEqual(s.charge_balance(self.tuition), 60000)
        s.reverse_allocation(self.chk, a, "bounced")
        self.assertEqual(s.charge_balance(self.tuition), 100000)
        self.assertEqual(ChargeAllocation.objects.count(), 2)  # history kept

    def test_registration_option_only_until_threshold(self):
        opts = {o.purpose: o for o in s.payment_options(self.stu, self.term)}
        self.assertEqual(opts["registration_deposit"].suggested, 60000)  # 60% of 100,000
        self.assertEqual(opts["clear_fees"].suggested, 100000)
        self.post(amount=60000)
        opts = {o.purpose: o for o in s.payment_options(self.stu, self.term)}
        self.assertNotIn("registration_deposit", opts)
        self.assertEqual(opts["clear_fees"].suggested, 40000)

    def test_trip_does_not_touch_tuition(self):
        self.post("TRIP000001", 3000, charge=self.trip, purpose="charge")
        self.assertEqual(s.charge_balance(self.tuition), 100000)
        self.assertEqual(s.charge_balance(self.trip), 0)


class Declarations(Base):
    def test_unlinked_payer_refused_and_audited(self):
        with self.assertRaises(s.Refused):
            s.declare(self.payer, self.other, Charge.objects.create(
                student=self.other, term=self.term, kind="tuition", label="T", amount=5), "charge", "mpesa",
                "ABCDEF1234", 5)
        self.assertTrue(AuditEvent.objects.filter(outcome="denied").exists())

    def test_bad_inputs_rejected_and_logged(self):
        for kw in ({"amount": 0}, {"ref": "x"}):
            with self.assertRaises(s.Refused):
                self.declare(**kw)
        self.assertEqual(IntakeLog.objects.filter(outcome__startswith="rejected").count(), 2)

    def test_foreign_charge_rejected(self):
        c = Charge.objects.create(student=self.other, term=self.term, kind="exam", label="E", amount=9)
        with self.assertRaises(s.Refused):
            self.declare(charge=c)

    def test_duplicate_reference_rejected(self):
        self.declare()
        with self.assertRaises(s.Refused):
            self.declare()

    def test_expired_reference_rejected(self):
        old = (date.today() - timedelta(days=121)).isoformat()
        with self.assertRaisesMessage(s.Refused, "expired"):
            s.declare(self.payer, self.stu, self.tuition, "charge", "mpesa", "QWERTY1234", 5, f"PT-T1-S1-{old}")

    def test_valid_reference_accepted_and_garbage_refused(self):
        fresh = (date.today() - timedelta(days=119)).isoformat()
        s.declare(self.payer, self.stu, self.tuition, "charge", "mpesa", "QWERTY1235", 5, f"PT-T1-S1-{fresh}")
        with self.assertRaisesMessage(s.Refused, "Unrecognised"):
            s.declare(self.payer, self.stu, self.tuition, "charge", "mpesa", "QWERTY1236", 5, "PT-T1-S1-nonsense")


class Imports(Base):
    def test_same_file_twice_rejected_no_extra_credit(self):
        text = self.csv(("QJK4ABC123", 40000))
        s.import_statement(self.acc, self.src, "a.csv", text)
        with self.assertRaises(s.Refused):
            s.import_statement(self.acc, self.src, "a.csv", text)
        self.assertEqual(PaymentEvidence.objects.count(), 1)

    def test_overlapping_line_in_new_file_skipped_and_logged(self):
        s.import_statement(self.acc, self.src, "a.csv", self.csv(("QJK4ABC123", 40000)))
        r = s.import_statement(self.acc, self.src, "b.csv", self.csv(("QJK4ABC123", 40000), ("ZZZ9ABC123", 5)))
        self.assertEqual((r.accepted, r.duplicates), (1, 1))
        self.assertTrue(IntakeLog.objects.filter(outcome="skipped: duplicate reference").exists())

    def test_one_bad_row_rejects_whole_file(self):
        with self.assertRaises(s.Refused):
            s.import_statement(self.acc, self.src, "c.csv", self.csv(("GOOD000001", 5), ("BAD!", 5)))
        self.assertEqual(PaymentEvidence.objects.count(), 0)

    def test_payer_cannot_import(self):
        with self.assertRaises(s.Refused):
            s.import_statement(self.payer, self.src, "a.csv", self.csv(("QJK4ABC123", 1)))


class Matching(Base):
    def test_match_proposed_without_credit(self):
        self.declare()
        s.import_statement(self.acc, self.src, "a.csv", self.csv(("QJK4ABC123", 40000)))
        self.assertEqual(s.propose_matches(self.acc), 1)
        self.assertEqual(s.charge_paid(self.tuition), 0)

    def test_proposer_cannot_approve_and_admin_cannot(self):
        self.declare()
        s.import_statement(self.acc, self.src, "a.csv", self.csv(("QJK4ABC123", 40000)))
        s.propose_matches(self.acc)
        m = VerifiedMatch.objects.get()
        for who in (self.acc, self.adm):
            with self.assertRaises(s.Refused):
                s.approve_match(who, m)
        self.assertEqual(s.charge_paid(self.tuition), 0)

    def test_second_approval_refused(self):
        self.post()
        with self.assertRaises(s.Refused):
            s.approve_match(self.chk, VerifiedMatch.objects.get())
        self.assertEqual(ChargeAllocation.objects.count(), 1)

    def test_amount_mismatch_held_not_posted(self):
        self.declare(amount=40000)
        s.import_statement(self.acc, self.src, "a.csv", self.csv(("QJK4ABC123", 30000)))
        self.assertEqual(s.propose_matches(self.acc), 0)
        self.assertTrue(ExceptionCase.objects.filter(kind="amount_mismatch").exists())
        self.assertEqual(s.charge_paid(self.tuition), 0)

    def test_unclaimed_evidence_gets_case_no_student(self):
        s.import_statement(self.acc, self.src, "a.csv", self.csv(("NOBODY0001", 500)))
        s.propose_matches(self.acc)
        self.assertTrue(ExceptionCase.objects.filter(kind="unclaimed_evidence").exists())

    def test_statement_before_declaration_matches_and_closes_unclaimed_case(self):
        s.import_statement(self.acc, self.src, "a.csv", self.csv(("EARLY00001", 40000)))
        s.propose_matches(self.acc)
        self.declare("EARLY00001", 40000)
        self.assertEqual(s.propose_matches(self.acc), 1)
        case = ExceptionCase.objects.get(kind="unclaimed_evidence")
        self.assertEqual(case.status, "resolved")
        self.assertIn("claimed by declaration", case.resolution)
        self.assertEqual(s.charge_paid(self.tuition), 0)  # still needs a checker

    def test_overpayment_goes_to_exception(self):
        self.declare("OVER000001", 5000, charge=self.trip, purpose="charge")
        s.import_statement(self.acc, self.src, "a.csv", self.csv(("OVER000001", 5000)))
        self.assertEqual(s.propose_matches(self.acc), 0)
        self.assertTrue(ExceptionCase.objects.filter(kind="overpayment").exists())


class RoleAccess(Base):
    def test_checker_gets_friendly_403_on_import_and_nav_hides_it(self):
        self.client.force_login(self.chk)
        r = self.client.get("/desk/import/")
        self.assertContains(r, "Not available for your role", status_code=403)
        self.assertNotContains(self.client.get("/desk/matches/"), "Import evidence")
        self.assertTrue(AuditEvent.objects.filter(outcome="denied", action="access").exists())


class Standing(Base):
    def test_registration_and_exam_card_follow_posted_credit_only(self):
        self.assertFalse(s.registration_status(self.stu, self.term)["ok"])
        self.declare("QJK4ABC123", 60000)  # declared only: no effect
        self.assertFalse(s.registration_status(self.stu, self.term)["ok"])
        d = self.declare("QJK4ABC124", 60000)
        s.import_statement(self.acc, self.src, "a.csv", self.csv(("QJK4ABC124", 60000)))
        s.propose_matches(self.acc)
        s.approve_match(self.chk, d.verifiedmatch)
        self.assertTrue(s.registration_status(self.stu, self.term)["ok"])  # 60% of 100,000
        self.assertEqual(s.exam_card_status(self.stu, self.term)["arrears"], 43000)  # any outstanding fee blocks: 40,000 tuition + 3,000 trip

    def test_accounts_page_one_row_per_student_and_detail_page(self):
        self.client.force_login(self.acc)
        r = self.client.get("/desk/reports/")
        self.assertEqual(r.content.decode().count("data-name="), 2)
        self.assertEqual(self.client.get(f"/desk/students/{self.stu.pk}/").status_code, 200)


class Anomalies(Base):
    def test_mismatch_is_corrected_traceably_then_posts(self):
        d = self.declare("QJK4ABC200", 24000)
        s.import_statement(self.acc, self.src, "m.csv", self.csv(("QJK4ABC200", 30000)))
        s.propose_matches(self.acc)
        case = ExceptionCase.objects.get(kind="amount_mismatch")
        with self.assertRaises(s.Refused):
            s.resolve_case(self.acc, case, "accept_evidence", "")  # note required
        s.resolve_case(self.acc, case, "accept_evidence", "Payer confirmed 30,000")
        self.assertEqual(s.propose_matches(self.acc), 1)
        a = s.approve_match(self.chk, d.verifiedmatch)
        self.assertEqual(a.amount, 30000)
        ev = AuditEvent.objects.get(action="correct_declaration")
        self.assertEqual((ev.old, ev.new), ("KES 24,000", "KES 30,000"))

    def test_reversal_from_student_page_and_pending_posted_split(self):
        self.post("QJK4ABC201", 40000)
        a = ChargeAllocation.objects.get()
        self.client.force_login(self.chk)
        self.client.post(f"/desk/allocations/{a.pk}/reverse/", {"reason": "Wrong student", "next": f"/desk/students/{self.stu.pk}/"})
        r = self.client.get(f"/desk/students/{self.stu.pk}/")
        self.assertContains(r, "Reversed: Wrong student")
        self.assertEqual(s.charge_paid(self.tuition), 0)

    def test_open_redirect_is_ignored(self):
        self.post("QJK4ABC202", 1000)
        a = ChargeAllocation.objects.get()
        self.client.force_login(self.chk)
        r = self.client.post(f"/desk/allocations/{a.pk}/reverse/", {"reason": "x", "next": "//evil.example"})
        self.assertEqual(r["Location"], "/desk/matches/")


class AccessControl(Base):
    def test_anonymous_user_redirected_to_login(self):
        for url in ("/desk/", "/desk/reports/", f"/desk/students/{self.stu.pk}/", "/pay/"):
            r = self.client.get(url)
            self.assertEqual(r.status_code, 302)
            self.assertIn("/login/", r["Location"])

    def test_payer_cannot_open_staff_pages(self):
        self.client.force_login(self.payer)
        for url in ("/desk/", "/desk/reports/", f"/desk/students/{self.stu.pk}/", "/desk/audit/"):
            self.assertEqual(self.client.get(url).status_code, 403)

    def test_get_cannot_change_money(self):
        self.post("QJK4ABC300", 1000)
        a = ChargeAllocation.objects.get()
        self.client.force_login(self.chk)
        self.assertEqual(self.client.get(f"/desk/allocations/{a.pk}/reverse/").status_code, 405)
        self.assertEqual(s.charge_paid(self.tuition), 1000)
