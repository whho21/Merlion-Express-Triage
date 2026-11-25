# Tasklist — Developer B

**Owner:** Jenn Fang

**Scope:** Python/pandas profiling, data cleaning, MySQL, identity and analytics

**Updated:** 22 Nov 2026 (SGT). Source of truth: [team plan v0.6](Capstone_TEAM_PLAN_v0.6.md).

Status: ⏳ planned, 🚧 in progress, ✅ verified complete, 🙅 cancelled. Mark complete only with a PR/evidence link and an executed acceptance check. Initial audit observations do not establish that this owner's implementation is complete. Each owner verifies local data, supplies cases, fixes their own component and writes developer-reviewed dependent-work handoffs. Client data and secrets stay outside Git.

Checkpoint 1 (Fri 20 Nov, 17:00 SGT) has passed; Checkpoint 2 is **Mon 23 Nov, 09:00 SGT**.

| S/N | Task / evidence of completion | Planned end | Status |
|---:|---|---|---|
| 1 | Reproduce audit counts in native MySQL; document common raw import and reconcile loaded counts with all five setups. *The import is documented and audit counts reproduce with all five developers' setups confirmed; reconciliation checks pass ([data quality report](../04-Testing_Evals/data_quality_report.md)).* | 17–20 Nov | ✅ |
| 2 | Profile SQL/GPS using pandas; investigate composite identities, delivery gaps, postal semantics and time alignment; update audit/traps. *Pandas findings on identities, delivery gaps, postal semantics and GPS time alignment are recorded in the [data quality report](../04-Testing_Evals/data_quality_report.md) and [trap list](../05-Reviews/trap_list_2026-11-16.md).* | 20 Nov, 17:00 | ✅ |
| 3 | Verify structured questions Q01/Q03–Q06 with A/E; John sends; preserve unresolved business rules. *Client answers for Q01/Q03–Q06 are logged in the [client Q&A workbook](../00-Biz_Requirements/client_qa_v04_draft1.xlsx) with unresolved rules preserved.* | 16–17 Nov | ✅ |
| 4 | Agree extraction/lookup/tool schemas with A/C; publish fixture and cleaned Mermaid ER | 17 Nov contracts; 20 Nov, 17:00 ER | ✅ |
| 5 | Build idempotent cleaned loaders and candidate lookup using system_version/order_id; preserve raw timestamps and postal text. *Idempotent loaders, zone/driver enrichment and reconciliation checks are merged and verified (505 raw rows → 500 canonical cases); candidate lookup moved to C and shipped in [PR #17](https://github.com/fde-sctp-aieng-FT-Cohort1/team2_merlion_express/pull/17).* | 18–23 Nov | ✅ |
| 6 | Expose cited delivery/POD/GPS/date-sensitive rate tools; use A sample for Friday image integration; do not infer missing rates/attempts. *The cited delivery, POD, GPS and date-sensitive rate tools are live and verified on data, including image links ([test record](../04-Testing_Evals/D_test_record_2026-11-22.md)).* | 20 Nov internal; 23 Nov, 09:00 checkpoint | ✅ |
| 7 | Implement weekly driver/zone aggregates only with approved case/time/dedup/zone definitions; expose unknowns and limitations. *B's confirmed definitions (issue #73) are applied in [PR #75](https://github.com/fde-sctp-aieng-FT-Cohort1/team2_merlion_express/pull/75); both weekly views publish 500 canonical complaints with unknown attribution ([data quality report](../04-Testing_Evals/data_quality_report.md)).* | 23–24 Nov; client-dependent | ✅ |
| 8 | Supply six checkable data/analytics cases, source-tool telemetry and independently verified totals; fix own failures. *Executed loader and weekly-total verification is recorded in the [data quality report](../04-Testing_Evals/data_quality_report.md); the six allocated golden-set cases are still to be supplied.* | 24 Nov | 🚧 |
| 9 | Compile one-page quality report including unresolved limitations and cleaning decisions from all owners. *The A and B sections of the [data quality report](../04-Testing_Evals/data_quality_report.md) are compiled; contributions from C/D/E remain outstanding.* | 26 Nov | 🚧 |

## Table creation and repeatable loading — current versus future

Current phase: the case tables and both weekly views are created, loaded and verified, with repeatable loaders and reconciliation checks in `database/`. Join preserved instructor tables using validated system/order identity. Keep reviewed GPS/zone tools file-backed where appropriate. Cleaned operational/GPS/zone tables are future enhancements, not current dependencies.

**Status:** Current case-table migrations/loaders and views are implemented and verified (500 canonical cases; [data quality report](../04-Testing_Evals/data_quality_report.md)); existing A extraction/search remains a separate implemented component. See [phase-labelled database inventory](../02-Design/database-design_2026-11-16.md#3-complete-proposed-data-table-inventory) for all final-state tables, owners and statuses. Current owners must supply teammate-runnable setup/batch code and checks; future SQL deliverables require a promotion decision first.
