# Frontend — Merlion Express CS Triage Assistant (Developer D)

React 19 + Vite. Owner: Jeffrey Kong (D). Reviewer for API changes: John (C).

The UI runs today against a **synthetic in-browser mock API**, so the customer journey, weekly view and pitch demo can be built and rehearsed before C's backend is ready. Switching to the real API is a config change (see *Configuration*).

## Run it

```bash
npm --prefix frontend ci            # first time (or npm install)
npm --prefix frontend run dev:demo  # synthetic demo data, no backend needed
npm --prefix frontend run dev:live  # real API for configured features (start C's API first)
npm --prefix frontend run lint
npm --prefix frontend run build:demo
npm --prefix frontend run build:live
```

Plain `npm run dev` / `npm run build` behave like the demo profile (no `.env` file → fixtures).

No new npm dependencies were added. Charts are small SVG/HTML React components in `src/components/charts/`.

### Demo vs live, per feature (C's handoff 17 Nov; API catalog §7)

| Feature endpoint | Demo profile (`VITE_USE_MOCK=true`) | Live profile (`VITE_USE_MOCK=false`) |
|---|---|---|
| Not listed in `VITE_API_FEATURES` | Synthetic fixture, **Demo data** tag | No call, **Not connected** state |
| Listed, API succeeds | Real response, **Live** tag | Real response, **Live** tag |
| Listed, API fails | Error state + Retry when allowed; **no fixture fallback** | Same |
| Listed, no records | **No data found**; no fixture | Same |

Features: `triage` = `POST /api/complaints`, `POST /api/sessions/{id}/messages`, `GET /api/sessions/{id}`; `weekly` = `GET /api/weekly/weeks`, `GET /api/weekly`. As of 17 Nov C has implemented `triage` only, so `.env.live` lists `triage` and the weekly page shows **Not connected** in live builds.

### Live check against C's API (WSL/macOS)

```bash
# once: seed MySQL (database/createdb_seed_sql_data.md) and place A's files (output/README.md)
docker start capstone-mysql                      # if you use the Docker MySQL
python -m scripts.check_sql_provider             # expect status=found
# terminal 1 — C's API with the live SQL provider on http://127.0.0.1:8000
python -m scripts.run_api_demo --provider sql    # first line must say "Live SQL provider"
# terminal 2 — React in live mode; /api is proxied to port 8000 (same-origin, no CORS needed)
npm --prefix frontend run dev:live
```

`GET http://127.0.0.1:8000/api/health` should report `"triage": true`. If the launcher prints "SQL provider unavailable … Falling back", it is serving synthetic data: stop it and fix MySQL first.

Verified 18–19 Nov on real SQL: qualified order → partial with SQL and POD citations; shared order number → ambiguous → choose V2 → "No POD on file for this order in the supplied dataset."; follow-up in the same session; "Resume last session"; MySQL stopped → 503 → Retry. The cases are D-J01–J03 in `evals/developer_d_cases.json`.

`./scripts/start.sh` defaults to the synthetic demo. Use `./scripts/start.sh --frontend-mode live` to start the live API and UI together: triage is enabled when the seeded orders table and sessions are ready, while weekly is enabled independently when its source is ready. Unavailable features show **Not connected**, and startup stops if no flow is ready. Set `CAPSTONE_DB_*` in the launcher environment when needed; see the [setup guide](../backend/api_service/backend_API_setup.md). The Resolution Guide card needs `output/unstructured/policy_chunks.jsonl` from `python -m backend.unstructured.ingest --data <selected-package-root>`, with the client's case-log workbook in `<selected-package-root>/tabular/` (for example `data/team2_merlion_express_package/tabular/` for the nested package, or `data/tabular/` when the package was unzipped straight into `data/`).

## What is in the UI

| Page | URL | Journeys covered |
|---|---|---|
| Complaint triage | `#/triage` | Normal cited answer · ambiguous v1/v2 order → clarification → follow-up · source conflict shown side by side · approval-required recommendation · "not on file" · guardrail refusal · backend error → Retry · resume session after restart |
| Weekly insights | `#/weekly` | Week picker (Mon–Sun SGT) · zone filter · KPI tiles · stacked weekly columns by zone (click to open a week) · top drivers · complaints by zone · zone × category heatmap · resolution mix donut · counting definitions · limitations · sources |
| How it works | `#/how-it-works` | Client-facing explainer for the pitch: 5-step pipeline, guardrails, known data limits from client answers Q01–Q08 |

