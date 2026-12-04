# PaperTrail

A student payment reconciliation prototype for BIT 225 (Information Systems Project I), Africa International University.

Payers declare which student and charge a payment is for. An accountant imports the institution's statement CSV. PaperTrail matches each declaration to a statement line by exact channel, transaction code and amount. A separate checker approves each match before any credit is posted. Corrections and reversals are new append-only rows. **All data is synthetic.** PaperTrail does not move money and does not connect to the University's finance system.

## Run it locally

You need Python 3.12 or later.

```bash
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```

Then open http://127.0.0.1:8000/. The login page has one-click demo logins for the roles:

| Role | Demo user | Can |
|---|---|---|
| Accountant | wanjiru | import statements, run matching, resolve exceptions |
| Checker | otieno | approve postings, reverse credits, resolve exceptions |
| Payer | mama_amani | declare payments for linked students only |

Demo logins work only while `DEMO_MODE=1`, which is the default. Set `DEMO_MODE=0` and `DJANGO_DEBUG=0` for anything other than a demonstration.

## Run the tests

```bash
python manage.py test ledger -v 2
```

There are 31 test cases. Each one maps to a numbered case in `docs/PaperTrail_Test_Case_Report.docx`.

## Documents

| Path | What it is |
|---|---|
| `docs/proposal/Leon_Muchunga_PaperTrail_BIT225_Revised_Proposal.docx` | Revised proposal (December 2026) |
| `docs/proposal/claims.md` | Evidence status of each claim about AIU |
| `docs/DEMO_SCRIPT.md` | Step-by-step demonstration, including anomalies |
| `docs/PaperTrail_Test_Case_Report.docx` | Test case report, 31 cases |
| `docs/design/` | Context, use-case, workflow, state and ER diagrams (Graphviz sources), plus the state-transition table |

## Hosted demo

https://papertrail-demo-lel-g.vercel.app uses synthetic data. Its database resets whenever the server restarts.
