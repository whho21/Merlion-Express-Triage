# Handoff

**From**: Jeffrey Kong (Developer D)
**To**: John Phang (C — API behaviour review); Ho Wai Hong (E — cases); Jenn Fang (B — weekly, for information)
**Date-Timestamp**: 2026-11-17 (SGT)
**Topic**: D task 4 — connect the React UI to C's complaint/session API; apply `John_2026-11-17-Jeffrey-api-mock-profiles.md`
**Branch**: `feature/d-connect-api`

> **Status (22 Nov):** ✅ Implemented — items 1–8 shipped in [PR #19](https://github.com/fde-sctp-aieng-FT-Cohort1/team2_merlion_express/pull/19) (merged 18 Nov) and verified on live data; weekly went live on 22 Nov, and the still-open follow-ups (health-based readiness, POST deduplication) are tracked in the [API catalog §8](../02-Design/api-catalog_v1.1.md#8-contract-decisions-still-to-confirm).

## Scope

Implements C's handoff items 1–8 and API catalog v0.9.1 §3 and §7 in `frontend/`.

| Handoff item | What changed |
|---|---|
| 1–3 Per-feature source, failure isolation, unconfigured vs empty base | `src/config.js`: `featureSource(feature)` returns `live` / `demo` / `off` from `VITE_API_FEATURES` + `VITE_USE_MOCK`. An empty `VITE_API_BASE_URL` now means same-origin `/api`, not "unconfigured". Each page shows its own **Live / Demo data / Not connected** tag; the sidebar shows the profile plus each feature's source. Real-call failures never fall back to fixtures. |
| 4 npm profiles | `dev:demo`, `dev:live`, `build:demo`, `build:live` (`vite --mode demo|live`). `.env.demo` (`VITE_USE_MOCK=true`, no live features) and `.env.live` (`VITE_USE_MOCK=false`, `VITE_API_FEATURES=triage`). Strings parsed explicitly. Vite dev/preview proxy forwards `/api` to `VITE_API_PROXY_TARGET` (default `http://127.0.0.1:8000`). |
| 5 Body-level failure | HTTP 200 + `status: failed` throws into the error flow; Retry only when `error.retryable` is true. |
| 6 Weekly Retry | A failed weeks list retries the list → latest-week sequence (never `week_start=null`); an empty list shows **No data found**; a failed selected week clears the old numbers and retries that same week. |
| 7 Integration | Candidate selection sends only `{system_version, order_id}` (the API rejects extra fields). C's "no order number" result (`ambiguous`, no candidates) gets a free-text reply box in the same session. Recovery does not refill the form with `[Complaint withheld]` and explains why. Null order fields show "Not available". Citation keys render per source (`V1-97042`, `order no. 55555 (system not confirmed)`, else `key=value`). New friendly messages for 409 `SESSION_CONFLICT` / `SOURCE_CHANGED`, 422, 500, 504. Weekly nullable metrics show "—", never 0; empty lists show "No data found for this view". Remembered session IDs are kept per source, so a demo ID is never sent to the real API. |

**Shared-file change for C to approve:** root `.gitignore` gains `!frontend/.env.demo` and `!frontend/.env.live` (only these two; they hold non-secret `VITE_` values). All other `.env.*` files stay ignored.

C's launcher (`scripts/start_services.py`) is unchanged. Its demo mode sets `VITE_USE_MOCK=true` with no `VITE_API_FEATURES`, which keeps all-fixture behaviour. Its live mode stays blocked until weekly exists; use the two-terminal check below instead.

## Checks actually run (17 Nov)

| Check | Result |
|---|---|
| Bundle demo, live (`triage`) and live (`triage,weekly`) variants with esbuild | Pass, no warnings |
| Headless Chromium, 28 checks; real-API cases use responses copied from `backend/api_service/models.py` / `service.py` shapes | **28/28 pass**, 0 console errors (demo journeys incl. no-order reply and body failure; live refusal, clarification reply, 503 → Retry repeats the same request, identity-only selection body, 200+failed with/without Retry, `email_text`-only submit, recovery, weekly Not connected with no request; weekly list-retry sequence, nulls shown as "—", stale clearing, same-week retry, empty week list) |
| Unused variables/imports (TypeScript `--noUnusedLocals`) | 0 |
| `npm run lint`, `build:demo`, `build:live` with the project's own toolchain | Pass on Jeffrey's laptop (18 Nov, before PR #19) |
| Live check against C's running FastAPI (two terminals) | Pass (17–18 Nov): default provider journeys before PR #19; real-SQL journeys in the [19 Nov handoff](../03-Handoffs/Jeffrey_2026-11-19-real-sql-verification.md) |

## Remaining

- Weekly stays **Not connected** in live builds until C publishes HTTP-04/05 with B's reconciled aggregates; then add `weekly` to `.env.live`. The client's 19 Nov answers add rate, guide-gap and zone-provenance fields (contract §6.2).
- Per-feature readiness is configured per build; reading `GET /api/health` features is a possible follow-up.
- POST de-duplication after a timeout is not implemented on either side; the UI retries only on the user's click.
- E: `evals/developer_d_cases.json` was rewritten with real-SQL inputs and verified in the browser on 18–19 Nov (PR #23); E folds the API steps into the shared runner.

## Next Step

- **John (C):** review API behaviour and the `.gitignore` exception.
- **Wai Hong (E):** the live journeys above can join the shared runner once B's provider returns real candidates.
- **Jeffrey (D):** done — PR #19 merged 18 Nov; follow-up items moved to the [19 Nov handoff](../03-Handoffs/Jeffrey_2026-11-19-real-sql-verification.md).
