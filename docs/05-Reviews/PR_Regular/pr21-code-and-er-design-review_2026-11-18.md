# PR #21 code and ER design review — 18 Nov 2026

Scope: [Jenn-Fang's PR #21](https://github.com/fde-sctp-aieng-FT-Cohort1/team2_merlion_express/pull/21) at `6e5674a`, section 14 of `docs/02-Design/database-design_2026-11-16.md`, its supporting design rules, and the instructor SQL DDL. This covers the current-phase loader and schema, not the fourteen deferred application tables. No code, schema or diagram fixes applied.

## Code review

### `database/load_case_log.py`

- **[P2] Validate before committing — line 115.** A 504-row workbook is committed before the loader reports “Expected 505 source rows,” leaving rejected data stored despite a failed command. Move both count checks before `commit()` and roll back when validation fails.
- **[P2] Prevent duplicate headers from discarding cells — lines 54 and 74–77.** Only the column count is validated, so repeated header text overwrites dictionary entries; a synthetic 16-column workbook loaded successfully with only 15 cells stored per row. Validate nonblank, unique header names before loading, or preserve cells by column position with the original header alongside each value.

## ER design review

### `docs/02-Design/database-design_2026-11-16.md`

#### [P2] Define how revised cleaning preserves prior memberships

Location: lines 284–291; also represented in `database/case_log_migration.sql`, lines 56–65 in PR #21.

`clean_case_members` has `raw_case_id` as its sole primary key. It can preserve only one case assignment, deduplication reason and rule version per source row. If a revised cleaning rule splits a previously merged case, updating that membership overwrites the earlier decision; inserting a second historical membership fails the primary key. A `rule_version` column labels the current decision but does not retain its history.

This conflicts with the same document's requirement to retain canonical membership history (line 244) and explicitly test revised-rule transformations. The design mentions versioned manifests, but does not specify that they archive complete prior memberships and canonical-case values.

**Suggested solution — retain the three-table scope:** archive immutable snapshots of `clean_cases` and `clean_case_members` for each published transformation. Give each snapshot a run ID and a manifest containing source hashes, cleaning/deduplication rule versions, mapping/guide versions, counts and snapshot hashes; preserve the snapshots before replacing the current cleaned data. Validate and replace the current tables in one transaction, record which run is published, and ensure queries read only that published version.

**SQL alternative:** add a transformation-run identifier to versioned case records and memberships, use `(transform_run_id, raw_case_id)` as the membership key, and enforce that each membership references a case from the same run. Weekly views must filter to one published run; adding historical rows without that filter would inflate complaint totals.

Acceptance: transform a synthetic pair of raw rows as one case under rule v1, split them under v2, and verify both decisions remain reconstructable while the active report counts only v2.

#### [P3] Correct the dashed-line legend

Location: line 356 and relationship at line 268.

The legend says dashed lines are logical joins, not declared foreign keys. However, the dashed `clean_cases` to `clean_case_members` relationship uses `case_id`, which is explicitly marked FK and is enforced by `fk_case_members_case` in PR #21. The raw operational relationships are logical joins, but this case-membership relationship is a physical FK.

**Suggested solution:** replace the legend with: “Solid lines denote identifying relationships; dashed lines denote non-identifying relationships. Both `clean_case_members` references are enforced foreign keys. Relationships to the preserved operational tables are logical joins validated in code; order joins use both `system_version` and `order_id`.” Keep the dashed `clean_cases` relationship because `case_id` is not part of the membership table's primary key in the current design, and label its edge `case_id FK` to make enforcement explicit.

## Sound aspects

- Source hash/sheet/row uniqueness separates identical-file replay from business deduplication.
- Multiple raw rows can map to one canonical case without deleting raw evidence.
- A raw row may remain unmapped while rejected or pending; a canonical case should have source membership.
- Order joins use both system version and order ID. Omitting an FK to raw orders is appropriate because that table declares no composite primary/unique key.
- Nullable attribution and status fields preserve uncertainty; DECIMAL amounts keep missing money distinct from zero.
- Order-to-delivery optional one-to-one cardinality describes the supplied latest-attempt export, not a complete attempt history.
- Keeping A's evidence file-backed is consistent with current scope; deferred tables need not be added for this checkpoint.

## Verification and limits

- Read the Mermaid source, supporting requirements, instructor CREATE TABLE statements, and PR #21 DDL/loader.
- The supplied workbook matches SHA-256 `a65f32dcb214aabf25f33b0a2636015527a475a693c0bcb6b7c81305f57fce56`; the loader processed 505 rows with 16 cells each and replayed without extra simulated database rows.
- Reproduced both loader findings using synthetic workbooks and a simulated database connection; these checks do not establish native MySQL behavior.
- No native MySQL migration or rendered diagram validation was performed. Cleaning, deduplication and weekly aggregation implementation remain unverified.

## Handoff

B should move loader validation before commit and add malformed-header coverage. B/C should agree the history/publication mechanism before implementing cleaned-table reprocessing, correct the legend, and add the revised-rule acceptance case. Keep the three-table current-phase scope unless a concrete requirement calls for expansion.
