**To:** Dr. Jared Maranga Mayieka
**Subject:** BIT 225 PaperTrail: revised proposal with working system and test evidence (late submission)

**Attach:**
1. `Leon_Muchunga_PaperTrail_BIT225_Revised_Proposal.docx`
2. `PaperTrail_Test_Case_Report.docx`

---

Dear Dr. Mayieka,

Thank you for your detailed review of my PaperTrail proposal.

I owe you an apology first. I read your letter late and did not send anything for the 23 November or 27 November milestones. I should have written to you as soon as I saw it. I have spent the time since building the system rather than revising the text alone, so this message brings the proposal, the design and the implementation together, as you asked.

**What is attached and where to find it**

| Your milestone | What I am submitting |
|---|---|
| 23 Nov: corrected proposal, actual system design, running Django project, database and source code | Revised proposal (attached). Its Chapter 3 now contains the context, use-case, workflow, state and ER diagrams, all drawn from the implemented code. Source code and migrations: https://github.com/LelG20/PaperTrail/tree/claude/practical-faraday-l1ckxb |
| 27 Nov: working demo of declaration and reconciliation, including duplicate and unmatched handling | Hosted demo with synthetic data and one-click role logins: https://papertrail-demo-lel-g.vercel.app. A step-by-step script is in `docs/DEMO_SCRIPT.md`. It covers a duplicate statement import, an amount mismatch, an overpayment, an unclaimed payment, a reversal and blocked unauthorised access. |
| 4 Dec: integrated workflow plus negative and security test evidence | Test case report (attached): 31 numbered cases (9 positive, 12 negative, 10 security), all passing on 5 December. The raw run log is in the repository. |
| 11 Dec: corrected code, reproducible setup, substantially complete final report | Setup instructions are in the repository README (three commands, then `python manage.py test ledger`). The remaining code changes are listed with dates in Table 6 of the proposal. |

**How I responded to your main concerns**

- **Financial logic.** I removed provisional posting completely. A credit is created only when a checker, who must be a different person from the accountant who proposed the match, approves an exact match against an imported statement line. The database allows one credit per statement line, so importing the same statement twice cannot credit a student twice. Corrections and reversals are new, append-only entries that record the old and new values and the reason.
- **Evidence for AIU claims.** The 60% registration minimum now rests on the fee proforma invoices issued to all students (the earlier 40% figure was wrong), and the exam-card rule on the Finance Office's communication to all students that fees must be cleared. Both are presented as rules that affect every student each semester. The three-day delay is now stated as my own preliminary observation, the cause of the delay is marked as unverified, and the 1,000-student figure is removed. Table 1 of the proposal grades each claim, and I can show you the documents themselves on request.
- **Scope.** The Android app, cash, cheques and RPSK are out. The December version is four modules running on synthetic data, with no connection to the University's finance system. It is deliberately stripped down so that the controls can be demonstrated and tested in the time available. Chapter 2 now reviews the Kenyan payment APIs (Safaricom Daraja, Airtel Money, Equity Jenga, KCB Buni, PesaLink and aggregators) that could initiate and reconcile payments automatically, and Section 3.7.1 sets out a roadmap to a full version: a parent app for several children's fees, with notifications of new charges and payment from the app.
- **Research.** The requirements study is pending approval, and I have collected no Finance data. The proposal says so plainly and includes a fallback plan so that development and evaluation continue on synthetic records.
- **Documentation.** The proposal is now on the SCET template. The table of contents, list of tables and list of figures are generated from numbered headings and captions, and the blank page is gone. Appendix C.3 maps your comments, grouped by theme, to the section where each is addressed.

I also want to be open about one thing. I used an AI assistant (Claude, by Anthropic) to write most of the code, tests, diagrams and draft text, under my direction. This is disclosed in Section 3.9.1 of the proposal. I have run and checked everything submitted, and I am preparing to explain the matching, posting, reversal and database-constraint logic in detail at the defence.

Next, by Monday, 7 December, I plan to bind payment references to stored records, add the payer-linking workflow, move to PostgreSQL with production security settings, and prepare the manual-versus-PaperTrail comparison.

I would be grateful for any feedback. I would also welcome a short meeting, if convenient, to walk you through the demo.

Yours sincerely,

Leon Gikonyo Muchunga
251191BSIT
BIT 225 – Information Systems Project I
