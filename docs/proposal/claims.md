# Evidence status of the proposal's claims

Decided with Leon on 5 December 2026. The revised proposal words each claim exactly at the strength shown here (answers Jared's comments C1, C9, C13, C16, C18).

| Claim | Evidence | How the proposal states it |
|---|---|---|
| Unit registration requires a minimum payment | **Documented.** AIU fee proforma invoices issued to every student set a 60% minimum of semester fees before registration, with the balance in instalments. | Stated as a rule that applies to all students, citing the proforma invoices in general terms; no document quoted or reproduced. The earlier "40%" figure is dropped. |
| Payments take about three days to appear on the portal | Author's repeated personal experience as a student; not timed or counted. Students work around it by visiting the Finance office, calling, or sending the receipt over WhatsApp. | "Preliminary observation by the author, to be measured in an authorised study." The workarounds are reported as observed practice. |
| The delay comes from manual, one-at-a-time posting | Informal conversation with Finance staff; not a formal interview; no permission yet. | "Finance staff indicated informally that…; not yet verified through an authorised interview." No staff named. |
| Payments peak in the first three weeks | Reasoning, not data: units must be registered by week 3 (exams office) and registration requires the proforma minimum. | Presented as a logical inference from the two rules, labelled as such. |
| "1,000 students" | None. | Removed. |
| Exam card requires fees cleared | **Documented.** Finance Office communication to all students before examinations (December 2026). | Stated as a rule that applies to all students, without quoting the message or naming its sender. PaperTrail applies it exactly: any outstanding fee, in any term, blocks the exam card. Clearance depends on payments being posted, which supports the posting-delay problem. |
| Interviews, questionnaires, permission | None conducted; one informal enquiry only. | "Requirements study pending approval; no data collected; development uses synthetic records only." No sample sizes stated. |
| Costs incurred | Claude subscription, KES 3,172.89 per month (as charged), assumed for November–December 2026: KES 6,345.78. Nothing else; hosting on a free tier. | Budget in the template format: subscription plus remaining costs, total KES 10,145.78. |
| Use of AI | Claude (Anthropic) wrote most of the code, tests, diagrams and document drafts under Leon's direction. | Disclosed in the methodology and the declaration (draft wording below). |
| Instalment schemes | Proforma shows 60% / 30% / 10% plus a KES 2,000 instalment fee. PaperTrail models only the 60% registration minimum. | Stated as a known simplification; configurable payment schemes listed as future work. |
| Payment APIs and full version | Provider documentation reviewed via web search, December 2026 (Daraja, Airtel, Jenga, KCB Buni, PesaLink, aggregators). Full version (parent app for several children, charge notifications, pay from app) is Leon's roadmap. | Reported as published capabilities, not tested; full version stated as roadmap, not evaluated. |
| Supervisor and department | Dr. Jared Maranga Mayieka, Dean; Department of Informatics and Information Technology, School of Computing and Emerging Technologies. | Used verbatim on the title and declaration pages; signature lines left blank. |

## Draft AI-use disclosure (Leon to confirm it is accurate)

> This project used Claude, an AI assistant developed by Anthropic, as a development tool. Under the author's direction, Claude generated most of the source code, automated tests, design diagrams and draft text. The author identified the problem from his experience as an AIU student; supplied the institutional evidence; made the design decisions, including the append-only ledger, the separate intake log, the editable 120-day reference validity, the payment-option dropdown and modelling the system on AIU; adopted the supervisor's recommended controls such as maker/checker approval; set the scope; and reviewed, ran and demonstrated the system. All claims about AIU were checked by the author against the evidence cited.

The disclosure is only safe if it is true at the defence: Leon should be able to explain how matching, posting, reversal and the database constraints work, because the examiners will ask.