In mock mode a **Demo scenario** picker on the triage page loads one synthetic email per journey.

## Configuration

| Variable | Default | Meaning |
|---|---|---|
| `VITE_USE_MOCK` | `true` | Profile. Parsed explicitly: only `true`/`false`; anything else warns and uses `true` |
| `VITE_API_FEATURES` | empty | Comma list of features with real endpoints: `triage`, `weekly` |
| `VITE_API_BASE_URL` | empty | Empty = same-origin `/api` (dev server proxies it). Or a full URL, e.g. `http://127.0.0.1:8000` (the launcher leaves this empty and configures the proxy) |
| `VITE_API_PROXY_TARGET` | `http://127.0.0.1:8000` | Where the dev/preview server forwards `/api` (only used when the base URL is empty) |

Profiles live in `frontend/.env.demo` and `frontend/.env.live` (committed; non-secret values only; the root `.gitignore` allows exactly these two). Personal overrides go in `.env.demo.local` / `.env.live.local` (git-ignored). **Restart Vite or rebuild after changing any `VITE_` value.**

**Never put the LLM key in a `VITE_` variable.** Vite copies `VITE_` values into browser JavaScript (Lesson 2.11). The key stays in the backend's `.env`.

## Code map (class patterns reused from Module 2)

```
src/
  api/client.js          single place that calls the backend; checks response.ok, timeout (Lesson 2.5)
  api/mockServer.js      synthetic mock of C's API; sessions kept in sessionStorage for restart demo
  api/errors.js          ApiError {status, code, retryable}
  config.js              import.meta.env + VITE_ prefix (Lesson 2.11)
  contexts/              TriageProvider + useTriage() — Context + useReducer store (Lesson 2.6)
  reducers/              triageReducer: explicit actions for submit / follow-up / retry / recover
  fixtures/              SYNTHETIC complaint + weekly data (no client data)
  components/triage/     form (validation on submit/blur, Lesson 2.11), status, evidence, conflicts, recommendation, citations
  components/charts/     ChartFrame (legend + "View as table"), StackedColumns, BarList, Heatmap, Donut, GpsTimeline, Sparkline
  layouts/AppShell.jsx   sidebar + mock/live badge
  pages/                 TriagePage, WeeklyPage, HowItWorksPage
  App.jsx                hash routing (#/triage, #/weekly); swap for react-router v7 (Lesson 2.8) if the team adds it
```

## Design rules

- **Every fact has a source.** Numbered citation markers link to a source list (table / file / image + locator).
- **Uncertainty is visible.** Ambiguous orders ask; conflicts are shown side by side; missing sources say "not on file"; unknown zone/driver is hatched grey, never dropped.
- **Recommendation-only.** The UI never shows a "Refund" or "Send" button; approval needs are labelled.
- **Status = icon + words**, never colour alone. Chart colours use a colour-blind-validated categorical palette in fixed entity order; each chart has a "View as table" option.
- **PII**: the UI displays only what the API returns; masking is done server-side (B/C). The mock shows masked values.

## Known gaps / next steps

1. Routes and `ComplaintResult` follow API catalog v0.9.1 (C confirmed 17 Nov). Live order lookup works through C's SQL provider; weekly aggregates and the recommendation step (TOOL-12/13) are pending on the backend.
2. Swap hash routing for `react-router` (Lesson 2.8) and plain validation for Yup (Lesson 2.11) if the team agrees to add those dependencies.
3. Add Vitest + React Testing Library checks for the triage reducer and journey states (Lesson 2.9).
4. Add `weekly` to `VITE_API_FEATURES` in `.env.live` when C ships HTTP-04/05 and B's definitions are signed off.
5. Optional: read `GET /api/health` to show per-feature readiness in the sidebar (not wired; readiness is configured per build today).
