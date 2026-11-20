# Review

- **Date-Timestamp**: 2026-11-20 13:33 SGT
- **From**: John Phang (draft for review)
- **To**:
  - Jenn Fang (Developer B)
  - John Phang (Developer C)
- **Topic**: MySQL weekly source, HTTP behavior, and reconciliation
- **PR / commit / document name**: [PR #41](https://github.com/fde-sctp-aieng-FT-Cohort1/team2_merlion_express/pull/41), head `97106c3998d978a29232d06a9bbe8af91500835e`, base `324bf66b0dbb347d74451aba49efa880d122cfc7`

## Scope

Reviewed the four changed files against the weekly API contract and the existing SQL view definitions. Request changes to the source and checker before merge. The live API still uses the default unavailable weekly source.

## Findings

### `backend/api_service/weekly.py`

- **[P2] Return 404 for weeks outside published coverage (lines 102–139).** A valid Monday absent from both views returns HTTP 200 with zero complaints because both sums are zero. Use the published coverage to identify uncovered weeks and raise `WeeklyNotFound`. Keep zero as a valid count for a covered week. [Source](https://github.com/fde-sctp-aieng-FT-Cohort1/team2_merlion_express/blob/97106c3998d978a29232d06a9bbe8af91500835e/backend/api_service/weekly.py#L102-L139) · [API contract](https://github.com/fde-sctp-aieng-FT-Cohort1/team2_merlion_express/blob/97106c3998d978a29232d06a9bbe8af91500835e/docs/02-Design/api-catalog_v1.0.md#L73-L85)
- **[P2] Handle MySQL connection and query failures on both routes (lines 89–110 and 116–133).** MySQL exceptions escape the source, and injecting it produces HTTP 500 for both the week list and detail during an outage. Translate those failures to `WeeklyUnavailable` and make the list endpoint handle that condition alongside the existing detail endpoint. [Source](https://github.com/fde-sctp-aieng-FT-Cohort1/team2_merlion_express/blob/97106c3998d978a29232d06a9bbe8af91500835e/backend/api_service/weekly.py#L89-L110) · [Routes](https://github.com/fde-sctp-aieng-FT-Cohort1/team2_merlion_express/blob/97106c3998d978a29232d06a9bbe8af91500835e/backend/api_service/app.py#L224-L240)
- **[P2] Read the two breakdowns from the same snapshot (lines 116–139).** Each view query opens a separate connection, so a load committed between the reads can produce a false reconciliation error or a mixed report if the grand totals happen to agree. Read both views in a single consistent transaction or from the same published run. [View reads](https://github.com/fde-sctp-aieng-FT-Cohort1/team2_merlion_express/blob/97106c3998d978a29232d06a9bbe8af91500835e/backend/api_service/weekly.py#L112-L139)
- **[P2] Return the available Unknown counts in the weekly totals (lines 169–175).** The breakdowns already contain the Unknown buckets, but the response always sets the corresponding totals to null. The frontend therefore leaves the Unknown KPI blank even for a week with known unresolved counts. Set each total from the matching Unknown bucket, using zero when a covered week has none. [Response fields](https://github.com/fde-sctp-aieng-FT-Cohort1/team2_merlion_express/blob/97106c3998d978a29232d06a9bbe8af91500835e/backend/api_service/weekly.py#L169-L181)

### `database/check_weekly_views.py`

- **[P2] Reconcile against eligible complaints and check the expected load (lines 36–51 and 112–120).** The script compares view totals to all dated cases, but both views exclude compliments. It fails valid data containing compliments and passes empty tables. Apply the same eligibility rules when building the expected counts and separately check the loaded case count against the approved source run. [Checker](https://github.com/fde-sctp-aieng-FT-Cohort1/team2_merlion_express/blob/97106c3998d978a29232d06a9bbe8af91500835e/database/check_weekly_views.py#L103-L127)

## Checks

- **Run / result**: 66 API and 37 database unit tests passed. Trial merge and diff whitespace checks passed. Focused TestClient checks reproduced the false zero, both HTTP 500 responses, and null Unknown totals. Simulated query responses reproduced both checker defects.
- **Not verified**: Live view reconciliation on the local MySQL instance. The configured credentials were rejected, so the PR's reported live counts were not independently confirmed.

## Next Step

| S/N | Name | Task |
| --: | --- | --- |
| 1 | Jenn Fang | Correct coverage, snapshot consistency, Unknown totals and the reconciliation checks. |
| 2 | Jenn Fang and John Phang | Define the source failure behavior on both HTTP routes and verify it before wiring live weekly reporting. |
