# Lecturer Technical Gaps Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Close every *technical* gap Jared's 122 review comments expose (writing-only comments are out of scope here), so the revised proposal can report each as implemented and tested.

**Architecture:** Same Django app. All money and access rules go in `ledger/services.py` and are tested there; views stay thin; every state change writes `audit(...)`; every inbound item writes `IntakeLog`. New behaviour reuses the existing declare → import → propose → approve pipeline instead of adding parallel paths.

**Tech Stack:** Python 3.13, Django 5.2, SQLite (default) / PostgreSQL via `DATABASE_URL`, server-rendered templates, no JS build.

**Spec:** `docs/superpowers/specs/2026-12-01-papertrail-design.md` plus the reviewed proposal's comments (comment numbers cited per task as `C<n>`; extracted list in the session scratchpad `rev/comments.txt`).

## Global Constraints

- No provisional posting: only `approve_match` creates a credit `ChargeAllocation`. Nothing in this plan may credit directly.
- Ledger rows (`ChargeAllocation`, `AuditEvent`, `IntakeLog`) stay append-only; corrections are new rows.
- Maker ≠ checker: anything that leads to a credit is proposed by an accountant and approved by a different checker.
- Synthetic data only. Never use 251191BSIT (Leon's real number) in fixtures or seed.
- Every refusal raises `services.Refused` with a message safe to show the user; denials call `deny(...)` so they are audited.
- Every task ends with `python manage.py test ledger` green and a commit ending with the two attribution trailer lines from the session.
- Payer-facing responses must not reveal whether a student number exists (C65, C79).

## Review Focus

- A payer guessing student numbers must get the same response for real and fake numbers → Task 2 test `test_link_request_does_not_reveal_existence`.
- A reference issued for one student/charge used on another must be refused, not silently re-bound → Task 1 test `test_reference_bound_to_student_and_charge`.
- An accountant attributing unclaimed money must not be able to approve their own attribution → Task 3 test `test_attribution_needs_a_different_checker`.
- Re-uploading the same charges file must not create duplicate charges → Task 4 test `test_same_charge_file_twice_refused`.
- An import interrupted part-way must leave nothing behind → Task 5 test `test_interrupted_import_leaves_nothing`.

---

### Task 1: Payment references (fix expiry bug, issue and bind references) — C37, C64

Current bug: `declare()` parses expiry with `reference.rsplit("-", 1)[-1]`, which yields `"05"` for any ISO date, so every reference is refused as "Unrecognised"; TC-10 passes for the wrong reason.

**Decisions:** references are rows, not parsed strings. Format `PT` + 8 chars from `ABCDEFGHJKLMNPQRSTUVWXYZ23456789` (e.g. `PT7K3M9QX2`; no 0/O/1/I). Bound to one student + one charge. Valid until `issued_at + term.reference_validity_days` (default 120). Reusable for that student+charge until expiry (instalments). Optional: omitting it is allowed. Using it with a different student or charge is refused with "This reference belongs to a different student or charge."

**Files:**
- Modify: `ledger/models.py` (add `PaymentReference`), new migration
- Modify: `ledger/services.py` (`issue_reference`, rewrite reference block in `declare`)
- Modify: `ledger/views.py` (`pay`: "Get reference" POST; `declare`: pass `reference`), `papertrail/urls.py`
- Modify: `ledger/templates/ledger/pay.html` (reference button + optional field)
- Test: `ledger/tests.py` (class `References`; rewrite `test_expired_reference_rejected`)

**Interfaces:**
- Produces: `PaymentReference(code: CharField(12, unique), student FK, charge FK, issued_by FK user, issued_at DateTimeField(auto_now_add), expires_on DateField)`
- Produces: `issue_reference(user, student, charge) -> PaymentReference` (requires approved `PayerAccess`, else `deny`)
- Produces: URL `pay/reference/` name `reference` (POST: `student`, `option`)

- [ ] **Step 1: Write failing tests** in `class References(Base)`:
  - `test_issue_and_use_reference`: `r = s.issue_reference(self.payer, self.stu, self.tuition)`; `assert re.fullmatch(r"PT[A-HJ-NP-Z2-9]{8}", r.code)`; `assert r.expires_on == date.today() + timedelta(days=120)`; `self.declare(..., reference=r.code)` succeeds (add `reference=""` kwarg to `Base.declare`).
  - `test_reference_reusable_for_instalments`: two declarations with different provider refs and the same code both succeed.
  - `test_reference_bound_to_student_and_charge`: using `r.code` with `charge=self.trip` raises `Refused` with "different student or charge".
  - `test_expired_reference_rejected` (rewrite): create reference, set `expires_on = date.today() - timedelta(days=1)` via `.update()`, declare → `Refused` containing "expired".
  - `test_unknown_reference_rejected`: `reference="PTZZZZZZZZ"` → `Refused` containing "Unrecognised".
  - `test_unlinked_payer_cannot_issue`: `s.issue_reference(self.payer, self.other, ...)` → `Refused`; denied `AuditEvent` exists.
- [ ] **Step 2:** `python manage.py test ledger.tests.References` → FAIL (no `issue_reference`).
- [ ] **Step 3:** Add model + migration (`makemigrations ledger`); implement `issue_reference` with `secrets.choice`, retry on `IntegrityError` up to 5 times; audit `issue_reference`. In `declare`, replace the date-parsing block with a lookup by `code=reference.strip().upper()` and the three refusals above (each via the existing `reject()` so it is logged in `IntakeLog`).
- [ ] **Step 4:** Payer UI: per child, a small form "Get a payment reference" posting `student` + selected `option` to `reference`; show the latest unexpired code per charge with its expiry date; add optional `<input name="reference">` to the declare form. View passes `request.POST.get("reference", "")` to `s.declare`.
- [ ] **Step 5:** Full suite green → commit `feat: issued payment references bound to student and charge; fix expiry check`.

### Task 2: Payer linking workflow (request, approve, revoke) — C65, C79

**Decisions:** payer submits student number + surname. Always responds "Request received. Finance will confirm the link." whether or not they match (no disclosure). If they match, a `PayerAccess(status=requested)` is created (or a `revoked` one is set back to `requested`). Accountant or checker approves or rejects with a reason; either can revoke with a reason. Approved links only grant visibility and declaring; they never grant any staff function. Every request (matching or not) is written to `IntakeLog(kind="link_request")`.

**Files:**
- Modify: `ledger/models.py` (`PayerAccess`: add `requested_at DateTimeField(null=True)`, `decided_at DateTimeField(null=True)`), migration
- Modify: `ledger/services.py` (`request_link`, `decide_link`)
- Modify: `ledger/views.py`, `papertrail/urls.py`; Create: `ledger/templates/ledger/links.html`
- Modify: `ledger/templates/ledger/pay.html` (request form), `base.html` (nav item "Payer links" under Records)
- Test: `ledger/tests.py` (class `Links`)

**Interfaces:**
- Produces: `request_link(user, student_no: str, surname: str) -> None` (never raises for a non-match)
- Produces: `decide_link(staff, access: PayerAccess, decision: str, reason: str) -> PayerAccess` where `decision ∈ {"approve", "reject", "revoke"}`; reject → status `revoked` with reason in audit
- Produces: URLs `pay/link/` (`link_request`, POST), `desk/links/` (`links`, GET), `desk/links/<int:pk>/<str:decision>/` (`link_decide`, POST)

- [ ] **Step 1: Failing tests** in `class Links(Base)`:
  - `test_link_request_does_not_reveal_existence`: as payer, POST `/pay/link/` with a real (`S2`, `Zuri`) and a fake (`S999`, `X`) pair; both responses redirect and set the identical success message; only one `PayerAccess(status="requested")` exists; two `IntakeLog(kind="link_request")` rows.
  - `test_surname_must_match`: `request_link(payer, "S2", "Wrong")` creates no `PayerAccess`.
  - `test_approve_then_payer_can_declare_and_revoke_stops_it`: request → `decide_link(self.acc, a, "approve", "ID checked")` → declare for `self.other` succeeds → `decide_link(self.chk, a, "revoke", "Sponsor ended")` → next declare raises `Refused`.
  - `test_payer_cannot_decide_links`: `decide_link(self.payer, ...)` → `Refused`, denied audit.
  - `test_reason_required`: empty reason → `Refused`.
- [ ] **Step 2:** Run `ledger.tests.Links` → FAIL.
- [ ] **Step 3:** Implement services (surname match: case-insensitive equality with the last word of `Student.name`); views; `links.html` lists requested first, then approved, with Approve/Reject/Revoke forms carrying a required `reason`. Student page "Linked payers" card gets a Revoke form for staff.
- [ ] **Step 4:** Suite green → commit `feat: payer link request, approval and revocation without disclosure`.

### Task 3: Attribute unclaimed evidence under maker/checker — C76

**Decisions:** no direct credit. The accountant's attribution creates a `PaymentDeclaration` on the payer's behalf (`payer=accountant`, `purpose="staff_attribution"`, channel/ref/amount copied from the evidence), resolves the case with the note, and audits `attribute`. The normal `propose_matches` then proposes it (proposer = that accountant) and a different checker must approve. Overpayment and balance rules apply unchanged.

**Files:**
- Modify: `ledger/services.py` (`attribute_evidence`), `ledger/views.py` (`resolve` handles `action=attribute` with `charge` id)
- Modify: `ledger/templates/ledger/exceptions.html` (for `unclaimed_evidence` rows: `<select name="charge">` of all charges with balance > 0, labelled "Student · Charge · Term")
- Modify: `ledger/views.py` `txn_rows` (payer column shows "Finance (attributed)" for that purpose)
- Test: `ledger/tests.py` (class `Attribution`)

**Interfaces:**
- Consumes: `resolve_case` patterns from `services.py`
- Produces: `attribute_evidence(user, case: ExceptionCase, charge: Charge, note: str) -> PaymentDeclaration` (accountant only; case must be open `unclaimed_evidence`; note required)

- [ ] **Step 1: Failing tests** in `class Attribution(Base)`:
  - `test_attribution_proposes_but_does_not_credit`: import unclaimed `NOBODY0001,500`; propose; `attribute_evidence(self.acc, case, self.trip, "Parent phoned, receipt seen")`; `charge_paid(self.trip) == 0`; `propose_matches(self.acc) == 1`; case status `resolved`; audit `attribute` exists.
  - `test_attribution_needs_a_different_checker`: after the above, `approve_match(self.acc, m)` raises `Refused`; `approve_match(self.chk, m).amount == 500`.
  - `test_checker_cannot_attribute` and `test_note_required` → `Refused`.
- [ ] **Step 2:** Run → FAIL.
- [ ] **Step 3:** Implement; declaration created inside `transaction.atomic()` with the case resolution. Note: the `UNIQUE(channel, provider_ref)` on declarations already blocks a second attribution of the same evidence; catch `IntegrityError` → `Refused("Already attributed.")`.
- [ ] **Step 4:** Suite green → commit `feat: attribute unclaimed evidence via maker/checker`.

### Task 4: Charge import from CSV with provenance — C63, C119

**Decisions:** columns `student_no,name,programme,year,term,kind,label,amount,due` (`due` may be blank; `kind ∈ tuition|exam|trip|other`; `term` must match an existing `Term.name`). All-or-nothing on any bad row (same as statements). Identical file (sha256) refused. A row whose (student, term, label) already exists is skipped as duplicate and logged. New students are created; existing students' names/programmes are **not** overwritten (official records stay authoritative; changes are out of scope). Each charge records which file created it. Accountant only.

**Files:**
- Modify: `ledger/models.py` (`ChargeBatch(filename, file_sha256 unique, uploaded_by, uploaded_at, accepted, duplicates)`; `Charge.batch = FK(ChargeBatch, null=True, PROTECT)`), migration
- Modify: `ledger/services.py` (`import_charges`)
- Modify: `ledger/views.py`, `papertrail/urls.py`; Create `ledger/templates/ledger/charges_import.html`; nav item "Charges import" (accountant only)
- Test: `ledger/tests.py` (class `ChargeImport`)

**Interfaces:**
- Produces: `import_charges(user, filename: str, text: str) -> ImportResult` (reuses existing `ImportResult(accepted, duplicates)`)
- Produces: URL `desk/charges/import/` name `charges_import`

- [ ] **Step 1: Failing tests** in `class ChargeImport(Base)`:
  - `test_imports_new_student_and_charge_with_batch`: one row for new `S3` → `Student S3` exists, its charge has `batch.filename == "c.csv"`; audit `import_charges`.
  - `test_same_charge_file_twice_refused`: second identical import → `Refused`; charge count unchanged.
  - `test_existing_charge_row_skipped_as_duplicate`: row for `S1, T1, Tuition` → `duplicates == 1`; `IntakeLog` outcome `skipped: duplicate charge`.
  - `test_bad_row_rejects_file`: unknown term or amount `0` → `Refused`, zero new charges.
  - `test_existing_student_not_overwritten`: row for `S1` with name `Changed` → `Student S1` name still `Amani`.
  - `test_checker_cannot_import_charges` → `Refused`.
- [ ] **Step 2:** Run → FAIL.
- [ ] **Step 3:** Implement mirroring `import_statement` (parse all rows first, then one `transaction.atomic()`); page has upload + paste + a "Load sample" link with 3 synthetic rows (numbers `2601xx`).
- [ ] **Step 4:** Suite green → commit `feat: charge import with file provenance`.

### Task 5: Statement period coverage + interrupted-import proof — C69, C87

**Decisions:** period = min/max `paid_at` of the file's lines, stored on the batch (no extra user input). On import, if the new period overlaps an earlier batch for the same source, the success message adds "Overlaps an earlier statement (dd Mon–dd Mon); duplicate lines were skipped." Gaps per source are listed on the Evidence intake page ("No statement covers 10–14 Jan").

**Files:**
- Modify: `ledger/models.py` (`ImportBatch.period_start`, `period_end` `DateField(null=True)`), migration
- Modify: `ledger/services.py` (`import_statement` sets period; `ImportResult` gains `overlaps: list[int]`; new `coverage_gaps(source) -> list[tuple[date, date]]`)
- Modify: `ledger/views.py` `import_view`, `ledger/templates/ledger/import.html`
- Test: `ledger/tests.py` (class `Coverage`)

**Interfaces:**
- Produces: `coverage_gaps(source: EvidenceSource) -> list[tuple[date, date]]`: inclusive day ranges between consecutive batch periods with no coverage, sorted.

- [ ] **Step 1: Failing tests** in `class Coverage(Base)`:
  - `test_period_recorded`: import lines dated 2027-01-10 and 2027-01-12 → batch `period_start/end` match.
  - `test_gap_reported`: batches covering 01-01..01-05 and 01-10..01-12 → `coverage_gaps(src) == [(date(2027,1,6), date(2027,1,9))]`.
  - `test_overlap_reported`: second batch overlapping → `result.overlaps == [first_batch.pk]`.
  - `test_interrupted_import_leaves_nothing`: `mock.patch.object(PaymentEvidence.objects, "create", side_effect=[ <real first call>, RuntimeError ])` (use a wrapper that raises on the 2nd call) → `RuntimeError` propagates; `ImportBatch.objects.count() == 0`, `PaymentEvidence.objects.count() == 0`.
- [ ] **Step 2:** Run → FAIL (the interrupted test may already pass; keep it as proof).
- [ ] **Step 3:** Implement; show the period column in the Source log file rows and gaps on the import page.
- [ ] **Step 4:** Suite green → commit `feat: statement period coverage, overlap notice, interrupted-import test`.

### Task 6: PostgreSQL switch + deployment security settings — C84, C95, C97

**Decisions:** no new dependency for URL parsing; a small parser handles `postgres://user:pass@host:port/name`. `psycopg[binary]>=3.2` added to `requirements.txt`. When `DJANGO_DEBUG` is off: `SESSION_COOKIE_SECURE`, `CSRF_COOKIE_SECURE`, `SECURE_SSL_REDIRECT` (unless `DJANGO_NO_SSL_REDIRECT=1`), `SECURE_HSTS_SECONDS=3600`, `SECURE_PROXY_SSL_HEADER=("HTTP_X_FORWARDED_PROTO","https")`. `ALLOWED_HOSTS` from env `DJANGO_ALLOWED_HOSTS` (comma list), default `localhost,127.0.0.1,.vercel.app`.

**Files:**
- Create: `papertrail/dburl.py`
- Modify: `papertrail/settings.py`, `requirements.txt`, `README.md` (setup section: SQLite default, Postgres via `DATABASE_URL`, `python manage.py migrate` then the existing seed command in `ledger/management/commands/`, run tests)
- Test: `ledger/tests.py` (class `Settings`)

**Interfaces:**
- Produces: `database_from_url(url: str) -> dict` returning a Django `DATABASES["default"]` dict; `ValueError` for unsupported schemes.

- [ ] **Step 1: Failing tests**: `database_from_url("postgres://u:p@db:5433/pt")` → `ENGINE == "django.db.backends.postgresql"`, `NAME "pt"`, `USER "u"`, `PASSWORD "p"`, `HOST "db"`, `PORT "5433"`; `"postgresql://..."` accepted; `"mysql://..."` → `ValueError`; percent-encoded password `p%40ss` → `"p@ss"`.
- [ ] **Step 2:** Run → FAIL.
- [ ] **Step 3:** Implement with `urllib.parse`; settings use it when `DATABASE_URL` is set, else current SQLite block.
- [ ] **Step 4:** If a Postgres server is reachable (`docker`/apt `postgresql` in the container), run the full suite once against it and record the result in the test report; if not, record "not run" honestly. Run `DJANGO_DEBUG=0 python manage.py check --deploy` and note remaining warnings.
- [ ] **Step 5:** Suite green → commit `feat: PostgreSQL via DATABASE_URL and production security settings`.

### Task 7: Performance benchmark — C86

**Decisions:** management command, runs inside a transaction that is always rolled back (never pollutes the demo DB). Measures (a) importing a 5,000-line statement, (b) `propose_matches` over 5,000 submitted declarations that all match. 5 runs; reports median and max, plus machine info (`platform.processor()`, `os.cpu_count()`, DB engine). Writes `docs/benchmark-<date>.txt`. If matching exceeds 60 s, fix the N+1 in `propose_matches` (prefetch evidence by `(channel, provider_ref)` into a dict) before recording; keep a test that the optimised version proposes the same matches.

**Files:**
- Create: `ledger/management/commands/bench.py`
- Possibly modify: `ledger/services.py` `propose_matches`
- Test: `ledger/tests.py` `test_bench_command_runs_small` (`call_command("bench", lines=50, runs=1, out=tmpfile)` → file contains `median`; DB row counts unchanged afterwards)

- [ ] **Step 1:** Write failing test → run → FAIL.
- [ ] **Step 2:** Implement command (`--lines` default 5000, `--runs` default 5, `--out`); synthetic refs `BENCH000001…`.
- [ ] **Step 3:** Test passes; run `python manage.py bench --out docs/benchmark-<date>.txt` for real; read the numbers.
- [ ] **Step 4:** Commit `feat: import and matching benchmark` (+ results file).

### Task 8: Manual-vs-PaperTrail evaluation kit — C25, C27, C101

**Decisions:** one seeded synthetic batch both methods use. 60 declarations and 64 statement lines, with a planted answer key: 44 exact matches, 4 amount mismatches, 4 unclaimed lines, 3 duplicate statement lines, 3 overpayments, 2 declarations whose reference has a typo (one character swapped) so must NOT match. Leon times himself reconciling `declarations.csv` vs `statement.csv` in a spreadsheet and fills `manual_result.csv` (`provider_ref,decision` where decision ∈ match|mismatch|unclaimed|duplicate|overpayment|no_evidence). PaperTrail side is loaded and timed by a command. A scorer compares both against the key: correct, false matches, missed, unresolved, and time.

**Files:**
- Create: `ledger/management/commands/eval_batch.py` (`--seed 42 --out docs/evaluation/`) → `declarations.csv`, `statement.csv`, `answer_key.csv`
- Create: `ledger/management/commands/eval_run.py` (loads the batch into a rolled-back transaction through real services with an `eval` payer linked to synthetic students, runs import + matching, writes `papertrail_result.csv` and elapsed seconds)
- Create: `ledger/management/commands/eval_score.py` (`--result <csv> --key <csv>` → prints and appends to `docs/evaluation/scores.md`)
- Create: `docs/evaluation/PROTOCOL.md` (steps, stopwatch rules, what counts as one decision, timing sheet table)
- Test: `ledger/tests.py` (class `Evaluation`): generator is deterministic for a seed and the planted counts are exact; `eval_run` result scored against the key gives 0 false matches and 0 missed; scorer counts a deliberately wrong row as one false match.

- [ ] **Step 1:** Failing tests → run → FAIL.
- [ ] **Step 2:** Implement generator (fixed `random.Random(seed)`), runner, scorer, protocol.
- [ ] **Step 3:** Tests pass; generate `docs/evaluation/` files; run `eval_run` and `eval_score` for the PaperTrail side.
- [ ] **Step 4:** Commit `feat: evaluation kit for manual vs PaperTrail comparison`. **Leon** then does the manual half and runs `eval_score` on his sheet.

### Task 9: Close-out (docs, demo, report, deploy)

- [ ] Update `ledger/seed.py`: a few `requested` link rows (e.g. `baba_mwangi` → Daniel), one issued reference on Amani's tuition, one charges batch; keep all numbers `2601xx`.
- [ ] Update `docs/DEMO_SCRIPT.md`: new anomalies J (attribute unclaimed money: maker then checker), K (payer link request: real vs fake number look identical; approve; revoke), L (reference used for wrong charge refused), M (statement gap/overlap notice); change-log entry.
- [ ] Regenerate the test-case report: extend the case list in the report builder (scratchpad `report/build.js`, copy it into `docs/tools/build_test_report.js` so it is versioned) with TC-30 onward from the new test methods; add requirement R7 "Data provenance (references, charges, statement periods)"; rerun `python manage.py test ledger -v 2`, rebuild, render, check pages.
- [ ] Full suite green, push to `claude/practical-faraday-l1ckxb`, redeploy with the scratchpad `deploy.py`, screenshot payer + links + review queue.

## Not in this plan (writing only, or needs Leon)

Diagrams/ERD/state table, threat matrix, TOC fixes, formal prose, scope freeze text, schedule/budget, questionnaire fixes (proposal work); Finance evidence, permission status, signatures, reference verification (Leon). Android, cash, cheques, RPSK, live ERP sync: excluded per C29–C33, C68, C70, C96.
