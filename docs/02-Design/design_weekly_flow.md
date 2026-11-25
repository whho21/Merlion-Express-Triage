# Weekly insights flow

- **Updated:** 22 Nov 2026 (SGT). Source of truth: the implemented backend (`backend/api_service/weekly.py`, `app.py` routes) and frontend (`frontend/src/pages/WeeklyPage.jsx`).
- **Diagram:** [weekly-insights.drawio.svg](./weekly-insights.drawio.svg) (sequence, participants: offline ingestion → MySQL facts + weekly views → FastAPI `MySqlWeeklySource` → WeeklyPage `#/weekly` → Ops Manager).

The weekly screen reports canonical complaint counts by driver and operations zone from B's reviewed MySQL aggregates — a read-only reporting path that never touches the triage workflow and never re-counts triage emails.

## Sequence Diagram

![weekly-insights.drawio.png](../assets/weekly-insights.drawio.png)


## Flow (matches the numbered diagram)

1. **Offline preparation (1–2).** The loaders create and populate `raw_case_log`, `clean_cases` and `clean_case_members` (505 raw rows → 500 canonical cases under `client-dedup-v1`), enrich zones/drivers, and the migration creates `view_weekly_complaints_by_driver` and `view_weekly_complaints_by_zone` (`database/`).
2. **Open the screen (3–4).** The Ops Manager opens `#/weekly`; the page first calls `GET /api/weekly/weeks` (a failed list retries that whole list → week sequence, never `week_start=null`).
3. **List weeks (5–7).** `MySqlWeeklySource` lists week starts from dated canonical cases (Monday–Sunday SGT by Date Opened, including weeks with only compliments) and returns them with the health feature flag; the launcher only enables the feature after a readiness check.
4. **Pick a week (8–9).** Week picker + zone filter; the Ops Manager selects a week.
5. **Aggregate (10–13).** `GET /api/weekly?week_start=YYYY-MM-DD`; `validate_week_start` enforces a Monday date; one read-only snapshot over the views produces totals, top drivers, zone counts, zone × category heatmap and resolution mix.
6. **Publish `WeeklyResult` (14–15).** The response carries KPI tiles, counting definitions, limitations and sources:
   - **Totals:** `rows_logged` vs `complaints`, `duplicates_merged`, `compliments_excluded`, unknown zone/driver counts, refunds/vouchers (Q14), `approvals_needed`/`approvals_missing` (Q16), `guide_gaps` plus `guide_gaps_to_check` (Q31).
   - **Definitions** are the page's provenance: one complaint per deduplicated group, compliments excluded, zone from the delivery-address town (Q03) or Unknown, Monday–Sun SGT by Date Opened.
   - **Breakdowns:** `by_zone`, `by_driver` (with `main_zone`/`top_category`), `by_category`, `by_resolution`, `zone_category` matrix and the 12-week `trend` limited to published coverage.
   - Unavailable calculations return explicit limitations and nullable metrics — **never invented zeros**.
7. **Unavailable source (16–17).** If the reporting inputs fail readiness, the weeks/week endpoints return `503 DEPENDENCY_UNAVAILABLE` with null metrics, and the UI shows the "Not connected" banner; other features keep working (failure isolation per the demo/live profiles).

## Guarantees carried by the flow

- **Definitions are client-confirmed** (Q03/Q21–Q24/Q26/Q28/Q31) and applied by B's loaders; the API publishes them as text so the UI never recomputes counts, dates, zones or gaps.
- **Unknown attribution stays visible:** unresolved drivers/zones are reported as `Unknown`, never folded into zero.
- **No numbered citations by design:** the definitions list is the page's provenance; the triage flow's per-row citations do not apply here.
- **Verification:** live weekly rendering is covered by the pytest suite (`backend/api_service/tests/test_weekly.py`), the weekly fixture contract (`evals/weekly_fixture.py`) and D's 22 Nov live run ("Weekly: live API").
