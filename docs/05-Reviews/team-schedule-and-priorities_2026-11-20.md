# Review

- **Date-Timestamp**: 2026-11-20 00:47 SGT
- **From**: John
- **To**:
    - Ralph (Developer A)
    - Jenn Fang (Developer B)
    - John Phang (Developer C and Captain)
    - Jeffrey Kong (Developer D)
    - Ho Wai Hong (Developer E)
- **Topic**: Readiness for the instructor’s offline review on 20 November and team priorities through demo day
- **PR / commit / document name**: [Instructor main at d4f0a15](https://github.com/fde-sctp-aieng-FT-Cohort1/team2_merlion_express/tree/d4f0a15), [PR #25, evaluation evidence](https://github.com/fde-sctp-aieng-FT-Cohort1/team2_merlion_express/pull/25), [PR #26, cleaned ingestion](https://github.com/fde-sctp-aieng-FT-Cohort1/team2_merlion_express/pull/26), [PR #27, client decisions and UI impact](https://github.com/fde-sctp-aieng-FT-Cohort1/team2_merlion_express/pull/27), [checkpoint schedule](CHECKPOINTS.md)

## Scope

The instructor will review the repository offline **after 17:00 SGT on Friday 20 November**. Today’s deliverable is a self-contained record on instructor main. No presentation is required today. The internal integration run prepares the team for Monday’s checkpoint.

**Current position:** Both PR #26 and PR #27 are merged. The cleaned case tables are populated and reconciled in local MySQL. The most urgent work is to make the six checkpoint items easy to verify on main. The largest implementation gap for weekly reporting is linking cases to deliveries and their drivers.

| Friday checkpoint item | Evidence available on instructor main | Status for offline review |
| --- | --- | --- |
| Data audit and counts | [Data inventory and open checks](https://github.com/fde-sctp-aieng-FT-Cohort1/team2_merlion_express/blob/d4f0a15/docs/05-Reviews/data_audit_2026-11-16.md) and [cleaning results](https://github.com/fde-sctp-aieng-FT-Cohort1/team2_merlion_express/pull/26) | Counts and image coverage evidenced. B/E should close the audit sign-off or state the remaining GPS alignment, postal and identity limitations. |
| Cleaned-schema Mermaid ER | [Database design, cleaned ER](https://github.com/fde-sctp-aieng-FT-Cohort1/team2_merlion_express/blob/d4f0a15/docs/02-Design/database-design_2026-11-16.md#L265) | Present on main. The diagram covers the case and membership tables delivered in PR #26. |
| Evidence-backed trap list | [Trap list](https://github.com/fde-sctp-aieng-FT-Cohort1/team2_merlion_express/blob/d4f0a15/docs/05-Reviews/trap_list_2026-11-16.md) | Present. Cross-reference the newer duplicate and attribution findings for the reviewer. |
| Package omissions and client replies | [Package reconciliation](https://github.com/fde-sctp-aieng-FT-Cohort1/team2_merlion_express/blob/d4f0a15/docs/05-Reviews/package_reconciliation_2026-11-16.md), [Q&A workbook on main](https://github.com/fde-sctp-aieng-FT-Cohort1/team2_merlion_express/blob/d4f0a15/docs/00-Biz_Requirements/client_qa_v02.xlsx) and [19 Nov decisions](https://github.com/fde-sctp-aieng-FT-Cohort1/team2_merlion_express/blob/d4f0a15/docs/02-Design/frontend-ui-contract-draft.md#L150) | Supplied Case Log and Resolution Guide accounted for. The workbook on main contains Q01–Q08. PR #27 records later decisions relevant to the UI. The fuller v03 workbook is on the working branch. |
| Architecture proposal in Mermaid | [Architecture and flow](https://github.com/fde-sctp-aieng-FT-Cohort1/team2_merlion_express/blob/d4f0a15/docs/02-Design/architecture_overall.md#L65) | Present on main. The working branch also carries the v1.0 revision. |
| Five substantive contributors | Merged work by [Ralph](https://github.com/fde-sctp-aieng-FT-Cohort1/team2_merlion_express/pull/13), [Jenn Fang](https://github.com/fde-sctp-aieng-FT-Cohort1/team2_merlion_express/pull/26), [John](https://github.com/fde-sctp-aieng-FT-Cohort1/team2_merlion_express/pull/17), [Jeffrey](https://github.com/fde-sctp-aieng-FT-Cohort1/team2_merlion_express/pull/19) and [Wai Hong](https://github.com/fde-sctp-aieng-FT-Cohort1/team2_merlion_express/pull/25) | All five evidenced. Individual machine setup confirmations are tracked separately. |

## Findings

### `docs/05-Reviews/CHECKPOINTS.md`

- **[P1] Close the offline evidence record (lines 5–14).** The six boxes on instructor main are still open, and the checklist points the reviewer to an obsolete client-log filename. John and Wai Hong should verify the six links against the submission revision, record the checked items and name any remaining limitation before 17:00.

### `database/load_clean_cases.py` and `database/case_log_loader.md`

- **[P1] Record the completed ingestion (loader lines 188–189 and 309–340, guide lines 1–7).** A read-only query returned **505 raw rows, 500 cleaned cases, 505 memberships and zero unmapped raw rows**. The membership split was 500 canonical and five merged duplicates. The guide on main still describes cleaning as future work, so publish the verified result and explain the raw-only and cleaned stages.
- **[P2] Preserve case links when documenting reruns (loader lines 188–189).** A clean-loader rerun deletes and recreates the cleaned rows and memberships, which can invalidate case IDs and remove later enrichment. Document the seed prerequisite for the driver view and use a seeded scratch database for repeat checks after enrichment. Incremental loading is a separate decision before the next workbook. [PR #26 review](pr26-case-log-loader-review_2026-11-19.md)

### `database/case_log_migration.sql`

- **[P2] Verify attribution before connecting live weekly reporting (lines 74–97).** Both weekly views returned 500 in total, but all 500 driver-view entries counted under `Unknown`; zero cleaned cases had a driver ID. Of the 500 cases, 455 had a normalized Case Log zone and 45 had none. B should resolve delivery-record drivers and address-derived zones, identify log fallbacks, and reconcile a sample week including unknowns before C exposes it and D enables the live UI. [Client reporting rules](https://github.com/fde-sctp-aieng-FT-Cohort1/team2_merlion_express/blob/d4f0a15/docs/02-Design/frontend-ui-contract-draft.md#L168)

### `docs/02-Design/frontend-ui-contract-draft.md`

- **[P2] Agree the first real conflict or referral response (lines 150–186).** Jeffrey has verified live SQL and POD citations, clarification and recovery. PR #27 documents the client’s rules and proposed response fields. John should deliver one cited conflict or trace referral through the complaint API so Jeffrey can verify the customer-facing result and Wai Hong can turn it into an acceptance case. [Real-SQL handoff](../03-Handoffs/Jeffrey_2026-11-19-real-sql-verification.md)

### `docs/03-Handoffs/Whho_2026-11-19-eval-cases-1.md` and `docs/04-Testing_Evals/api_spend.md`

- **[P2] Finish the evidence for Monday (handoff lines 29–48 and Summary, spend log entries for 16–17 Nov).** E records five starter cases, 19 synthetic HTTP passes with seven SQL skips, and 26 passes with SQL, although the summary still says runtime results are pending. E/D should record one dated end-to-end run with commit, provider, SQL and image citations, clarification and restart. John should obtain actual cumulative spend and current credit status, alongside Ralph’s US$0.3186 estimate. [Spend log](../04-Testing_Evals/api_spend.md)

## Checks

- **Run / result**: Verified the remote instructor-main revision, merges #26/#27, the six checkpoint sources and the location of the Q&A workbook. Read-only queries against local `merlion_express` verified the three table counts, membership split, zero unmapped rows, four canonical cases opened in July, and both weekly view totals. An independent workbook count produced 505 rows and 500 distinct records after excluding Case No, with three duplicate groups. All 21 raw/clean loader unit tests passed.
- **Not verified**: The aggregate checks establish the state of this local database. Team-wide setup parity, a repeat run on the intended demo laptop, actual provider spend and instructor acceptance still require separate evidence. The browser and HTTP results above come from the D/E handoffs.

## Next Step

| S/N | Name | Task |
| --: | --- | --- |
| 1 | John + Wai Hong, with Jenn Fang and Ralph · **before Fri 17:00** | Put the six direct evidence links, merged revision and cleaned counts on instructor main. B signs off structured coverage or names open limitations, A confirms OCR coverage, E reconciles package/setup evidence, and John selects the reviewed client decision record. Verify the links from main as the instructor will see them. |
| 2 | Wai Hong + Jeffrey + Ralph · **Fri, in parallel** | Prepare Monday’s two-source proof using the existing live triage route. Verify the guide cache, open a SQL and a POD citation, exercise ambiguity and recover the session after an API restart. Record the result once for reuse in Monday’s checkpoint and Tuesday’s rehearsal. |
| 3 | John (C) + Ralph · **Fri onward** | Implement one request-time conflict or referral with the applicable policy, original source citations and an explicit outcome when evidence is missing. Give D a real response and E a checkable case. Confirm actual provider spend and access before Monday. |
| 4 | Jenn Fang → John → Jeffrey, Wai Hong verifying · **23–24 Nov** | B supplies one reconciled week with delivery driver, zone source, unknowns and a denominator where available. C exposes approved counts, rates and guide-gap fields through HTTP-04/05. D verifies the live screens, and E adds the data cases to the shared suite. |
| 5 | John + all owners · **Mon 23 Nov, 09:00 checkpoint, 13:00 consult** | Submit the two-source cited answer, OCR evidence and spend check. Jeffrey prepares the business storyline. A/B validate source claims, and John checks technical claims and the submission revision. |
| 6 | Wai Hong + Jeffrey + all owners · **Tue 24 Nov, 10:00 rehearsal** | Run ≥20 passing cases including ≥2 refusals and five kill-shot phrasings, show three cited answers including a conflict, and rehearse failure/recovery. D times the pitch and demo, E records operator/backup, and C demonstrates the request trace. |
| 7 | All · **Thu 26 Nov final sprint → Fri 27 Nov demo** | B completes the one-page quality report with A’s source limitations. D finalises the deck, E verifies the laptop/runbook, and John confirms submission and leads technical Q&A. |
