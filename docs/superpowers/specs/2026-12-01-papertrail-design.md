# PaperTrail BIT 225 — Design (December core)

Status: DRAFT for approval. Author: Claude with Leon Muchunga. Date: 2026-12-01.

## Intent
Lecturer (Maranga) requires a running, tested Django prototype plus a corrected proposal. Nothing may be shown as an official balance: PaperTrail is a **simulated reconciliation demonstrator**; the AIU ERP stays authoritative. All data is synthetic. Judging focus: financial records are correct (no double credit, traceable corrections).

## Goals
1. Payer declares a payment against one student + one charge.
2. Staff import statement CSVs (M-Pesa-style, bank-style); imports are idempotent.
3. Deterministic matching of declarations to imported evidence; mismatches go to review queues.
4. Posted credit exists only after verified evidence + a checker approves. Provisional/candidate state is display-only.
5. Append-only audit trail; reversals are compensating entries.
6. Read-only reports separating Declared / Candidate / Posted amounts.
7. Executable numbered test cases covering duplicate and cross-account safety.

## Non-goals / anti-goals
Android SMS capture, cash, cheques, live APIs, RPSK, hosting, outgoing-payments tracker, a second "official" ledger, silent amount tolerance, guessing a student from phone/name/amount.

## Approach (chosen: append-only ledger)
Rows are never edited once posted; corrections are new rows pointing at the original. Balances are computed: `charge.amount − Σ(allocations) + Σ(reversals)`. Rejected: mutable balances (loses history), double-entry/event sourcing (out of scope). Payer sees one line per charge with installments collapsible.

## Data model (Django models)
- **Term** (name, start, end, `registration_threshold_pct` default 60 — from the AIU fee proforma invoice (S1/SEPT/26, "Expected Minimum Semester Payment (60%)"), applied to the term's full tuition charge only; `reference_validity_days` default 120, editable). **Student** (student_no unique, name). **Charge** (student, term, type, amount, due).
- **IntakeLog** (append-only backlog): one row for every inbound item as it arrives — each declaration submission and each statement line, including rejected, malformed and duplicate ones — with timestamp, actor/source, raw payload and outcome. Nothing is ever deleted or edited; this is what lets staff go back over every detail.
- **PayerAccess** (user, student, status requested/approved/revoked, approved_by). Payers see nothing about a student without an approved link; entering an admission number reveals nothing.
- **EvidenceSource** (name, channel, receiving_account, active). **ImportBatch** (source, file_sha256 unique per source, period_from/to, status, uploaded_by). **PaymentEvidence** (batch, source, provider_ref, amount, currency, paid_at, raw_line, line_no) — `UNIQUE(source, provider_ref)`.
- **PaymentDeclaration** (payer, student, charge, `purpose` = registration_deposit | clear_fees | charge, channel, provider_ref, amount, optional PaperTrail reference, status). The optional **PaperTrail reference** is issued bound to student + charge and goes `active → used | expired` after `reference_validity_days`; expiry only stops *new* use of the reference — the row, and every payment already made with it, is kept forever. Validation: amount>0, KES, supported channel, charge belongs to student, no malformed or duplicate ref.
- **VerifiedMatch** (declaration, evidence, proposed_by, approved_by≠proposed_by, state). **ChargeAllocation** (charge, evidence, match, amount, kind=credit|reversal, reverses→self, created_by) — `UNIQUE(evidence) WHERE kind='credit'`, amount≠0, reversal must reference a credit.
- **ExceptionCase** (type: unmatched_declaration | unclaimed_evidence | amount_mismatch | duplicate_ref | overpayment, owner, status, resolution, reason). **AuditEvent** (actor, ts, action, object, old, new, reason, request_id, outcome incl. denied).

## Status dimensions (no single overloaded status)
- Declaration: `submitted → pending_evidence → matched → closed | rejected`.
- Evidence: `imported → claimed → posted | unclaimed`.
- Allocation: `posted | reversed`.
- "Provisional" is a display flag on a candidate match; never counted in Paid.

## Matching rule (deterministic)
Match iff same provider_ref + same source scope + amount equal + currency KES + charge open. Exact only; any amount difference → `amount_mismatch` case, nothing posted. Evidence with no declaration → `unclaimed_evidence` (no student attributed). Declaration with no evidence by period end → `unmatched_declaration`. Posting runs in one DB transaction with row locks; the unique constraints are the real guard. Overpayment beyond balance → exception, never rolled to another charge.

## Imports
Reject whole file on row error (all-or-nothing) with row-level error report. Same file hash → rejected as repeat. Overlapping lines re-uploaded in a different file → skipped by the `(source, provider_ref)` constraint and reported as duplicates.

## Roles
Payer (declare, view linked students), Accountant (import, propose matches, resolve queues), Checker (approve posting/reversal; must differ from proposer), Admin (users, terms, charges, access links; cannot post credit). Denied actions are audited.

## Terms/charges and the "what are you paying" dropdown
Accountant creates a Term, then charge templates (tuition/exam/trip); one action generates a charge per student from a CSV. Old-term arrears stay separate charges.

After choosing a student, the payer picks from a dropdown computed from posted allocations only:
- **Registration deposit** — shown only while posted tuition payments < threshold% × full tuition. Suggested amount = threshold amount − posted paid. Applies to the tuition charge; the 60% is of the full fee, not of other charges.
- **Clear fees** — always shown while tuition has a balance; suggested amount = full outstanding tuition balance.
- **Each other open charge** (trip, exam, older-term arrears) with its own outstanding amount.
The suggested amount is editable (installments are allowed); `purpose` is stored on the declaration. A payment that exceeds the charge's balance still goes to the overpayment exception queue.

## Stack
Django, server-rendered templates + Bootstrap, SQLite by default, PostgreSQL via `DATABASE_URL`. Fixtures + management command seed synthetic data. Local HTTP in dev; CSRF on; HTTPS stated as a deployment requirement.

## Deliverables
Running project, migrations, fixtures, README setup, numbered test suite (pytest/Django tests) with results; four MVP modules (declarations/identity, evidence import, reconciliation & exceptions, reports/audit); revised proposal (.docx) addressing all 122 comments, scope-frozen, with ERD, state-transition table, workflow and context diagrams, regenerated TOC/List of Tables/Figures, no first person, RPSK/Android moved to future work, honest permission-pending status.

## Schedule (from lecturer's tracked text)
Done by 4 Dec: integrated workflow + negative/security tests. 11 Dec: code, setup instructions, substantially complete report. Dates taken from the lecturer's tracked text; the final defence is "December 2026", exact day not stated.

## Left to builder / my calls (marked)
Bootstrap styling; CSV column layouts for the two synthetic formats; reference format `PT-<term>-<student>-<4 chars>` (my call); 120-day reference validity (Leon's call, editable); SQLite default (my call).
