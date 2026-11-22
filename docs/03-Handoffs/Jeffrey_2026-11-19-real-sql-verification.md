# Handoff

- **Date-Timestamp**: 2026-11-19 (SGT)
- **From**: Jeffrey Kong (D)
- **To**:
    - John Phang (C — API findings, launcher, client questions)
    - Ho Wai Hong (E — journey cases for the shared runner)
    - Jenn Fang (B — weekly, for information)
    - Ralph (A — evidence files, for information)
- **Topic**: React UI verified against C's live SQL provider; D journey cases rewritten; findings for C

> **Status (22 Nov):** ✅ Findings 1–6 are all resolved on live data (launchers fixed in PRs #81/#82, candidate status, health text, live recommendations, guide ingest, weekly live via PR #75); the 23 Nov pitch storyline remains D's open tasklist item.

## Scope

PR [#19](https://github.com/fde-sctp-aieng-FT-Cohort1/team2_merlion_express/pull/19) (merged 18 Nov, commit `41a1ec7`) connected the UI to HTTP-01–03. This handoff records the follow-up check on real data and the documentation updates in this PR. No application code changed.

**Setup used** (WSL, Python 3.14 `.venv`, Node passing the launcher check):

| Item | How | Result |
|---|---|---|
| MySQL | Docker `capstone-mysql` (password `capstone`), seeded from the client package `sql/merlion_ops.sql` | 25,833 orders; `python -m scripts.check_sql_provider` → `status=found`, `source_version=orders-74167e6625448fd3` (same as C's) |
| Package files | Client zip unzipped into `data/` (so `data/images/...` matches A's refs; no symlink) | `git status` clean (ignored) |
| A's result files | `pod_records.jsonl`, `rate_cards.jsonl`, `image_manifest.json` in `output/unstructured/` | POD evidence verified against original images |
| API | `python -m scripts.run_api_demo --provider sql` | First line `[✅] Live SQL provider …`; `/api/health` → `triage: true` |
| UI | `npm --prefix frontend run dev:live` | LIVE tag; sidebar "Triage: live API · Weekly: not connected" |

**Journeys checked in the browser** (now D-J01–J03 in `evals/developer_d_cases.json`, in C's step/expect schema plus `ui` checks):

| Case | Input (synthetic text) | Observed |
|---|---|---|
| D-J02 | "…parcel V1-20095 is very late…" | `partial`; POD delivered 2025-10-02T16:16, driver DRV006; SQL row + 2 POD field citations; follow-up "Was the POD checked?" answered in the same session |
| D-J01 | "…order 20001 is late…" → choose V2 | `ambiguous` (V1 2025-10-01 / V2 2026-02-01) → `partial`, "No POD on file for this order in the supplied dataset." → Resume last session: same result, `GET /api/sessions/{id}` 200 in 2 ms with no tool calls in the API log |
| D-J03 | MySQL stopped, then restarted | 503 with Retry; after restart, Retry shows the V1-20095 result |

The API log showed one `request_id` per call with per-tool status and latency (`structured_lookup`, `pod`, `policy`, `evidence`).

## Remaining

Findings for C (approximate line numbers, `main` at `41a1ec7`):

1. **Launcher.** `./scripts/start.sh` builds the app with the default unavailable provider, so `/api/health` reports `triage: false`. Also, `--frontend-mode live` stops with "Live UI startup blocked" (`scripts/start_services.py` ~line 320) because weekly is not ready, even though the UI now handles per-feature live. Suggest a `--provider sql` option, plus allowing live mode when triage and sessions are ready.
2. **Candidate status dropped.** The provider returns `status` (for example `DELIVERED`), but `backend/api_service/service.py` ~line 132 builds `Candidate(...)` without it, so the UI shows "Not available". Order `zone`/`driver_code`/`promised_date` are `None` by design until TOOL-06.
3. **Health text.** `backend/api_service/app.py` ~line 101 always lists "Structured lookup requires a configured provider.", even when `triage` is `true`.
4. **Recommendation.** The UI shows "No recommendation" until TOOL-12/13 land; the recommendation card and approval flag are ready but not yet verified on a real response. The same applies to a real `conflicts` entry.

Setup gaps on D's side:

5. **Resolution Guide card.** It showed "Failed — cached source could not be verified" because `output/unstructured/policy_chunks.jsonl` was missing. The client's case-log workbook is not in the package zip (`tabular/` is empty). Fix: put the workbook in `<selected-package-root>/tabular/` and run `python -m backend.unstructured.ingest --data <selected-package-root>` (on D's laptop the package is unzipped straight into `data/`, so `data/tabular/` and `--data data`). C's sql cases C-HTTP01-10/12/13 expect `policy: found`. `build_index` is not needed for this card; it defaults to local, free embeddings, and paid API embeddings need an explicit configuration override.
6. **Weekly.** It stays **Not connected** in live builds. Waiting on B's aggregates/definitions (PR #21 review: canonical 505 vs 500 rows pending Q27–Q28) and C's weekly source.

Client questions: the client answered batch 2 (Q09–Q33) on 19 Nov, including D's Q32 (keep the email unstored, which matches the UI) and Q33 (link repeat contacts to the existing case). The UI impact and proposed fields for C/B are in [contract §6](../02-Design/frontend-ui-contract-draft.md); the main gaps are a "Refer to CS" outcome (Q17, Q29) and the weekly rate, guide-gap and zone-provenance fields (Q26, Q30, Q31).

## Next Step
| S/N | Name | Task |
| --: | --- | --- |
| 1 | John Phang (C) | Decide on findings 1–3; confirm whether the UI should read `/api/health` for per-feature readiness; decide the contract §6.3 proposals ("Refer to CS" action, linked case) |
| 2 | John Phang (C) | Share the case-log workbook privately (not Git/Discord) so D and E can run `ingest` |
| 3 | Ho Wai Hong (E) | Fold D-J01/D-J02 API steps into the shared runner (sql-gated); D-J03 needs a fault switch or stays manual |
| 4 | Jenn Fang (B) / John Phang (C) | Tell D when HTTP-04/05 return real or fixture weeks, so `weekly` can be added to `frontend/.env.live` and re-verified; confirm the weekly fields for Q26, Q30 and Q31 (contract §6.3) |
| 5 | Jeffrey Kong (D) | Re-run D-J02 after `ingest` (expect guide `found`, ≥4 citations); change the clarification copy for Q12; build the weekly rate, gap and provenance views once the fields are agreed; draft the pitch storyline by 23 Nov |
