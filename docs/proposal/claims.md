# Evidence status of the proposal's claims

Decided with Leon on 5 December 2026. The revised proposal words each claim exactly at the strength shown here (answers Jared's comments C1, C9, C13, C16, C18).

| Claim | Evidence | How the proposal states it |
|---|---|---|
| Unit registration requires a minimum payment | **Documented.** AIU Fee Proforma Invoice, semester S1/SEPT/26, generated 2 September 2026: "Expected Minimum Semester Payment (60%)", plus a KES 2,000 instalment fee for those paying in instalments; 2nd instalment 30%, 3rd 10%. | Stated as fact, citing the proforma. A redacted copy (no phone number, address or registration number) goes in the appendix. The earlier "40%" figure is dropped. |
| Payments take about three days to appear on the portal | Author's repeated personal experience as a student; not timed or counted. Students work around it by visiting the Finance office, calling, or sending the receipt over WhatsApp. | "Preliminary observation by the author, to be measured in an authorised study." The workarounds are reported as observed practice. |
| The delay comes from manual, one-at-a-time posting | Informal conversation with Finance staff; not a formal interview; no permission yet. | "Finance staff indicated informally that…; not yet verified through an authorised interview." No staff named. |
| Payments peak in the first three weeks | Reasoning, not data: units must be registered by week 3 (exams office) and registration requires the proforma minimum. | Presented as a logical inference from the two rules, labelled as such. |
| "1,000 students" | None. | Removed. |
| Exam card requires fees cleared | **Documented.** Email from the Head of Finance to all students, 2 December 2026, "Examination clearance semester one 2026-2027 – closure of exam clearance period": "If you have any fees outstanding, you will not be allowed to sit your exams. If you pay your fees in full before you take your exams, this will be updated and you can go ahead and print your exam card." | Stated as fact, citing the notice (no personal contact details reproduced). PaperTrail now applies it exactly: any outstanding fee, in any term, blocks the exam card. The phrase "this will be updated" also supports the posting-delay problem: clearance depends on the payment being posted. |
| Interviews, questionnaires, permission | None conducted; one informal enquiry only. | "Permission pending; no data collected; development uses synthetic records only." |
| Costs incurred | Claude subscription, USD 23.20 per month (assumed November–December 2026: USD 46.40). Nothing else; hosting on a free tier. | Budget lists incurred vs remaining costs, converted to KES at the rate on the submission date. |
| Use of AI | Claude (Anthropic) wrote most of the code, tests, diagrams and document drafts under Leon's direction. | Disclosed in the methodology and the declaration (draft wording below). |
| Instalment schemes | Proforma shows 60% / 30% / 10% plus a KES 2,000 instalment fee. PaperTrail models only the 60% registration minimum. | Stated as a known simplification; configurable payment schemes listed as future work. |
| Supervisor and department | Dr. Jared Maranga Mayieka, Dean; Department of Informatics and Information Technology, School of Computing and Emerging Technologies. | Used verbatim on the title and declaration pages; signature lines left blank. |

## Draft AI-use disclosure (Leon to confirm it is accurate)

> This project used Claude, an AI assistant developed by Anthropic, as a development tool. Under the author's direction, Claude generated most of the source code, automated tests, design diagrams and draft text. The author identified the problem from his experience as an AIU student; supplied the institutional evidence (the fee proforma invoice and the Head of Finance's notice); made the design decisions, including the append-only ledger, the separate intake log, the editable 120-day reference validity, the payment-option dropdown and modelling the system on AIU; adopted the supervisor's recommended controls such as maker/checker approval; set the scope; and reviewed, ran and demonstrated the system. All claims about AIU were checked by the author against the evidence cited.

The disclosure is only safe if it is true at the defence: Leon should be able to explain how matching, posting, reversal and the database constraints work, because the examiners will ask.
