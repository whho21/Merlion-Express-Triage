# Handoff

**From**: Jeffrey Kong (Developer D)
**To**: John Phang (C — API contract review); Jenn Fang (B — weekly definitions); Ho Wai Hong (E — journey/smoke checks)
**Date-Timestamp**: 2026-11-17 (SGT)
**Topic**: D tasks 2–3 — React triage journey and weekly insights UI on synthetic mock data
**Branch / PR**: `feature/d-triage-weekly-mock-ui` → `main`, merged as [PR #9](https://github.com/fde-sctp-aieng-FT-Cohort1/team2_merlion_express/pull/9) on 18 Nov

> **Status (22 Nov):** ✅ Implemented — merged as PR #9 on 18 Nov with every Remaining item since resolved (contract confirmed, weekly live via [PR #75](https://github.com/fde-sctp-aieng-FT-Cohort1/team2_merlion_express/pull/75), real-backend checks done 17–19 Nov, client answered the pending questions).

## Scope

- Replaced the Vite starter page in `frontend/` with the CS Triage Assistant UI. **No new npm dependencies**; charts are small SVG/HTML components.
- **Complaint triage** (`#/triage`): email form with validation; loading state; error + Retry; status banner; order card; evidence cards (delivery, POD, GPS distance chart, rate card); side-by-side source conflicts; recommendation card with approval flag; "not on file" and guardrail-refusal states; numbered citations linked to a source list; follow-up questions in the same session; resume last session after restart.
- **Weekly insights** (`#/weekly`): week picker (Mon–Sun SGT), zone filter, unknown-attribution toggle, five KPI tiles, stacked weekly columns by zone, top drivers, complaints by zone, zone × category heatmap, resolution-mix donut, counting definitions, limitations and sources. Every chart has "View as table".
- **How it works** (`#/how-it-works`): client-facing explainer for the pitch (pipeline, guardrails, data limits from client answers Q01–Q08).
- Mock API (`frontend/src/api/mockServer.js`) built only from synthetic fixtures. Seven journeys: late/cited, ambiguous v1/v2 → clarification, COD conflict, approval > $50, not on file, refusal, failure → retry.
- Proposed consumer contract: `docs/02-Design/frontend-ui-contract-draft.md`.
- Draft journey eval cases: `evals/developer_d_cases.json` (3 cases).

## Checks actually run (17 Nov)

| Check | Result |
|---|---|
| Bundle all of `frontend/src` with esbuild (JSX, CSS modules) | Pass, no errors or warnings |
| Headless Chromium walk-through of all 7 triage journeys, follow-up, reload + resume session, weekly week change / zone filter / table view, How-it-works | Pass, 0 console errors; 17 screenshots |
| Unused variables/imports (TypeScript `--noUnusedLocals` over the JS) | 0 findings |
| Categorical chart palette validated for colour-blind separation (5 slots, light mode) | Pass; low-contrast slots mitigated by direct labels + table view |
| `npm run lint` / `npm run build` with the project's own ESLint + Vite | Not run in the authoring environment (npm registry unreachable); run on Jeffrey's laptop before merge (18 Nov): pass |

## Remaining

- Route paths/JSON fields: confirmed by C on 17 Nov (contract §5) and implemented in PR #19.
- Weekly numbers are synthetic; needs B's `weekly_complaints` and agreed definitions (dedup rule, compliments, zone from address, guide-gap checks).
- react-router (Lesson 2.8), Yup (Lesson 2.11) and Vitest tests (Lesson 2.9) not added — would need new dependencies; team decision.
- Real backend error codes and session recovery: checked against C's API on 17–19 Nov (PR #19; [19 Nov handoff](Jeffrey_2026-11-19-real-sql-verification.md)).
- Masking happens server-side; the UI shows what it receives. Free-text names are not masked by rule (see Ralph's handoff).

## Next Step

- **John (C):** done — contract answered 17 Nov (§5); React → API flow verified on real SQL 18 Nov.
- **Jenn (B):** weekly contract and guide-gap scope proposed to Jeffrey/D and John/C.
  Waiting for client confirmation or reviewed team approval for:
  - whether the 3 exact repeated-candidate groups should merge;
  - the canonical complaint count: 505 source rows include 8 rows in 3 groups
    with 5 extra copies, so 500 is only a candidate count;
  - ambiguous `Date Opened` slash-date interpretation;
  - July reporting-period scope;
  - final address-town-to-operations-zone mapping authority.
  No 500 canonical-count assumption or inferred zone/date is to be published.
  *19 Nov (D): the client has since answered these (Q21/Q28 merge the three groups; Q23 day-first; Q24 include July; Q26 log zone as fallback, marked as such). UI impact in contract §6.2.*
- **Wai Hong (E):** use `evals/developer_d_cases.json` (rewritten for real SQL in PR #23) as the D journey cases in the shared runner.
- **Jeffrey (D):** lint/build done (18 Nov); task 4 wired in PR #19; next is the pitch storyline by 23 Nov.
