# Review

- **Date-Timestamp**: 2026-11-20 20:54 SGT
- **From**: John Phang (draft for review)
- **To**:
  - Ralph Koh (Developer A)
- **Topic**: Run-log sanitisation and malformed-input handling
- **PR / commit / document name**: [PR #52](https://github.com/fde-sctp-aieng-FT-Cohort1/team2_merlion_express/pull/52), head `c5ee506`, diff base `743eeaf`, trial merge with `main` at `d190b6b`

## Scope

Reviewed the follow-up to PR #43, including the generated Markdown, sanitisation of fields read from the logs and handling of malformed input. The two original review cases pass. Request changes for the numeric crash before merging.

## Findings

### `backend/unstructured/run_log.py`

- **[P2] A numeric count outside the float range prevents the report from being written.** Python reads a manifest count of `1e309` as infinity, which the new `_int()` converts with `int()` and raises `OverflowError`. I reproduced this through the CLI, and the same manifest generated a page on `main`. Validate range and finiteness before formatting and aggregation, and cover the fallback with a regression test. [Numeric conversion and count formatting](https://github.com/fde-sctp-aieng-FT-Cohort1/team2_merlion_express/blob/c5ee506347a79ea761daf5f13297248032447259/backend/unstructured/run_log.py#L139-L147)
- **[P3] Corrupt telemetry can still abort the CLI.** A JSONL file with a non-UTF-8 line raises `UnicodeDecodeError`, and a parsed timestamp that overflows when converted to SGT raises `OverflowError`. Both also fail on `main`. Skip undecodable JSONL lines and use the missing-time placeholder for out-of-range timestamps, or narrow the README guarantee. [JSONL and timestamp handling](https://github.com/fde-sctp-aieng-FT-Cohort1/team2_merlion_express/blob/c5ee506347a79ea761daf5f13297248032447259/backend/unstructured/run_log.py#L109-L136)

## Checks

- **Run / result**: Trial merge and `git diff --check` passed. The merged tree passed 9 run-log tests and 259 tests in the full pytest run, with 115 subtests passed. The new tests cover redaction of unexpected strings and undated rate cards. Reports generated on `main` and on the trial merge from the same available local logs were byte-for-byte identical. Separate synthetic CLI checks reproduced the crashes above.
- **Not verified**: The full pytest run skipped 30 vector-index tests because the environment lacked the FAISS/NumPy dependencies for those tests.

## Next Step

| S/N | Name | Task |
| --: | --- | --- |
| 1 | Ralph Koh | Guard numeric conversions and add a regression test for the out-of-range count before merging. |
| 2 | Ralph Koh | Handle the existing JSONL and timestamp errors or narrow the README guarantee. |
