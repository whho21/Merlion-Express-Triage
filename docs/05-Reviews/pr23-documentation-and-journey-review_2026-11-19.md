# PR #23 documentation and journey review — 19 Nov 2026

Scope: [Jeffrey's PR #23](https://github.com/fde-sctp-aieng-FT-Cohort1/team2_merlion_express/pull/23), head `71baff5aa070de201645dc856b01ad9dd31263fa`, base `faae7ab0805121a452abd6fe9f2ed8746977573c`. Reviewed all five changed files against the source in a temporary copy; no application code is changed by the PR.

## Findings by source filename

### `frontend/README.md`

- **[P2] Put the guide workbook under the selected package root — line 49.** With the documented nested layout, `default_data_dir()` selects `data/team2_merlion_express_package`, so placing the workbook in `data/tabular` and running bare `ingest` produces zero policy chunks and `SOURCE_MISSING`. Document both supported layouts and put the workbook under `<selected-package-root>/tabular`, with `ingest --data <selected-package-root>` where appropriate; the same correction applies to handoff item 5 and D-J02's setup wording.

### `docs/03-Handoffs/Jeffrey_2026-11-19-real-sql-verification.md`

- **[P3] Describe index building as local/free by default — line 47.** The statement that `build_index` uses the team key for paid embeddings conflicts with `make_embedder()`, whose default is `local-tfidf-chargram-v1` with no API embedder. Keep the correct statement that the evidence card does not require this index, but clarify that a key and paid calls are needed only when an API embedding model is explicitly selected through `A_EMBED_MODEL`.

## Journey cases and verification limits

### `evals/developer_d_cases.json`

All three cases parse correctly, use supported action names, provide HTTP expectations, and reference existing C case IDs. D-J03 remains explicitly manual because it requires stopping/restoring MySQL; D-J02's guide-found and four-citation checks remain pending on D's machine according to the handoff, so the file's broad verified status should not be read as an independent pass for those prerequisites.

E should retain the manual UI checks when incorporating the API steps: the current C runner does not execute the `ui` arrays or free-text setup instructions. Its non-200 branch also returns before checking `text_absent`, so the D-J03 API privacy assertions need enforcement in the shared runner before automated pass claims cover them.

### `docs/01-Plans_Status/Developer-D_tasklist.md`

No additional actionable defect established in the changed statuses. Task 4 correctly remains in progress for local policy evidence, a real recommendation, and a real conflict response; weekly remains pending on B/C.

### `docs/03-Handoffs/Jeffrey_2026-11-17-connect-api.md`

No additional actionable defect established in the changed handoff. The new links resolve and distinguish the earlier checks from the follow-up real-SQL verification report.

## Checks performed

- All 122 unstructured-source unit tests passed with the optional FAISS/numpy libraries installed; zero skips on that run.
- JSON structure and all D-to-C case overlap references validated.
- Synthetic nested-package reproduction: workbook only in `data/tabular` yielded zero chunks and `SOURCE_MISSING`; placing it in the selected package's `tabular` yielded four synthetic guide chunks.
- With no API embedding override, `make_embedder()` selected `local-tfidf-chargram-v1` and returned no API embedder.
- Confirmed the reported missing candidate status, launcher availability gate, and unconditional health limitation text against current source. These are pre-existing findings reported by D, not regressions introduced by this PR.
- Jeffrey's real-MySQL/browser journeys, fault recovery and backend restart were not independently repeated. Existing browser-check claims are reported evidence, not tests rerun in this review.

## Suggested next step

Correct the package-root instructions consistently and clarify the embedding cost statement. E can then incorporate the API steps while retaining explicit manual/setup and UI verification status; no application changes are required for the two findings above.
