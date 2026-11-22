# Handoff

- **Date-Timestamp**: 2026-11-22 19:00
- **From**: John Phang (C, Captain)
- **To**:
    - Jenn Fang (B — six allocated golden-set cases)
    - Ho Wai Hong (E — runner consolidation and integration cases)
    - Ralph (A — source facts for B's cases)
    - Jeffrey Kong (D — journey overlap confirmation)
- **Topic**: Evals pending work — closing the golden-set ownership gaps before the 24 Nov rehearsal

> **Status (22 Nov):** golden set is 26/26 PASS with MySQL (19 synthetic + 7 live-SQL, all C-authored), but owner allocation A 5 / **B 6** / C 8 / D 3 / E 4 is unmet: B's cases are missing entirely, there are no HTTP-04/05 weekly cases, and no killed-dependency golden case.

## Scope

Golden set: `evals/complaint_api_http_cases.json` (data only) executed by `evals/complaint_api_http_runner.py` (`python -m evals.complaint_api_http_runner --with-sql`; 19 synthetic always run, 7 SQL-gated skip without MySQL). A's 21 cases (`evals/developer_a_cases.json`) and D's browser journeys (`evals/developer_d_cases.json`) run in their own assets and do not count inside the one-command golden run.

## Remaining

| # | Gap | Why it matters | Evidence today |
|--:|---|---|---|
| 1 | B's six allocated cases (identity, time, rates, postal handling, missing records, weekly definitions) absent from the golden set | Plan §6 allocation unmet; rates/time/postal edges have no black-box coverage | `owner: C` on all 26 cases; B task 8 🚧 |
| 2 | No HTTP-04/05 weekly cases in the golden runner | Weekly is covered only by pytest + fixture, not the one-command run | Runner supports only complaint/message/recover actions |
| 3 | No deliberately killed-dependency / 503 golden case | HARNESS error-handling evidence; journey lives only in manual D-L03 and pytest | `evals/golden_cases.md` groups 1–5 |
| 4 | E's consolidation of ≥20 passing cases with owner cases (E task 6–7 ⏳) | Hard gate for the 24 Nov rehearsal | E tasklist |
| 5 | Doc drift fixed 22 Nov: README said 18 synthetic (now 19); golden_cases.md typos — no further action | — | `evals/README.md`, `evals/golden_cases.md` |

## Next Step

| S/N | Name | Task |
| --: | --- | --- |
| 1 | Dev B/Jenn Fang | Author six cases in the existing `C-HTTP…` step/expect schema (`evals/complaint_api_http_cases.json`): rate boundary (3/10/25 kg), ambiguous slash-date, postal semantics, missing delivery record, duplicate/canonical counting, plus one SQL-gated weekly case; re-run `--with-sql` and fix own failures |
| 2 | Dev E/Wai Hong | Extend the runner with a `weekly` action (HTTP-04/05) and a killed-MySQL 503 case; fold B's cases into the consolidated ≥20-case tally and record the PASS/FAIL/SKIP summary |
| 3 | Dev A/Ralph | Supply B the source facts (rate-card bands, date formats, postal/zone rows) needed for the six cases — no code change |
| 4 | Dev D/Jeffrey | Confirm which D browser journeys overlap the new cases so expectations stay consistent; no runner change |
| 5 | Dev C/John | Review the case schema and merged cases; keep `backend/api_service` changes and `evals/complaint_api_fixture.py` protocol changes in the same PR so the 19 synthetic cases stay green |

Working rule: cases live only in `evals/` (JSON data + E's runner); backend work stays in `backend/api_service/` (+ its pytest). Any PR touching `create_app`, the provider protocol or response schemas must carry a green `--with-sql` run. Deadline: cases merged and consolidated before the 24 Nov, 10:00 rehearsal.
