# Review

- **Date-Timestamp**: 2026-11-19 SGT
- **From**: Codex, reviewed for John Phang (C)
- **To**:
    - Jeffrey Kong (D)
- **Topic**: Follow-up fixes for PR #23 workbook-path and embedding-cost findings
- **PR / commit / document name**: [PR #24](https://github.com/fde-sctp-aieng-FT-Cohort1/team2_merlion_express/pull/24), head `ea13f2e47658bb9aa9b97882dee772b792677416`, base `a2b86bd33a2b2117bd3787d91cc61bf3b8df41d4`

## Scope

Both changed documentation lines, checked against package-root selection, guide ingestion and embedding configuration. No application code is changed by this PR.

## Findings

No actionable issues found.

### `frontend/README.md`

The PR #23 P2 finding is resolved: the workbook location and explicit `--data` argument use the same selected package root, with examples for nested and flat layouts.

### `docs/03-Handoffs/Jeffrey_2026-11-19-real-sql-verification.md`

The handoff now uses the same package-root instruction and correctly describes local/free embeddings as the default. Paid API embeddings require an explicit configuration override; the guide evidence card does not require an embedding index.

## Checks

- **Run / result**: Both documentation changes applied cleanly to the PR base in a temporary copy; inspected the resulting wording against the relevant source.
- **Run / result**: Synthetic ingestion with explicit nested and flat package roots found all four synthetic guide chunks in each layout.
- **Run / result**: With no embedding override, `make_embedder()` selected `local-tfidf-chargram-v1` and returned no API embedder; no API calls made.
- **Not verified**: Jeffrey's live SQL/browser setup was not repeated. No full application test suite was rerun for these documentation-only changes.

## Next Step

| S/N | Name | Task |
| --: | --- | --- |
| 1 | John Phang (C) | Accept the two documentation corrections; no further fix requested by this review. |
