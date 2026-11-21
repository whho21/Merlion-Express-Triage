# Review

- **Date-Timestamp**: 2026-11-20 07:38 SGT
- **From**: John
- **To**:
  - Jenn Fang (Developer B)
  - John Phang (Developer C)
- **Topic**: SQL ingestion, cleaned case reconciliation, and provider integration
- **PR / commit / document name**: [PR #31](https://github.com/fde-sctp-aieng-FT-Cohort1/team2_merlion_express/pull/31), head `deae139fc3d41c8ada7d51ce1d7dd224d7e072c1`, tested against main `c8e7fa6a5ce1cb0fedfc9ba1d72bfe2ad3698154`

## Scope

Reviewed Developer B's ingestion changes, case identity and attribution, reconciliation, and SQL provider. Request changes before merge. A trial merge with current main conflicts in `backend/api_service/service.py` and `backend/api_service/tests/test_sql_provider.py`. Preserve PR #35's promised-date behavior and PR #31's candidate status when resolving the conflicts.

## Findings

### `database/new_data_ingestion.md`

- **[P1] The staging import can replace live operational tables (lines 55–60 and 174–180).** The supplied dump executes `USE merlion_express` and drops and recreates `drivers`, `orders`, and `deliveries`; the database passed on the command line is only the initial selection. Use a separate MySQL instance for the staging import, or use a verified staging-only dump and credentials without access to the live schema.
- **[P2] Scope the Case Log instructions to the current workbook (lines 441–496).** Updating the rule version and reconciliation script is insufficient for a revised workbook. The raw loader rejects other row counts, a changed 505-row file has a new hash and adds another set of raw rows, and the cleaned loader then rejects the combined count. Document replay of the same workbook as the supported operation and require a separate staging and reconciliation plan before loading a revised or additional workbook. [Raw loader](https://github.com/fde-sctp-aieng-FT-Cohort1/team2_merlion_express/blob/deae139fc3d41c8ada7d51ce1d7dd224d7e072c1/database/load_case_log.py#L82-L105) · [Cleaned loader](https://github.com/fde-sctp-aieng-FT-Cohort1/team2_merlion_express/blob/deae139fc3d41c8ada7d51ce1d7dd224d7e072c1/database/load_clean_cases.py#L250-L260)

### `database/load_clean_cases.py`

- **[P2] Reject order candidates created after the case opened (lines 151–184 and 327–334).** Both lookup branches ignore the parsed opening date. Replaying the matching logic against the supplied workbook and SQL dump found 19 canonical cases whose selected order was created after the case opened. Treat a later order as an identity conflict and leave the link unresolved pending review. [Lookup](https://github.com/fde-sctp-aieng-FT-Cohort1/team2_merlion_express/blob/deae139fc3d41c8ada7d51ce1d7dd224d7e072c1/database/load_clean_cases.py#L151-L184)
- **[P2] Preserve evidence-backed attribution on workbook replay (lines 421–448).** The update retains existing case IDs, but overwrites the driver, zone, and provenance with values recomputed from the workbook. The documented sequence also jumps straight from the cleaned loader to reconciliation. Make replay preserve verified enrichments or recompute them before publishing, and verify unchanged IDs, attribution and provenance as well as row counts. [Update](https://github.com/fde-sctp-aieng-FT-Cohort1/team2_merlion_express/blob/deae139fc3d41c8ada7d51ce1d7dd224d7e072c1/database/load_clean_cases.py#L421-L448) · [Run guide](https://github.com/fde-sctp-aieng-FT-Cohort1/team2_merlion_express/blob/deae139fc3d41c8ada7d51ce1d7dd224d7e072c1/database/new_data_ingestion.md#L462-L483)

### `database/populate_clean_identity.py`

- **[P2] Keep driver attribution unknown without delivery evidence (lines 35–67).** The enrichment updates cases with a matching delivery and leaves existing log-derived IDs in place for all others. The supplied data contains 220 canonical cases with a recognized log driver but no qualifying delivery-backed link under this path. Keep raw driver codes in source lineage and populate reporting `driver_id` from a supported delivery record, per Q18. [Enrichment](https://github.com/fde-sctp-aieng-FT-Cohort1/team2_merlion_express/blob/deae139fc3d41c8ada7d51ce1d7dd224d7e072c1/database/populate_clean_identity.py#L35-L67)

### `database/populate_clean_zones.py`

- **[P2] Give the address-derived zone priority over a Case Log zone (lines 76–106).** The address lookup only runs for cases whose reporting zone is null, so an existing Case Log zone wins even when the address maps to a different zone. The supplied workbook and SQL dump have five such disagreements under the PR's matching rules. Evaluate the address first and label the Case Log fallback explicitly, per Q26. [Enrichment](https://github.com/fde-sctp-aieng-FT-Cohort1/team2_merlion_express/blob/deae139fc3d41c8ada7d51ce1d7dd224d7e072c1/database/populate_clean_zones.py#L76-L106)

## Checks

- **Run / result**: 33 database unit tests and 32 API/provider unit tests passed at the PR head. The 15-file implementation commit passed `git diff --check`. Compared the 500 canonical workbook groups with the supplied SQL dump in memory and confirmed the dump's schema-selection and table-replacement statements. The trial merge found the two conflicts listed above.
- **Not verified**: Live MySQL import, upgrade, repeat load and full API evaluation. The data findings are offline reproductions against the supplied inputs.

## Next Step

| S/N | Name | Task |
| --: | --- | --- |
| 1 | Jenn Fang | Fix the staging instructions, scope the workbook procedure, correct attribution, and verify replay with unchanged source data. |
| 2 | Jenn Fang and John Phang | Resolve the merge conflicts, preserve promised dates and candidate status, and rerun the relevant tests on the merged result. |
