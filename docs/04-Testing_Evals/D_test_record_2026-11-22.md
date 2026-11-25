# Developer D — test record: candidate journey and citations on live data

*Run 2026-11-22, 12:00–12:45 SGT, by Jeffrey Kong (Developer D), on `main` at merge of PR #79 (`34a5f92`), which includes PRs #64, #65 and #66.*

**No customer data on this page.** It shows only order numbers from the seeded instructor dump, statuses and source types. Screenshots stay on the tester's laptop because the live screen shows customer names, postal codes and delivery photos.

## 1. Setup

| Item | Value |
|---|---|
| Machine | Jeffrey's laptop, WSL Ubuntu, Docker MySQL `capstone-mysql` |
| Start command | `./scripts/start.sh --frontend-mode live` |
| Database | Case-log tables loaded per `database/case_log_loader.md`: `check_clean_data.py` passed (505 raw rows, 500 clean cases, 38 unresolved drivers, 5 unresolved zones) |
| Sidebar | Triage: live API · Weekly: live API |

Setup note: `database/load_case_log.py` needs `openpyxl`, which is not in `backend/api_service/requirements.txt`; installed into `.venv` before loading.

## 2. Results

| Test | What it checks | Result |
|---|---|---|
| **A** | Candidate journey (PRs #64, #65) | ✅ **PASS** |
| **B** | Citation markers and photo links (PRs #64, #66) | ✅ **PASS** |

### Test A — order 30561, email date 30/06/2026

| Step | Expected | Seen |
|---|---|---|
| A1 | Chosen date shown in words | "Selected: Tue, 30 June 2026" |
| A2 | Days hint on each candidate; nearest marked; no customer names (client Q40b) | V1 "Created 159 days before the email"; V2 "Created 36 days before the email · closest to the email date"; cards show order, status, zone and masked postal code only |
| A3 | After choosing V1, a way to change the order | "Picked the wrong order? Choose a different order" |
| A4 | Clicking it brings the candidates back | Candidate cards return (new session) |
| A5 | Choosing V2 shows the V2 order | Order card V2-30561 |

Also seen: the referral card now states its reason ("Why: Client rule Q29 …"), and the V2 result cites only V2-30561 rows (issue #61 items 4 and 8).

### Test B — V1-20095, email date 10/10/2025

| Step | Expected | Seen |
|---|---|---|
| B1 | Cited result | Partly answered; POD Partial; Resolution Guide Found; 11 sources |
| B2 | Left-click marker 6 scrolls to its source | Source 6 highlighted; route stays `#/triage` |
| B3 | Right-click marker 6 offers no "Open link in new tab" | Browser shows the page menu only (marker is a button) |
| B4 | "View photo ↗" on image sources only | Shown on sources 4, 5 (POD) and 9 (rate card); absent on tables, GPS log and documents |
| B5 | Photo opens in a new tab | POD slip for V1-20095 opens in a new tab via `/api/images/…?session_id=…`; slip fields match the cited values (date/time, driver) |

## 3. Notes for owners

| # | Note | Owner |
|---|---|---|
| 1 | `openpyxl` missing from requirements; a fresh `.venv` cannot run the case-log loader | B |
| 2 | Issue #60: candidate names closed by client decision Q40b; remaining row is "Not available" vs "Unknown" wording | D / C |
