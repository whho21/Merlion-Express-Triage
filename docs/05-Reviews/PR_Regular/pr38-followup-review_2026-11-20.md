# Review

- **Date-Timestamp**: 2026-11-20 12:56 SGT
- **From**: John Phang (draft for review)
- **To**:
  - Jenn Fang (Developer B)
  - John Phang (Developer C)
- **Topic**: PR 38 after conflict resolution
- **PR / commit / document name**: [PR #38](https://github.com/fde-sctp-aieng-FT-Cohort1/team2_merlion_express/pull/38), head `29d38dbffd10bd72906d6b43f1111011b4118a28`, base `8b44d781aa86d0a36ff756de21bc8f4ddc8f1099`

## Scope

Rechecked the merge resolution, previously reported findings, and new live testing handoff. Request changes before merge.

## Findings

### `backend/api_service/app.py`

- **[P2] Enrich direct order matches (lines 108–119 and 179–196).** Directly resolved orders and clarification replies still omit zone and driver. Use the same verified enrichment for direct matches and candidate selection. [Code](https://github.com/fde-sctp-aieng-FT-Cohort1/team2_merlion_express/blob/29d38dbffd10bd72906d6b43f1111011b4118a28/backend/api_service/app.py#L179-L196)
- **[P2] Publish delivery and driver citations (lines 181–200).** Candidate selection copies zone and driver but does not add the provider's delivery and driver citations to the result. Add and reference the sources from the Order card. [Code](https://github.com/fde-sctp-aieng-FT-Cohort1/team2_merlion_express/blob/29d38dbffd10bd72906d6b43f1111011b4118a28/backend/api_service/app.py#L181-L200)
- **[P2] Bound and handle the enrichment lookup (lines 182–186).** A SQL exception after successful order verification returns HTTP 500 and the call bypasses the API timeout. Use bounded dependency handling and preserve the verified order with a limitation if optional enrichment fails. [Code](https://github.com/fde-sctp-aieng-FT-Cohort1/team2_merlion_express/blob/29d38dbffd10bd72906d6b43f1111011b4118a28/backend/api_service/app.py#L182-L186)

### `database/load_clean_cases.py`

- **[P2] Check opening dates for unique and explicit matches (lines 151–187).** The date check remains limited to duplicate bare-reference matches. The previous replay of the supplied workbook and SQL dump found 19 future-dated unique links. Mark contradictory identities unresolved and reconcile them. [Code](https://github.com/fde-sctp-aieng-FT-Cohort1/team2_merlion_express/blob/29d38dbffd10bd72906d6b43f1111011b4118a28/database/load_clean_cases.py#L151-L187)

### `docs/03-Handoffs/Developer-live-sql-testing.md`

- **[P2] Align the qualified-order expectations with the API (lines 117–151).** D-L01 expects zone, driver and three SQL citations for a direct order, which the current PR does not provide. Complete the integration and execute this test before recording the handoff as verified. [Test case](https://github.com/fde-sctp-aieng-FT-Cohort1/team2_merlion_express/blob/29d38dbffd10bd72906d6b43f1111011b4118a28/docs/03-Handoffs/Developer-live-sql-testing.md#L117-L151)

## Checks

- **Run / result**: 63 API and 37 database unit tests passed. Merge simulation and diff whitespace check passed. The conflict resolution preserves verified customer details along with selected-candidate zone and driver.
- **Not verified**: Live MySQL and browser checks at this revision. The prior focused reproductions apply to unchanged code paths.

## Next Step

| S/N | Name | Task |
| --: | --- | --- |
| 1 | John Phang | Integrate direct and selected-order enrichment, citations and dependency handling. |
| 2 | Jenn Fang | Correct the Case Log date checks and reconcile affected cases. |
| 3 | Jeffrey Kong | Verify the live Order card and Sources after integration. |
