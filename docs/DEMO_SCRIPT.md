# PaperTrail demo script

Living document: updated whenever the demo changes (see the change log at the end). All data is synthetic.
Sign in from the login page with the demo buttons. Reset the demo by redeploying or restarting (data reseeds).

**One-line pitch:** a payer says what a payment is for; credit posts only after the institution's own
statement matches it and a second person approves. Nothing is overwritten; corrections are new entries.

## Part 1. The normal flow (about 4 minutes)

1. **Payer (Mama Amani).** Open *Pay*. Each child shows what is owed. In the dropdown pick
   *Registration deposit* or *Clear fees*. Note the balance does **not** change after declaring: a claim is not credit.
2. **Accountant (Wanjiru) → Evidence intake → "Load sample statement" → Import.** This is the bank/M-Pesa statement CSV.
3. **Reconciliation → Run matching.** Two matches are proposed (24,000 for Amani's tuition, 3,500 for her trip).
   The accountant has no Approve button: *Needs a checker*.
4. **Checker (Otieno) → Reconciliation → Approve & post.** Credit now exists. (The proposer can never approve their own match.)
5. **Student accounts.** One row per student. Use the charge dropdown on Amani to switch between Tuition, Trip and the old exam arrears.
   Point at the registration chip (needs 60% of semester fees posted, per the AIU fee proforma) and the exam-card chip (no fees outstanding at all).
6. **Click Amani.** *Pending* shows claims not yet credited; *Posted* shows credited payments; both show who paid.

## Part 2. Anomalies (Jared's cases), in order

Run Part 1 steps 2 to 4 first so the sample statement is loaded.

| # | Anomaly | What to do | What the audience should see |
|---|---------|-----------|------------------------------|
| A | **Same statement imported twice** | Accountant: Evidence intake → load sample → Import again | Rejected: "This exact file was already imported." Nothing is credited twice. Logged in *Source log*. |
| B | **Overlapping statement (one old line, one new)** | Import the CSV below (B) | "1 new line, 1 duplicate skipped". The duplicate reference is never counted twice (database rule). |
| C | **Amount mismatch** (declared 24,000, statement 30,000) | *Review queue* → Zuri's case → note "Payer confirmed 30,000" → **Use evidence amount** → Reconciliation → Run matching → checker approves | Correction is logged (old 24,000, new 30,000, reason, who) in the *Audit log*. Nothing auto-fixed. |
| D | **Money with no declaration** (9,999 "unclaimed") | *Review queue* → unclaimed case → note "No payer identified, held for query" → **Close** | Shown as *Unassigned* in Transactions, attributed to no student, never credited. |
| E | **Overpayment** | Payer (Mama Amani) declares 80,000 on Zuri's tuition, ref `OVR9X7LP01`. Accountant imports CSV (E), runs matching | Held as *Overpayment* in the Review queue; no credit beyond the balance. |
| F | **Same reference declared twice** | Payer declares `OVR9X7LP01` again | Rejected: "already declared". Appears in *Source log*. |
| G | **Reversed transaction** | Checker → *Student accounts* → Amani → *Posted* → reason "Posted to wrong student" → **Reverse** | Row turns *Reversed: Posted to wrong student*. Balance rises again. The original credit is still there, plus a compensating entry. *Audit log* shows who and why. |
| H | **Maker cannot be checker** | As accountant, try Approve | There is no button. Hitting the URL directly gives a 403, and the denial is logged. |
| I | **Wrong role** | As checker, open Evidence intake | Hidden in the menu; direct URL shows a friendly 403 (also logged). |

CSV (B), source M-Pesa Paybill 400200:

```
provider_ref,amount,currency,paid_at
SGH7K2M9QA,24000,KES,2027-01-17
SGH7K2M9QX,5000,KES,2027-01-17
```

CSV (E), source M-Pesa Paybill 400200 (change nothing else):

```
provider_ref,amount,currency,paid_at
OVR9X7LP01,80000,KES,2027-01-17
```

Close by opening the **Audit log** and **Source log**: every step above is there, append-only, nothing deleted.

## Talking points for Jared

- No provisional posting: declared and candidate amounts never reduce a balance.
- Exact match on channel, reference and amount; anything else is a human decision.
- Reversal is a new row, never an edit. Rows are never deleted; the database refuses updates to ledger rows.
- The 60% registration minimum comes from AIU's own fee proforma invoice (S1/SEPT/26); the exam-card rule (no fees outstanding) comes from the Head of Finance's notice to all students on 2 December 2026.

## Known limits (say them first)

- Synthetic data only; not the official AIU ledger; no live M-Pesa or bank links.
- Hosted demo resets on restart (temporary database).
- A reversed payment's money is not re-allocated automatically; refund or re-posting is a later feature.

## Change log

- 2026-12-03: first version. Student page split into Pending and Posted with checker Reverse; Review queue can resolve cases
  (use evidence amount, or close with a note).
- 2026-12-05: registration minimum changed from 40% to 60% to match the AIU fee proforma invoice.
- 2026-12-05: exam card now requires every fee cleared, matching the Head of Finance notice of 2 December 2026.
