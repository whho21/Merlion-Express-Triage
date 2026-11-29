# Review

- **Date-Timestamp**: 2026-11-19 23:35 SGT
- **From**: Codex
- **To**:
  - Jenn Fang (Developer B)
  - John Phang (Developer C)
- **Topic**: Current Case Log workbook, rerun behavior, and weekly SQL views
- **PR / commit / document name**: [PR #26 — Complete case cleaning and live SQL reconciliation](https://github.com/fde-sctp-aieng-FT-Cohort1/team2_merlion_express/pull/26), head `441863dc1d2bf0246ab73d557621bf9cea3e70ae`, target `main` at `ee085190fd6672dc72ee2a1a39e7681ccdb6dbd4`

## Scope

Reviewed the raw and cleaned loaders, duplicate lineage, workbook reconciliation, weekly views, and fresh-scratch migration instructions. The loader is accepted for the current Case Log workbook (`CS_case_log_Oct25-Jun26.xlsx`), subject to the runbook changes below. This approval limits the input to that workbook. The same workbook can be rerun in scratch for verification. The team will redesign ingestion before importing the next workbook.

## Findings

### `database/load_clean_cases.py`

- **[P1] A successful rerun replaces case IDs and clears enrichment (lines 188–189 and 225–266).** The loader deletes all cleaned cases and lineage rows, then recreates them with fresh IDs and without existing order or driver attribution. Counts can still reconcile after that loss. Document that rerunning the current workbook is a full rebuild. Run it before enrichment and use a scratch database for repeat verification once the shared database has been enriched. [Reviewed lines](https://github.com/fde-sctp-aieng-FT-Cohort1/team2_merlion_express/blob/441863dc1d2bf0246ab73d557621bf9cea3e70ae/database/load_clean_cases.py#L188-L266)
- **[P1] Successive batches require redesign (lines 134–186 and 309–330).** The cleaned loader checks for 505 raw rows across the database, five duplicate copies, and 500 canonical cases, so a second workbook added to the raw table fails reconciliation. Deferred while this release processes the current workbook. Before the next import, process by batch, preserve existing case IDs and enrichment, and test a smaller second batch containing a new case and an approved overlap, followed by a replay of that batch. [Reviewed lines](https://github.com/fde-sctp-aieng-FT-Cohort1/team2_merlion_express/blob/441863dc1d2bf0246ab73d557621bf9cea3e70ae/database/load_clean_cases.py#L134-L186)

### `database/load_case_log.py`

- **[P1] The raw loader rejects other batch sizes (lines 80–98).** The raw loader enforces 505 rows before inserting. As part of the deferred redesign, make validation and reconciliation batch-specific and retain 505 as the expected count for the initial workbook. [Reviewed lines](https://github.com/fde-sctp-aieng-FT-Cohort1/team2_merlion_express/blob/441863dc1d2bf0246ab73d557621bf9cea3e70ae/database/load_case_log.py#L80-L98)

### `database/case_log_migration.sql`

- **[P2] The driver view breaks the documented fresh-scratch migration (lines 74–85).** The guide applies the migration to an empty schema, where the view's `drivers` dependency is absent. Add and verify the seed prerequisite in the guide or move the views into a separate migration applied after operational data is seeded. [Migration](https://github.com/fde-sctp-aieng-FT-Cohort1/team2_merlion_express/blob/441863dc1d2bf0246ab73d557621bf9cea3e70ae/database/case_log_migration.sql#L74-L85) · [Scratch guide](https://github.com/fde-sctp-aieng-FT-Cohort1/team2_merlion_express/blob/441863dc1d2bf0246ab73d557621bf9cea3e70ae/database/case_log_loader.md#L32-L50)
- **[P2] Weekly driver and zone attribution is provisional (lines 74–97).** Each initial complaint falls into `Unknown` for driver because the loader leaves `driver_id` empty, and the zone view uses the normalized Case Log zone without identifying it as a fallback. A rerun also wipes any driver links added later. Keep the views out of the live weekly API until delivery-record driver and address-derived zone attribution, including the labelled Case Log fallback, are verified. [Weekly views](https://github.com/fde-sctp-aieng-FT-Cohort1/team2_merlion_express/blob/441863dc1d2bf0246ab73d557621bf9cea3e70ae/database/case_log_migration.sql#L74-L97)

## Checks

- **Run / result**: All 21 raw and cleaned loader unit tests passed. `git diff --check` passed. Applying the PR's rules to the source workbook produced 505 source rows mapping to 500 canonical cases, with five duplicate copies across three groups and four canonical cases opened in July.
- **Not verified**: Live MySQL migration, rollback, persisted lineage, and the reported complaint ambiguity and citation smoke test. The isolated MySQL server failed during startup.

## Next Step

Request changes for the runbook and fresh-scratch setup before merge. Scope this release to the current Case Log workbook.

| S/N | Name | Task |
| --: | --- | --- |
| 1 | Jenn Fang | Document the supported workbook, safe execution order, and full-rebuild behavior on rerun. Fix the fresh-scratch setup and verify it on MySQL. |
| 2 | Jenn Fang and John Phang | Redesign and verify incremental, replay-safe loading before importing the next batch. |
| 3 | John Phang and Jenn Fang | Verify driver and zone attribution before connecting the weekly views to the live API. |
