# Review

- **Date-Timestamp**: 2026-11-19 23:14 SGT
- **From**: Codex, for John Phang (Captain)
- **To**:
    - Ralph (Developer A)
    - Jenn Fang (Developer B)
    - John Phang (Developer C and Captain)
    - Jeffrey Kong (Developer D)
    - Ho Wai Hong (Developer E)
- **Topic**: Team delivery status against the 20–27 November schedule and order of work
- **PR / commit / document name**: [Instructor main at PR #25](https://github.com/fde-sctp-aieng-FT-Cohort1/team2_merlion_express/commit/ee085190fd6672dc72ee2a1a39e7681ccdb6dbd4), [open PR #26](https://github.com/fde-sctp-aieng-FT-Cohort1/team2_merlion_express/pull/26), working branch `21260ca`, [team plan](../01-Plans_Status/Capstone_TEAM_PLAN_v0.6.md), [checkpoint schedule](CHECKPOINTS.md) and Developer A–E task lists

## Scope

**Checkpoint 1 is within reach.** All five developers have attributable merged work. The cleaned ER, architecture diagram, trap list and package evidence exist. Friday’s first priority is to reconcile the structured audit and publish the current client decisions on instructor main. In parallel, Wai Hong and Jeffrey can rehearse the existing live complaint flow. John’s highest-value implementation work is a cited conflict and policy decision that Jeffrey can display and Wai Hong can test.

| Scheduled gate (SGT) | Evidence at 19 Nov | What remains |
| --- | --- | --- |
| 16–19 Nov setup, contracts and early integration | A/B/C contracts, D’s live SQL + POD browser journey and E’s five-case smoke are evidenced. E also reports 26/26 seeded HTTP cases. | Collect all five setup confirmations, reconcile E’s conflicting run note and close structured audit gaps. |
| Fri 20 Nov, 17:00 · Checkpoint 1 | Both Mermaid deliverables exist on main. All five GitHub identities verified. Audit, traps, archive comparison and client replies have source evidence. | B/E reconcile final coverage. John makes the current decisions reachable on main, checks each of the six checklist items against its evidence and confirms submission. |
| Fri 20 Nov before close · internal rehearsal → Mon 23 Nov, 09:00 · Checkpoint 2 | A extracted all 80 POD scans and the rate card. D demonstrated SQL and original-image citations through live React. Three of the four technical requirements have supporting component or browser evidence. | E records the repeatable team run on the intended setup. John reconciles actual spend and key availability. Protect Friday’s run so Monday morning does not depend on weekend integration. |
| Mon 23 Nov storyline → Tue 24 Nov, 10:00 rehearsal | D has real journeys and screenshots. A/C have executable cases. C has refusals and restart recovery. | One team command, required cases passing, three cited answers including a conflict, trace/recovery evidence, timed five-minute pitch, hostile test and named operator/backup. Weekly reporting has a separate B→C→D dependency. |
| Thu 26 Nov, 09:00–12:00 final sprint → Fri 27 Nov, 09:00–13:00 demo | A’s quality-report section and the runbook checklist exist. | B finishes the one-page report, E verifies the demo laptop, D finalises the deck, John verifies claims and submission. Rehearse the five-minute demo and Q&A, and collect the team’s retrospective. |

## Findings

### `docs/05-Reviews/CHECKPOINTS.md`

- **[P1] Finish Friday’s evidence check (lines 5–14).** The [audit](data_audit_2026-11-16.md) still has open structured checks for GPS alignment, postal semantics, case-log reconciliation and local setup. B/E should distinguish verified counts, known limitations and remaining investigation, then link the [traps](trap_list_2026-11-16.md), [package reconciliation](package_reconciliation_2026-11-16.md) and both diagrams for John’s sign-off.
- **[P2] Credit the fifth contributor (line 14).** Merged non-merge commits map to Ralph `koh-ralph`, Jenn Fang `angjennfang`, John `johnphs-9`, Jeffrey `Jefkong77` and Wai Hong `whho21`. E’s [PR #25](https://github.com/fde-sctp-aieng-FT-Cohort1/team2_merlion_express/pull/25) includes a seeded-database and evaluation handoff, so the outstanding all-five check concerns reproducible setups.

### `docs/00-Biz_Requirements/client_qa_v03_draft1.xlsx`

- **[P1] Put the current decisions in front of implementers (Client Q&A, Q09–Q33).** The working workbook records 21 further client answers dated 19 Nov and four internal references (Q13, Q22, Q25, Q27). Instructor main still has v02. John should publish a reviewed, shareable record before B/C/D take decisions from the older handoffs.
- **[P1] Apply the counting and attribution answers (Q15, Q18, Q21–Q31).** The client approved counting each of the three exact-duplicate groups once, day-first dates, inclusion of July by opening date, delivery-record driver, address-derived zone with labelled log fallback, and counts plus rates where a delivery denominator exists. Keep unknown attribution and cases awaiting policy verification visible, and send the proposed category grouping for client review. [Working Q&A workbook](../00-Biz_Requirements/client_qa_v03_draft1.xlsx)

### `docs/01-Plans_Status/Developer-A_tasklist.md`

- **[P2] Close the retrieval handoff (tasks 1–8, lines 15–22).** Tasks 1–3 and 6 have evidence. Tasks 4, 5, 7 and 8 have substantial delivery: parsing, cached OCR, hybrid FAISS retrieval, policy/email tools and 21 passing owner cases. D has already proved the POD is readable in React. Close the remaining checks with D’s realistic queries, B’s rate/tool acceptance, C’s cross-source retrieval and E’s shared run. [Retrieval handoff](../03-Handoffs/Ralph_2026-11-17-vector-index.md) · [Browser evidence](../03-Handoffs/Jeffrey_2026-11-19-real-sql-verification.md)
- **[P3] Finish limitations for the demo (task 9, line 23, due 26 Nov).** Ralph’s draft and quality-report section exist. Give B/D one checked conflict example with readable source locators and the limits of a signature or missing POD. [Quality report](../04-Testing_Evals/data_quality_report.md)

### `docs/01-Plans_Status/Developer-B_tasklist.md`

- **[P1] Close the audit and review the work already built (tasks 1–5, lines 15–19).** Counts, client answers, agreed schemas, the cleaned ER and a validated raw loader are evidenced. PRs #20–22 are merged. Open PR #26 reports stable scratch/live counts of 505 raw rows, 500 cleaned cases and 505 memberships. E should independently check these totals and zero unmapped rows, while B closes or explicitly bounds the GPS/postal and identity checks. [Raw-loader review](pr22-code-and-contract-review_2026-11-19.md) · [PR #26](https://github.com/fde-sctp-aieng-FT-Cohort1/team2_merlion_express/pull/26)
- **[P2] Finish data tools and weekly acceptance (tasks 6–9, lines 20–23).** C owns candidate lookup and the working POD adapter. B still owns delivery/GPS/rate integration and weekly calculations. PR #26 supplies two proposed count views, but delivery attribution, zone provenance, rates per 100, guide-gap metrics and API exposure need verification. Supply six independent data cases for 24 Nov and compile all owners’ quality findings by 26 Nov. [API catalog](../02-Design/api-catalog_v1.0.md) · [PR #26](https://github.com/fde-sctp-aieng-FT-Cohort1/team2_merlion_express/pull/26)

### `docs/01-Plans_Status/Developer-C_tasklist.md`

- **[P1] Deliver one complete policy decision (tasks 3–7, lines 17–21).** HTTP complaint/session routes, live SQL identity, cited POD/policy adapters, SQLite recovery, refusals, architecture and the weekly HTTP boundary are delivered. The service still needs broader request-time retrieval, assessment and answer validation (TOOL-11–13). Implement the smallest case that shows both conflicting sources, the governing rule and a supported recommendation or referral, then exercise missing evidence and refusal. [API catalog](../02-Design/api-catalog_v1.0.md) · [D’s outstanding UI checks](../03-Handoffs/Jeffrey_2026-11-19-real-sql-verification.md)
- **[P1] Close Captain and observability gaps (tasks 1–2, 8–9, lines 15–16 and 22–23).** Q01–08, the working 19 Nov replies, five contributor identities, 26 HTTP cases, four refusals and five kill-shot phrasings are evidenced. Ralph’s US$0.3186 is an estimate of A’s usage against the US$50 team budget. John still needs provider usage/credit confirmation, a replayable request trace, review of E’s results, checkpoint submission and pitch/Q&A validation. [Spend log](../04-Testing_Evals/api_spend.md) · [HTTP case handoff](../03-Handoffs/John_2026-11-17-eval-cases-http01-03.md)

### `docs/02-Design/frontend-ui-contract-draft.md`

- **[P1] Correct the COD calculation before using it for recommendations (line 133).** The provisional text omits the order’s base COD amount. For a S$100 base, S$2 applicable fee and S$102 collected, the overcharge is zero. B/C should check collection against base plus verified fee, cite both sources and refer unresolved differences for review under Q10. [PR #22 review](pr22-code-and-contract-review_2026-11-19.md)

### `docs/01-Plans_Status/Developer-D_tasklist.md`

- **[P2] Close the remaining live cards (tasks 1–7, lines 15–21).** Tasks 1–3, 6 and 7 have setup, journey, lint/build, follow-up and recovery evidence. Task 4 has live SQL + POD and ambiguity coverage. Jeffrey should ingest the guide on the rehearsal machine, then test the guide citation, conflict and recommendation with C. Task 5 has a fixture-backed weekly UI awaiting verified B aggregates and C’s live source. [D’s handoff, including the working startup commands](../03-Handoffs/Jeffrey_2026-11-19-real-sql-verification.md)
- **[P2] Draft the pitch in parallel (task 8, line 22).** Screenshots and three journeys exist. Use the cited triage case for the 23 Nov storyline, time pitch and demo separately on 24 Nov and finish the deck on 26 Nov.

### `docs/01-Plans_Status/Developer-E_tasklist.md`

- **[P1] Turn the initial runs into team evidence (tasks 1–5, lines 15–19 on main).** PR #25 marks archive reconciliation complete, setup collection and first runner in progress, and records E’s native counts, five-case smoke, 19 synthetic passes with seven SQL skips, and 26 passes with SQL. Its closing note still calls runtime evidence pending. E should attach one dated result with commit, command, provider and separate pass/fail/skip counts, obtain C’s review, and lead Friday’s React rehearsal. [Merged E handoff](https://github.com/fde-sctp-aieng-FT-Cohort1/team2_merlion_express/blob/ee085190fd6672dc72ee2a1a39e7681ccdb6dbd4/docs/03-Handoffs/Whho_2026-11-19-eval-cases-1.md)
- **[P2] Expand coverage using the existing runner (tasks 6–9, lines 20–29).** A’s and C’s passing packs and D’s three journeys give E a starting point. B’s six data cases, E’s four integration/failure cases, explicit recovery/action checks, source/calendar setup and one consolidated run still need evidence. Record the synthetic path, SQL preflight, four-team-layer rehearsal and runbook recovery first. CI is optional. [Demo checklist](../06-Releases/demo_checklist.md)

## Checks

- **Run / result**: Compared the live instructor branch tip and GitHub-linked commit authors with the checkout, read PR #25’s diff and handoff, checked PR #26’s scope and open status, and cross-checked A–E task rows, schedule, API code/catalog, audits, client workbook, demos and release checklists. The checkout predates PR #25 and carries local plan v0.6, architecture/catalog v1.0 and Q&A v03. Instructor main already contains the previous architecture Mermaid and cleaned-schema Mermaid.
- **Not verified**: This was a read-only status assessment. Runtime counts are attributed to the recorded runs. PR #26’s live reconciliation, the five-person setup roll-up, the joint demo-machine rehearsal, the provider balance, and instructor receipt were not independently verified here.

## Next Step

The Friday morning and afternoon slots below are suggested internal priorities. The published checkpoint and consult times are unchanged.

| S/N | Name | Task |
| --: | --- | --- |
| 1 | John, Captain · Fri 20 morning | Publish the reviewed 19 Nov client decisions on instructor main and give B/C/D the applicable question IDs. Reconcile actual team spend and current model credit early enough to raise any access issue before Monday. |
| 2 | Wai Hong + Jeffrey, with Ralph · Fri morning, parallel | Start the known live SQL API and live React commands, check the guide cache, show SQL + POD citations, clarify an ambiguous order, stop/restart the API and recover the same session. Record the commit and sanitised results, including honest abstention or dependency failure. This supplies the Friday rehearsal and most Monday evidence. |
| 3 | Jenn Fang + Wai Hong, John reviewing · Fri morning/early afternoon | Use PR #26’s existing loader and views. Independently reconcile 505/500/505, rerun stability, July inclusion and attribution. Capture B’s remaining audit limitations and outstanding setup confirmations. Review the mergeable scope separately from later weekly metrics. |
| 4 | John, Captain + A/B/E · Fri before 17:00 | On instructor main, open the audit, traps, cleaned ER, architecture and package/client log from the submission links. Verify the five accounts, record residual limitations and the submitted revision. |
| 5 | John + Ralph + Jenn Fang, Jeffrey verifying · start Fri, through 23–24 Nov | Build one complete conflict/assessment/answer path on the current FastAPI stack. Use the client’s source-authority rules, add citation/refusal tests and capture a replayable trace. Use the documented two-command launcher for rehearsal while fixing the live launcher/readiness issue. Defer LangGraph and new infrastructure. |
| 6 | Jenn Fang → John → Jeffrey, Wai Hong verifying · 23–24 Nov | Agree one independently calculated week with known and unknown attribution. Connect verified B data to HTTP-04/05, check counts and supported rates/guide gaps, then enable live weekly in React. Keep unavailable metrics labelled until their inputs exist. |
| 7 | John + Wai Hong + Jeffrey · Mon 23, 09:00 checkpoint and 13:00 consult | Confirm two source types including an image, one answer with a verifiable citation, OCR evidence and actual spend on the submitted revision. Jeffrey delivers the business storyline with A/B/C fact checks. |
| 8 | Wai Hong + all owners · Tue 24, 10:00 rehearsal | Run one consolidated suite with ≥20 passes, ≥2 refusals and all five kill-shot phrasings. Show three cited answers including a conflict, deliberate failure, recovery and tool/cost trace. Jeffrey times pitch/demo, John handles technical Q&A, and the team records operator and backup. |
| 9 | All, John accountable · Thu 26 final sprint → Fri 27 demo | B finishes the one-page quality report, A signs off source limitations, D finalises the deck, E verifies the laptop/runbook and John checks the submitted revision and technical claims. Deliver the rehearsed pitch, demo and Q&A, and capture lessons in the retrospective. |
