# Review

- **Date-Timestamp**: 2026-11-24 13:18 SGT
- **From**: John Phang (Developer C and Captain)
- **To**:
    - Ralph Koh (Developer A)
    - Jenn Fang (Developer B)
    - Jeffrey Kong (Developer D)
    - Ho Wai Hong (Developer E)
- **Topic**: Capstone deliverables and readiness for the 27 November demo after PR #107
- **PR / commit / document name**: [Instructor main at `37d6210`](https://github.com/fde-sctp-aieng-FT-Cohort1/team2_merlion_express/tree/37d6210), [PR #104: manual eval runner](https://github.com/fde-sctp-aieng-FT-Cohort1/team2_merlion_express/pull/104), [PR #105: follow-up UI](https://github.com/fde-sctp-aieng-FT-Cohort1/team2_merlion_express/pull/105), [PR #106: scenario workbook](https://github.com/fde-sctp-aieng-FT-Cohort1/team2_merlion_express/pull/106), [PR #107: online search and local backup](https://github.com/fde-sctp-aieng-FT-Cohort1/team2_merlion_express/pull/107)

## Scope

Checked the [client brief](../../CLIENT_BRIEF.md), [course checkpoints](../../CHECKPOINTS.md) and [team plan](../01-Plans_Status/Capstone_TEAM_PLAN_v0.6.md) against the tracked implementation, submission documents and recorded test evidence. Both checkpoints are marked complete. The final sprint is Thu 26 Nov, 09:00–12:00 SGT, and demo day is Fri 27 Nov, 09:00–13:00 SGT.

| Deliverable | Status | Evidence |
| --- | --- | --- |
| Working AI application | Implemented; previously demonstrated live | Complaint triage, order selection, citations, weekly reporting and a course LLM follow-up are documented. PR #105 is now merged. It improves follow-up prompts and help text. Broader free-text answers remain limited. [Demo storyline](../06-Releases/demo_storyline.md) · [Live UI test record](../04-Testing_Evals/D_test_record_2026-11-22.md) |
| Ingestion across source types | Implemented | SQL, the case workbook, POD and rate-card images, complaint emails and the Resolution Guide are covered. The app also uses GPS logs. The workbook reconciles 505 source rows to 500 canonical cases, with 5 zones and 38 drivers unresolved. [Data quality report](../04-Testing_Evals/data_quality_report.md) |
| Semantic search for related emails | Merged; optional for live triage | PR #107 enables a paid OpenAI embedding index and retains a free local index. Live triage only ranks source-verified emails tied to an explicit V1/V2 order, and none of the 90 supplied emails carry that qualifier. The paid query path is therefore outside the standard live complaint demo on this corpus. [Retrieval design](../02-Design/api-catalog_v1.4.md) · [Search setup](../../backend/unstructured/README.md) |
| Architecture and Mermaid diagrams | Present on instructor main | The overall architecture, unstructured data flow and cleaned schema ER diagrams cover the course requirement. [Overall architecture](../02-Design/architecture_overall_v1.1.md) · [Unstructured architecture](../02-Design/architecture_unstructured.md) · [Database design](../02-Design/database-design_2026-11-16.md) |
| One-page data quality report | Draft | A/B findings are in the repository. The consolidated one-page version remains open. [B tasklist](../01-Plans_Status/Developer-B_tasklist.md) |
| Live demo and pitch | Storyline ready; final rehearsal evidence open | The storyline and Q&A exist. The final deck, timing and operator handoff remain unverified. [Demo checklist](../06-Releases/demo_checklist.md) |

## Findings

### `backend/api_service/evidence.py` and `backend/api_service/app.py`

- **[P2] Rehearse the online ranking path and its fallback separately.** A complaint with verified V1/V2 email evidence may send one allowlisted category phrase to the embedding endpoint, with one attempt and a three-second timeout. A failed query keeps the exact-match order, but ranking still runs inside the shared five-second evidence budget, so a slow query combined with slow local evidence work can leave the whole bundle unavailable. Use the supplied-data case for the main demo, and use a synthetic V1/V2 case to exercise paid ranking and degraded behavior if the team wants to demonstrate search specifically. [Query and fallback](../../backend/unstructured/vector_index.py) · [API catalog](../02-Design/api-catalog_v1.4.md)

### `docs/04-Testing_Evals/api_spend.md` and `docs/02-Design/api-catalog_v1.4.md`

- **[P2] Align the appendix wording on privacy, accuracy and cost.** First-time cloud indexing sends masked source chunks, whereas live complaint ranking sends only the category phrase. The ledger estimates about US$0.0001 for the recorded cloud index build and US$0.3188 for the runs recorded there, against a US$50 budget. Keep those figures separate from provider billing and end-to-end answer accuracy.
- **[P3] Reconcile the spend documentation and counts.** PR #107 logs query embeddings, but the catalog still describes them as lacking spend entries, and the answer logger omits the paid-call count. Correct the catalog and confirm the call count before quoting the dashboard figure. [Spend log](../04-Testing_Evals/api_spend.md) · [Answer logger](../../backend/api_service/answer.py)

### `docs/04-Testing_Evals/data_quality_report.md`

- **[P1] Finalise the one-page report.** The current document compiles A/B evidence and reads as working notes. Jenn should condense it to one page and reconcile the GPS wording with the [API catalog](../02-Design/api-catalog_v1.4.md): the client authorized the extra +8-hour alignment for conditional use under Q09, and vendor confirmation remains pending.

### `docs/04-Testing_Evals/test_scenarios_2026-11-23b.xlsx` and `evals/complaint_api_http_runner.py`

- **[P1] Record an end-to-end run on the demo laptop.** The merged workbook has 44 scenarios and zero recorded run statuses. The local 24 Nov replacement workbook also has 44 scenarios and zero recorded run statuses, and this session could not repeat the seven live SQL cases. Record the tested commit and results for the agreed demo scenarios, including SQL and image citations, weekly reporting, refusal, and recovery.
- **[P2] Report coverage across the runners.** The 26-case HTTP golden set covers complaint and session paths. PR #104 adds a separate MySQL outage/recovery runner, and weekly endpoints remain outside the default HTTP golden set. Publish the outcomes for both paths alongside the HTTP results. [Eval handoff](../03-Handoffs/John_2026-11-22-evals-golden-set-gaps.md) · [Manual runner](../../evals/manual_test_runner.py)

### `docs/06-Releases/demo_checklist.md`

- **[P1] Record the final pitch and live demo rehearsal.** The repository contains the storyline, but no final pitch deck or recorded sign-off for timing, hostile rehearsal, or the app operator and backup. Jeffrey and Wai Hong should record the deck location, pitch and demo times, and the operator assignments.

## Checks

- **Run / result**: On merged `37d6210`, the backend/database suite passed **388 tests and 126 subtests**, including the new search tests with simulated transport. The HTTP golden set returned **19 passed, 7 skipped** using only the database settings from `.env` with external HTTP blocked and the project OpenAI key disabled. Frontend lint and the live build passed on `39cc74c`, and PR #107 has no frontend changes. The team recorded **26/26 HTTP passes with MySQL on 22 Nov**, before PR #107. Both workbook counts were checked directly.
- **Not verified**: Local MySQL access remains blocked in this session, so the seven SQL cases did not rerun. No fresh paid embedding or course LLM call was made. The manual outage/recovery run, venue network behavior, final rehearsal and final deck still need evidence.

## Next Step

| S/N | Name | Task |
| --: | --- | --- |
| 1 | Jenn Fang, with Ralph and team input | Finish the one-page data quality report and reconcile the GPS caveat by the 26 Nov final sprint. |
| 2 | Ho Wai Hong and John Phang | Run the SQL-backed golden set and demo acceptance scenarios on the demo laptop. Capture pass/fail/skip by commit, plus weekly and dependency-loss results. |
| 3 | Ralph Koh and Ho Wai Hong, with John Phang | Verify the demo laptop has the expected index and rehearse exact-match fallback with the embedding service unavailable. If showing online ranking, use a separate synthetic V1/V2 case and record the result and latency. |
| 4 | John Phang and Ralph Koh | Reconcile the spending notes and answer-call count, and brief Jeffrey on what search does and when it runs. |
| 5 | Jeffrey Kong, with Ho Wai Hong and John Phang | Link the final deck, time the pitch and demo, confirm the technical claims, and record the operator and backup. |
