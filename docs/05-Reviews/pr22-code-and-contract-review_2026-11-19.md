# PR #22 code and contract review — 19 Nov 2026

Scope: [PR #22](https://github.com/fde-sctp-aieng-FT-Cohort1/team2_merlion_express/pull/22), head `2fc1d02543b90a47a61d2742362585ae543449ec`, base `faae7ab0805121a452abd6fe9f2ed8746977573c`. Reviewed all five changed files in a temporary copy; no application, schema or contract fixes applied.

## Findings by source filename

### `docs/02-Design/frontend-ui-contract-draft.md`

- **[P2] Include the base COD amount in the overcharge calculation — line 133.** The new contract describes collected amount minus handling fee, but the client's Resolution Guide (sheet `Resolution Guide`, row 9) compares collection against `cod_amount + handling fee`. For a S$100 COD order with a verified S$2 handling fee and S$102 collected, the draft calculation produces a S$100 overcharge instead of zero. Specify `collected_amount - (cod_amount + applicable_handling_fee)`, refund only a verified positive difference, and retain `not_checkable` when required inputs are unavailable.

## Resolved findings and code checks

### `database/load_case_log.py`

The two PR #21 loader findings are addressed: malformed headers and incorrect source counts are rejected before opening a database connection, and the matching database count is validated before commit. A simulated database-count mismatch triggered rollback with no commit.

### `database/test_load_case_log.py`

All eight supplied tests passed using `python -m unittest discover -s database -p 'test_load_case_log.py' -v`. Additional temporary integration checks exercised `main()` with real and malformed workbooks against a simulated database connection; those checks also passed.

### `docs/02-Design/database-design_2026-11-16.md`

The revised legend and `case_id FK` edge label resolve the prior P3 finding. The separate membership-history design question remains a follow-up from the combined PR #21/ER review; PR #22 does not claim to implement that history mechanism.

### `docs/03-Handoffs/Jeffrey_2026-11-17-frontend-mock-ui.md`

No new actionable issue found in the changed handoff. The distinction between 505 source rows and an unapproved candidate canonical count is retained, with date/zone/deduplication decisions explicitly pending.

## Verification and limits

- Supplied workbook processed twice: 505 simulated stored rows, with 16 cells retained per row.
- Synthetic 504-row workbook: rejected before database connection or writes.
- Synthetic duplicate-header workbook: rejected before database connection or writes.
- Simulated matching database count of 506: rollback called, zero commits, no simulated rows persisted.
- Read the client workbook's COD policy directly; no customer records are included in this review.
- Native MySQL execution was not repeated independently. These checks do not certify a live migration, weekly aggregates or cleaning implementation.

## Suggested next step

Correct the COD calculation in the provisional contract before downstream implementation; add a zero-overcharge example where collection equals the base COD amount plus the verified handling fee. The loader fixes and ER legend correction can be accepted independently of that documentation correction.
