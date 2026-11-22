# Risks, Issues and Decisions

## R-I-D Legend

- Risk: a potential future problem.
- Issue: a problem already happening.
- Decision: a choice made or awaiting agreement.
- Status: ✅ CLOSED marks a verified done item with evidence; Open and Monitoring items stay live.

## Log

| S/N | R-I-D | Desc | Owner | Date Raised | action/when/progress | Status |
| --: |:--:|---|---|--:|---|:--:|
| 1 | Decision | Five-developer ownership recorded in v0.5: A Ralph, B Jenn Fang, C John, D Jeffrey, E Ho Wai Hong | John | 14 Nov 2026 | Ownership stands as recorded, with all five contributors' work merged through Checkpoint 1 | ✅ CLOSED |
| 2 | Decision | Confirm instructor-repository PR/merge and team-backup sync workflow; verify individual commit attribution | John | 14 Nov 2026 | The instructor repository is the submission target per `TEAM_WORK_GUIDE.md`, and Checkpoint 1 evidence was merged with attributed commits | ✅ CLOSED |
| 3 | Decision | Confirm React as frontend baseline; any switch to Streamlit changes ownership and integration work | D/team | 14 Nov 2026 | React was ratified and is the delivered frontend with demo/live profiles; the Streamlit contingency was never needed | ✅ CLOSED |
| 4 | Decision | Use FastAPI and explicit Python orchestration for the checkpoint, with SQLite sessions and A's FAISS retrieval index | C with A/B | 14 Nov 2026 | FastAPI + explicit Python services + SQLite sessions + FAISS is the delivered live stack; LangGraph stays a deferred design option ([decision](../02-Design/architecture_overall_v1.0.md#complaint-workflow-decision)) | ✅ CLOSED |
| 5 | Risk | Unknown class API capabilities, rates and team budget could constrain OCR, embeddings and model use | C | 14 Nov 2026 | Capabilities, rates and budget were confirmed by measured smoke samples in [api_spend.md](../04-Testing_Evals/api_spend.md) (US$0.32 of US$50; credit restored 22 Nov) | ✅ CLOSED |
| 6 | Risk | Repeated OCR/extraction runs could consume the API budget | A | 14 Nov 2026 | One coordinated paid run (US$0.32 of US$50) is cached by image + prompt + model, so unchanged re-runs are free | ✅ CLOSED |
| 7 | Risk | Brief/package mismatches and source authority or timezone uncertainties may block correct answers | A/B draft; John sends | 14 Nov 2026 | The case log and Resolution Guide were supplied and client answers Q01–Q43 are logged with the resulting rules applied in code | ✅ CLOSED |
| 8 | Risk | Data audit may delay backend/frontend integration | C/D | 14 Nov 2026 | Synthetic contracts landed on 17 Nov and live integration proceeded during the audit, verified by D on real data | ✅ CLOSED |
| 9 | Risk | UI and shared evaluation work may compete for delivery time | D/E/C | 14 Nov 2026 | The D/E ownership split held and both the React journeys and the runner were delivered without an unmanaged conflict | ✅ CLOSED |
| 10 | Risk | Agent workflow or loaders may become integration bottlenecks | C or B/team | 14 Nov 2026 | TOOL-05 moved to C and shipped (PR #17) and B's loaders/views are live, so no integration bottleneck materialised | ✅ CLOSED |
| 11 | Decision | Recommendation-only MVP versus executing refunds or other consequential actions | C/team | 14 Nov 2026 | The recommendation-only boundary is documented in the [architecture](../02-Design/architecture_overall_v1.0.md) and [API catalog](../02-Design/api-catalog_v1.1.md), with no execution endpoint | ✅ CLOSED |
| 12 | Risk | Client data or keys could enter commits, screenshots, traces or portfolio deployment | All | 14 Nov 2026 | Client-bearing artifacts and secrets stay out of Git, with staged-file inspection before each PR through the 27 Nov demo | Open |
| 13 | Risk | C has too many cross-cutting responsibilities, while B and D also face dense integration work | John/team | 15 Nov 2026 | Superseded by the five-developer allocation in v0.5/v0.6; capacity is tracked as item 16 | ✅ CLOSED |
| 14 | Issue | Local tabular directory is empty; CS case log and Resolution Guide unavailable | B/A; E checks package; John sends | 16 Nov 2026 | The case log and Resolution Guide arrived (Q01/Q02) and load as 505 raw rows → 500 canonical cases | ✅ CLOSED |
| 15 | Issue | Historical rates, zone/service definitions, POD/event coverage and GPS time semantics unresolved | A/B; John sends | 16 Nov 2026 | Rates, zones, POD coverage and GPS time semantics are answered (Q03–Q06, Q09) and applied in code | ✅ CLOSED |
| 16 | Risk | API/agent and Captain duties may compete on C's critical path | John/team | 16 Nov 2026 | C's combined load remains on the critical path to 27 Nov, with bounded reassignment available at the daily sync | Monitoring |
| 17 | Decision | Checkpoint 1 moved to Fri 20 Nov 2026, 17:00 SGT | John | 16 Nov 2026 | Checkpoint 1 ran on Fri 20 Nov as recorded, with instructor root originals retained | ✅ CLOSED |
| 18 | Risk | Five separate full extraction runs waste budget and produce inconsistent local artifacts | A/C; E verifies setup | 16 Nov 2026 | One coordinated paid extraction is cached and each developer verifies equivalent local data without extra paid runs | ✅ CLOSED |
| 19 | Decision | Jeffrey leads business narrative, pitch deck and client-facing demo; Ralph owns chunking/embedding/indexing/retrieval | Jeffrey/Ralph; John coordinates | 16 Nov 2026 | Ownership stands as decided, with A's retrieval live and the pitch rehearsing on 24 Nov; operator/backup is chosen then | ✅ CLOSED |
| 20 | Decision | TOOL-05 live structured provider (`backend/api_service/sql_provider.py`) ownership moves B → C; agreed with Jenn 17 Nov. C implements/owns the provider and adapter; B retains data loading, counting/zone definitions, weekly views and analytics | John | 17 Nov 2026 | TOOL-05 is implemented, verified live and merged as [PR #17](https://github.com/fde-sctp-aieng-FT-Cohort1/team2_merlion_express/pull/17); residual interface decisions live in [API catalog §8](../02-Design/api-catalog_v1.1.md#8-contract-decisions-still-to-confirm) | ✅ CLOSED |
