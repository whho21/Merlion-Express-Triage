# Tasklist — Developer C

**Owner:** John Phang

**Scope:** Python API, agent services, state/guardrails and Captain coordination

**Updated:** 22 Nov 2026 (SGT). Source of truth: [team plan v0.6](Capstone_TEAM_PLAN_v0.6.md).

Status: ⏳ planned, 🚧 in progress, ✅ verified complete, 🙅 cancelled. Mark complete only with a PR/evidence link and an executed acceptance check. Initial audit observations do not establish that this owner's implementation is complete. Each owner verifies local data, supplies cases, fixes their own component and writes developer-reviewed dependent-work handoffs. Client data and secrets stay outside Git.

Checkpoint 1 (Fri 20 Nov, 17:00 SGT) has passed; Checkpoint 2 is **Mon 23 Nov, 09:00 SGT**.

| S/N | Task / evidence of completion | Planned end | Status |
|---:|---|---|---|
| 1 | Review technical accuracy of client questions framed with Jeffrey after archive check; send official emails; log actual date/replies and project impact; track deadline risks. *Client answers are logged through batch 3 (Q41–Q43, 22 Nov); daily tracking and deadline-risk review continue.* | 16–17 Nov, then daily | 🚧 |
| 2 | Confirm endpoint capabilities/rates/budget and minimum Python stack with measured smoke sample. *Confirmed by the measured smoke samples recorded in [api_spend.md](../04-Testing_Evals/api_spend.md) (16 Nov) and the pinned FastAPI stack in `backend/api_service/requirements.txt`.* | 16–17 Nov | ✅ |
| 3 | Publish API/tool/citation/session/error/telemetry contracts and synthetic examples; give E a working runner starter and case schema. *Contracts, synthetic examples and the runner starter merged as [PR #17](https://github.com/fde-sctp-aieng-FT-Cohort1/team2_merlion_express/pull/17); D accepted and froze the [HTTP-01–03/06 contract](../02-Design/frontend-ui-contract-draft.md) and E's runner is verified working.* | 17 Nov | ✅ |
| 4 | Implement thin validated HTTP routes and agent service; connect D React and B candidate lookup. *All six endpoints, the live MySQL provider and the cited image/weekly routes are implemented and merged ([PR #17](https://github.com/fde-sctp-aieng-FT-Cohort1/team2_merlion_express/pull/17), [TOOL-05 handoff](../Archive/John_2026-11-17-tool05-sql-provider.md)).* | 18–20 Nov | ✅ |
| 5 | Compile proposed architecture and Mermaid flow with A/B/D; record recommendation-only boundary | 20 Nov, 17:00 | ✅ |
| 6 | Deliver the first live React → FastAPI → cited SQL/image flow with D and E using the current Python workflow and SQLite sessions. Preserve candidate clarification and abstain when evidence or policy is insufficient. Keep retrieval, assessment and answer validation in callable stages. Record the joint smoke result, including citation checks and recovery after restart. *Verified live with D on 21–22 Nov, including citation checks and restart recovery ([D run log](../04-Testing_Evals/D_run_log_2026-11-21.md), [test record](../04-Testing_Evals/D_test_record_2026-11-22.md)).* | 20 Nov internal; 23 Nov, 09:00 checkpoint | ✅ |
| 7 | Implement persistent sessions/restart, deterministic input refusals, output checks, evidence validation and bounded dependency failure handling. *Sessions survive restart with deterministic refusals, validation and bounded failure handling, covered by the 26-case golden set and D's live runs ([golden_cases.md](../../evals/golden_cases.md)).* | 24 Nov | ✅ |
| 8 | Own model telemetry/daily spend, review E runner/configuration and contribute eight cases including five kill-shot phrasings and at least two refusals. *26 cases with four refusals and five kill-shots contributed ([eval cases handoff](../Archive/John_2026-11-17-eval-cases-http01-03.md)); request telemetry and answer-model spend logging are live, with the 22 Nov ledger probe in [api_spend.md](../04-Testing_Evals/api_spend.md).* | 24 Nov | ✅ |
| 9 | Document backend recovery, coordinate five attributable contributions, checkpoint merges and submission; validate Jeffrey’s pitch claims and lead technical Q&A. *Checkpoint 1 evidence is merged ([submission](../06-Releases/CHECKPOINT_1_SUBMISSION.md)); backend recovery documentation, pitch validation and Q&A continue to 27 Nov.* | 20–27 Nov | 🚧 |

LangGraph is an optional design review for C after Checkpoint 1 and verification of task 6. Use the [complaint workflow decision](../02-Design/architecture_overall.md#complaint-workflow-decision) to decide whether a concrete need justifies a prototype. Evaluate any prototype with the existing HTTP and recovery cases before changing the runtime.

## Table creation and repeatable loading — current versus future

Current phase: persistent sessions and the live API/agent/policy checks are implemented; manifest-based orchestration linking consistent SQL and file versions remains the pending piece. meta_source_documents and meta_ingestion_runs are future enhancements; do not make current loading depend on those tables.

**Status:** Current case-table migrations/loaders and views are implemented and verified (500 canonical cases; [data quality report](../04-Testing_Evals/data_quality_report.md)); existing A extraction/search remains a separate implemented component. See [phase-labelled database inventory](../02-Design/database-design_2026-11-16.md#3-complete-proposed-data-table-inventory) for all final-state tables, owners and statuses. Current owners must supply teammate-runnable setup/batch code and checks; future SQL deliverables require a promotion decision first.
