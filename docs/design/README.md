# PaperTrail design artefacts

Drawn from the implemented code (`ledger/models.py`, `ledger/services.py`) on 4 December 2026, not from the original plan.
Sources are Graphviz `.dot` files; regenerate with `dot -Tpng -Gdpi=200 <name>.dot -o <name>.png`.

| Figure | File | What it shows | Answers comment |
|---|---|---|---|
| Context diagram | `context.png` | PaperTrail, its four user roles, payment providers, and the official AIU Finance system kept outside the boundary with no connection | C12, C43 |
| Use-case diagram | `usecase.png` | What each role can do; roles are enforced server-side | C81, C88 |
| Reconciliation workflow | `workflow.png` | Declaration → statement import → exact matching → exceptions → checker approval → posting → reversal | C88, C92 |
| State machines | `states.png` | Separate status dimensions for declaration, evidence, match, allocation and exception case | C73, C93 |
| Entity-relationship diagram | `erd.png` | All tables with primary keys (PK), foreign keys (FK), unique constraints (UQ) and check constraints (CK) | C89, C97 |

## State-transition table

Money column: what happens to a student's posted balance. Test IDs refer to `docs/PaperTrail_Test_Case_Report.docx`.

| # | Event | Actor | Guard (all must hold) | Transition | Money | Test |
|---|---|---|---|---|---|---|
| 1 | Declare payment | Payer | Payer linked and approved for the student; charge belongs to student; channel M-Pesa or bank; code 6–20 letters/digits; amount positive; code not already declared on that channel; reference (if given) not expired | – → Declaration **submitted** | None | TC-06–TC-10 |
| 2 | Declaration refused | Payer | Any guard in 1 fails | No declaration; source log "rejected"; audit "denied" if unlinked | None | TC-06, TC-07 |
| 3 | Import statement | Accountant | File not imported before for this source (SHA-256); every row valid | – → Evidence **imported** per new line; lines whose code already exists for the source are skipped and logged | None | TC-11–TC-13 |
| 4 | Same file imported again | Accountant | File hash already recorded | Refused; nothing stored; logged | None | TC-11 |
| 5 | Matching, exact | Accountant | Evidence with same channel and code is *imported*; amounts equal; amount ≤ charge balance | Declaration submitted → **matched**; evidence imported → **claimed**; match – → **proposed** | None | TC-15 |
| 6 | Matching, amounts differ | Accountant | Same channel and code, different amount | Case – → **open** (amount mismatch); declaration stays submitted | None | TC-18 |
| 7 | Matching, over balance | Accountant | Amount > charge balance | Case – → **open** (overpayment) | None | TC-20 |
| 8 | Matching, evidence nobody declared | Accountant | No declaration with that channel and code | Case – → **open** (unclaimed evidence), no student attributed | None | TC-19 |
| 9 | Statement arrives before declaration | Payer, then accountant | Payer later declares the same code; matching runs again | Rule 5 applies; the unclaimed case → **resolved** automatically ("claimed by declaration N") | None | new test (statement before declaration) |
| 10 | Declaration with no evidence yet | – | No matching evidence imported | Stays **submitted** ("Declared" on screen) | None | TC-15 setup |
| 11 | Approve and post | Checker | Checker role; approver ≠ proposer; match still proposed; amount ≤ balance | Match → **approved**; evidence → **posted**; declaration → **closed**; credit allocation created (database allows one credit per evidence line) | Balance falls | TC-01, TC-16 |
| 12 | Approve twice | Checker | Match already decided | Refused | None | TC-17 |
| 13 | Reverse posting | Checker | Reason given; target is an un-reversed credit | Reversal allocation row added, linked to the credit; both rows kept | Balance rises back | TC-03, TC-25 |
| 14 | Correct mismatch | Accountant or checker | Open amount-mismatch case; declaration submitted; evidence imported; note given | Declaration amount := evidence amount (old and new values in audit log); case → **resolved**; rule 5 applies on next matching run | None until approved | TC-24 |
| 15 | Close case | Accountant or checker | Note given | Case → **resolved** | None | – |
| 16 | Expired reference | Payer | Reference older than term's validity days (default 120) | Refused ("expired") | None | TC-10 |
| 17 | Edit or delete a ledger row | Anyone | – | Refused by the model (allocations, audit and source log are append-only) | None | TC-02 |

## Known limits of the current design (stated, not hidden)

- `rejected` statuses exist on declarations and matches but no workflow uses them yet.
- An overpayment can only be closed with a note; splitting or refunding the excess is future work.
- A reversed payment's evidence stays *posted* and cannot be credited again (the one-credit-per-evidence rule). Re-allocating reversed money is future work.
- The expiry check reads the issue date from the reference text. PaperTrail does not yet issue references; binding references to stored rows is Task 1 of `docs/superpowers/plans/2026-12-05-lecturer-technical-gaps.md`.
