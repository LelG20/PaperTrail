# PaperTrail Core Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans (native, inline). Steps use checkbox syntax.

**Goal:** A running Django prototype of declaration → CSV import → exact matching → maker/checker posting → reports/audit, with a styled accountant and payer UI deployed as a demo on Vercel.

**Architecture:** One Django app `ledger`. All money logic lives in `ledger/services.py` (views stay thin) so tests hit it directly. Append-only allocations; balances computed. Demo on Vercel runs Django WSGI with SQLite in `/tmp`, migrated and seeded on cold start (writes are ephemeral — demo only).

**Tech Stack:** Python 3.13, Django 5.x, SQLite (PostgreSQL via `DATABASE_URL` is NOT implemented in this pass), server-rendered templates, one inlined CSS file, no JS build.

**Spec:** `docs/superpowers/specs/2026-12-01-papertrail-design.md`

## Global Constraints
- Currency KES only; amounts are positive integers (whole shillings) — `shortcut: no cents, upgrade if Finance needs them`.
- Synthetic data only; UI labelled "Simulated — not the official AIU ledger".
- Posted credit only via `approve_match`; proposer ≠ approver; Admin cannot approve.
- `UNIQUE(source, provider_ref)` on evidence; `UNIQUE(evidence)` on credit allocations (DB-level).
- Allocations/AuditEvent/IntakeLog are never updated or deleted (model `save`/`delete` guards).
- Registration threshold default 40% of full tuition; reference validity default 120 days (both on Term).

## Review Focus
- Same CSV uploaded twice → second is rejected, zero extra credit.
- Same provider_ref in a different file → skipped as duplicate, logged in IntakeLog.
- Amount differs from declaration → `amount_mismatch` case, nothing posted.
- Payer enters a student they are not linked to → refused and audited.
- Approving twice / concurrently → one credit only.
- Overpayment beyond balance → exception, not posted.

---

### Task 1: Project + models
**Files:** Create `manage.py`, `papertrail/{settings,urls,wsgi}.py`, `ledger/{models,admin}.py`, `ledger/tests.py`
**Produces:** models Term, Student, Charge, PayerAccess, EvidenceSource, ImportBatch, PaymentEvidence, PaymentDeclaration, VerifiedMatch, ChargeAllocation, ExceptionCase, AuditEvent, IntakeLog exactly as in the spec; roles via Django Groups `accountant`, `checker`, `payer`, `admin`.
- [ ] Write `test_second_credit_for_same_evidence_rejected` (IntegrityError) and `test_allocation_cannot_be_edited_or_deleted`.
- [ ] Run → FAIL. Implement models with the constraints; `ChargeAllocation/AuditEvent/IntakeLog` raise on update/delete. Run → PASS. Commit.

### Task 2: Services — balances and payment options
**Consumes:** Task 1 models. **Produces:** `charge_paid(charge)->int`, `charge_balance(charge)->int`, `payment_options(student, term)->list[Option(purpose, charge, label, suggested)]`.
- [ ] Tests: balance = amount − credits + reversals; 40% option appears only while posted tuition < 40% of full tuition with suggested = threshold − paid; `clear_fees` always present with suggested = outstanding; trip charge listed separately and never affects tuition.
- [ ] Implement; run; commit.

### Task 3: Services — declare + import
**Produces:** `declare(user, student, charge, purpose, channel, provider_ref, amount, reference=None)->PaymentDeclaration`; `import_statement(user, source, filename, text)->ImportResult(accepted, duplicates, errors)`.
- [ ] Tests: unlinked payer refused + audited; non-positive amount / foreign charge / duplicate ref rejected and in IntakeLog; expired PaperTrail reference rejected; same file hash rejected; overlapping line in new file skipped; one bad row rejects whole file with row errors.
- [ ] Implement CSV columns `provider_ref,amount,currency,paid_at`; run; commit.

### Task 3b: Matching, approval, reversal
**Produces:** `propose_matches(user)->int`, `approve_match(user, match)->ChargeAllocation`, `reverse_allocation(user, allocation, reason)->ChargeAllocation`.
- [ ] Tests: exact ref+amount → match proposed (no credit); approver==proposer refused; admin refused; approve posts one credit in a transaction; second approve is a no-op error; amount mismatch → ExceptionCase; unclaimed evidence → ExceptionCase; overpayment → exception; reversal creates compensating row and balance returns.
- [ ] Implement with `transaction.atomic` + `select_for_update`; run; commit.

### Task 4: UI (accountant + payer) and seed
**Files:** `ledger/{views,urls,seed}.py`, `ledger/templates/ledger/*.html` (base with inlined CSS), `ledger/management/commands/seed_demo.py`
- [ ] Pages: login with demo-role buttons; payer dashboard (children cards, per-charge progress, installments, dropdown declare form); accountant dashboard (KPIs Declared/Candidate/Posted, activity feed), import page, match queue (propose/approve), exceptions, audit log, reports.
- [ ] Style: dark glass finance look, neon accents, SVG ring/bar charts; no JS libs. Smoke test: every page returns 200 for its role and 403 for others.
- [ ] Seed: 2 terms, 6 students, 2 payers (one with two children), sources, sample CSVs. Commit.

### Task 5: Vercel demo
**Files:** `api/index.py`, `vercel.json`, `requirements.txt`, `README.md`
- [ ] `api/index.py` sets `DATABASE_PATH=/tmp/db.sqlite3`, migrates+seeds if empty, exports WSGI `app`. `vercel.json` rewrites `/(.*)` → `/api/index`.
- [ ] Deploy with the Vercel CLI/MCP; verify the live URL returns 200 and a demo login works. Commit.

## Self-review
Spec coverage: models/constraints (T1), balances + dropdown (T2), validation/idempotent import/intake log (T3), matching/maker-checker/reversal/exceptions (T3b), roles/reports/audit UI (T4), local setup + demo (T5). Not in this pass: PostgreSQL switch, term-generation CSV UI, proposal rewrite, ERD/state diagrams, numbered test-case report — tracked as next plan.
