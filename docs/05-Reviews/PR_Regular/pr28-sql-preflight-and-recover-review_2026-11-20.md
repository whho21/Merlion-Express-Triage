# Review

- **Date-Timestamp**: 2026-11-20 01:03 SGT
- **From**: Codex
- **To**:
  - Ho Wai Hong (Developer E)
- **Topic**: SQL preflight and explicit recover handling in the complaint API evaluation runner
- **PR / commit / document name**: [PR #28](https://github.com/fde-sctp-aieng-FT-Cohort1/team2_merlion_express/pull/28), head `ed8a785789fb8c932f3a4f55f38cb86e0524a973`, merge base `d4f0a15b0fa154a93f472f2f36fad137bdcc102c`

## Scope

Reviewed the SQL gating and recover action in the interim HTTP-01–03 runner. Compared the PR head with its merge base and checked mergeability against main at `b6195a8`. Request changes for the SQL preflight.

## Findings

### `evals/complaint_api_http_runner.py`

- **[P2] Handle an unseeded schema without aborting the entire run (lines 172–179).** The new preflight calls the smoke-check helper before any case runs. When MySQL connects but `orders` is missing or empty, the helper raises `ProgrammingError` or `TypeError` respectively, so `--with-sql` aborts before the non-SQL cases or summary. Handle query errors and empty results in the helper as a failed preflight so SQL cases are skipped and the rest of the suite runs. [Runner](https://github.com/fde-sctp-aieng-FT-Cohort1/team2_merlion_express/blob/ed8a785789fb8c932f3a4f55f38cb86e0524a973/evals/complaint_api_http_runner.py#L168-L185) · [Helper](https://github.com/fde-sctp-aieng-FT-Cohort1/team2_merlion_express/blob/ed8a785789fb8c932f3a4f55f38cb86e0524a973/scripts/check_sql_provider.py#L20-L35)
- **[P2] Require a matching candidate for SQL readiness (line 174).** The runner now trusts the helper's exit code, but the helper returns zero even with `status=not_found` and zero candidates, such as when the sample only exists in V2 and the helper hard-codes V1. Query the sampled row's actual version and require that exact identity in the result before marking SQL ready. [Runner](https://github.com/fde-sctp-aieng-FT-Cohort1/team2_merlion_express/blob/ed8a785789fb8c932f3a4f55f38cb86e0524a973/evals/complaint_api_http_runner.py#L169-L179) · [Helper](https://github.com/fde-sctp-aieng-FT-Cohort1/team2_merlion_express/blob/ed8a785789fb8c932f3a4f55f38cb86e0524a973/scripts/check_sql_provider.py#L21-L41)

## Checks

- **Run / result**: With local evidence available, the PR head and merge base each reported 19 passes and seven skips in the default run. An unsupported action returned an explicit failure. Simulated missing and empty `orders` reproduced both crashes, and a simulated zero-candidate result returned zero. An actual connection failure under the review environment produced 19 passes and seven skips with exit zero. `git diff --check` and the trial merge both passed.
- **Not verified**: Successful live SQL evaluations. MySQL could not connect using the review environment's configuration.

## Next Step

| S/N | Name | Task |
| --: | --- | --- |
| 1 | Ho Wai Hong | Make missing, empty and mismatched order samples fail preflight cleanly. Check that non-SQL cases still run, SQL cases are skipped, and a seeded database enables SQL cases. |
