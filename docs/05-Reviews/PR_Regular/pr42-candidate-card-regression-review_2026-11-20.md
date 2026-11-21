# Review

- **Date-Timestamp**: 2026-11-20 13:48 SGT
- **From**: Codex (review for John Phang)
- **To**:
  - John Phang (Developer C)
- **Topic**: Candidate card region hints and regression checks
- **PR / commit / document name**: [PR #42](https://github.com/fde-sctp-aieng-FT-Cohort1/team2_merlion_express/pull/42), head `9655a04412c54684c802b264926f98f75ecd08a8`, target `main` at `3e14e540d8102cb8de9a47e84d8aba5fc457f47a`

## Scope

Reviewed the candidate zone and masked postal sector, selected-order behavior, and preservation of PR #41. The PR branch forks from `324bf66` before PR #41. The trial merge preserves Jenn Fang's weekly source, reconciliation checker, tests, API and startup wiring as they are on main. Weekly reporting remains unavailable in the current live startup because the source has yet to be wired in.

## Findings

### `backend/api_service/service.py`

- **[P2] Revalidate candidate location hints before accepting the selection (lines 140–151).** The new zone and postal sector can influence which candidate an agent chooses, but selection checks the saved identity, created date and source version, and the SQL fingerprint excludes address and postal code. A focused API test offered an East candidate with sector `01****`, then accepted it after revalidation returned a West address and sector `65****`, while the saved candidate still showed the old sector. Detect changes to displayed location hints during selection and ask the agent to refresh the candidates before proceeding. [Candidate fields](https://github.com/fde-sctp-aieng-FT-Cohort1/team2_merlion_express/blob/9655a04412c54684c802b264926f98f75ecd08a8/backend/api_service/service.py#L140-L154) · [Selection](https://github.com/fde-sctp-aieng-FT-Cohort1/team2_merlion_express/blob/9655a04412c54684c802b264926f98f75ecd08a8/backend/api_service/app.py#L230-L245) · [Fingerprint](https://github.com/fde-sctp-aieng-FT-Cohort1/team2_merlion_express/blob/9655a04412c54684c802b264926f98f75ecd08a8/backend/api_service/sql_provider.py#L326-L334)

## Checks

- **Run / result**: Trial merge and diff whitespace checks passed. The merged tree passed 70 API, 37 database and 18 launcher tests. Existing and added tests covered selected-order customer fields, candidate masking, source citations and session recovery. A focused TestClient case with simulated source data reproduced stale candidate hints.
- **Not verified**: Live MySQL and browser behavior. The focused regression check used synthetic order data.

## Next Step

| S/N | Name | Task |
| --: | --- | --- |
| 1 | John Phang | Refresh or reject stale location hints during candidate selection before merge. Preserve recovery behavior for sessions created before location hints were published. |
