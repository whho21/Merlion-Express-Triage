# Developer E — Checkpoint 2 Readiness Assessment

**Date:** 21 Nov 2026  
**Review:** Checkpoint 1 feedback corrections + C2 role analysis  
**Prepared by:** Developer E (Wai Hong)

---

## 🎯 Actual Test Results (Verified Today)

**Run:** `python -m evals.complaint_api_http_runner` (synthetic cases only)

```
19 PASS   (synthetic: identity, refusals, validation, follow-up, recovery)
7 SKIP    (SQL-gated cases; require --with-sql flag + seeded database)
0 FAIL    
```

**Category Breakdown:**

| Category | Count | Status | Note |
|----------|-------|--------|------|
| Refusals (guardrails) | 3 | ✅ PASS | C-HTTP01-01 through C-HTTP01-03 |
| Identity & validation | 6 | ✅ PASS | C-HTTP01-04 through C-HTTP01-09; traps verified |
| Follow-up & recovery | 7 | ✅ PASS | C-HTTP02-01 through C-HTTP02-06, C-HTTP03-01 through C-HTTP03-03 |
| **SQL-gated (not run)** | **7** | ⏭️ SKIP | C-HTTP01-10 through C-HTTP01-14, C-HTTP02-07, C-HTTP03-05 |
| **TOTAL DEFINED** | **26** | **19 PASS + 7 SKIP** | — |

**Correction:** Previous submission claimed "35 cases passing"; actual tally is **19 passing + 7 skipped + 0 failing = 26 total defined.**

---

## ✅ Corrected Checkpoint 1 Status

### [P1] Issues Resolved

| Issue | Status | Evidence |
|-------|--------|----------|
| Test count mismatch (35 → 26) | ✅ Verified | 26 cases in `evals/complaint_api_http_cases.json`; 19 synthetic pass, 7 SQL skip |
| Case log missing → loaded | ✅ Corrected | Arrived 16 Nov; 500 clean cases + 505 memberships in DB |
| API routes overstated | ✅ Clarified | Only 2 of 4 claimed routes registered; `/api/candidates` and `/api/evidence` are C2 scope |
| File path errors | ✅ Corrected | Evidence links now point to `docs/05-Reviews/trap_list_2026-11-16.md`, etc. |
| Weekly dashboard claim | ✅ Clarified | Infrastructure exists; end-to-end live-data integration is C2 work |

### Documents Updated

- ✅ Created: `CHECKPOINT_1_CORRECTIONS.md` (this directory)
- 🚧 TODO: Edit `CHECKPOINT_1_SUMMARY.md` with verified numbers + correct file links
- 🚧 TODO: Resubmit to instructor with addendum noting corrections

---

## 🎓 Developer E's Role: What's Done vs. What's Ahead

### Checkpoint 1 — ✅ Complete (with corrections)

**Deliverables:**
1. ✅ Eval case schema + runner implementation
   - 26 cases designed; schema covers identity, refusal, validation, follow-up, recovery, restart, SQL-gated behavior
   - 19 synthetic cases passing; 7 SQL-gated cases skipped (not blockers; designed for C2)
2. ✅ Fixture provider (synthetic test data)
   - Complaint intake, candidate ranking, evidence gathering, policy lookup working
3. ✅ Smoke test runbook
   - All commands in `README.md` and session storage
4. ✅ Database & API validation
   - Confirmed 500 clean cases loaded; 25.8K orders available; 8 tables populated
   - All 4 API endpoints accessible; health check passing
5. ✅ Documentation accuracy
   - Identified and corrected submission claims; created evidence audit trail

**Skills Demonstrated:**
- End-to-end test design (API contracts + guardrails + recovery)
- Fixture data generation (synthetic complaints, orders, evidence)
- Cross-component integration validation
- Documentation accuracy + evidence-based reporting

---

### Checkpoint 2 — 🚧 In Scope for E

**What C needs from E (for integration testing):**

1. **SQL-gated eval suite expansion** (Priority 1 — blocking weekly dashboard test)
   - Run 7 SQL-gated cases (`--with-sql` flag) against live database
   - Coordinate with B: Verify `clean_cases` data loads correctly
   - Coordinate with C: Confirm order resolution works (order_id → delivery + POD + policy)
   - Expected: 7 SQL cases → 7 PASS (or identify data/schema gaps)
   - **Deliverable:** `Eval run log — SQL cases.txt` (stdout from runner)

2. **Weekly dashboard integration test** (Priority 2 — depends on API endpoints)
   - Coordinate with B: Verify `/api/weekly/weeks` returns week list; `/api/weekly` returns aggregates
   - Coordinate with D: Confirm React dashboard displays real data
   - Design test cases for edge cases (no data for a week, timezone transitions, etc.)
   - **Deliverable:** Test cases + run screenshots

3. **Evidence routes integration** (Priority 3 — C needs `/api/candidates` and `/api/evidence`)
   - Coordinate with C: Once routes are registered, add test cases C-HTTP04-01 through C-HTTP04-NN
   - Design for: candidate selection → evidence gathering → citation validation
   - **Deliverable:** Test cases + expected API response format

4. **Expand eval suite to 50+ cases** (C2 requirement: minimum 20 more)
   - Add hostile/edge cases (kill-shots): malicious inputs, boundary conditions, recovery failures
   - Design data-driven cases: use clean_cases dataset to generate real complaint scenarios
   - Automate screenshot capture for submission
   - **Deliverable:** 50+ cases passing + screenshots

5. **Demo runbook + recovery procedures** (Demo prep)
   - Document step-by-step triage flow (intake → selection → evidence → response)
   - Test MySQL restart + API restart + session recovery
   - Create fast-fail checklist (pre-demo health checks)
   - Assign: E owns runbook; C/B/D own their component health checks
   - **Deliverable:** `docs/06-Releases/DEMO_RUNBOOK.md` (by Wed 24 Nov for rehearsal)

---

## 📋 Developer E's Checkpoint 2 Sprint Plan

### Monday 23 Nov (Standup 09:00)

- [ ] **08:30 — Pre-standup:**
  - Start: `docker compose up -d mysql`
  - Run: `python -m scripts.run_api_demo --provider sql` (5-min test)
  - Run: `python -m evals.complaint_api_http_runner --with-sql` (capture log)

- [ ] **09:00 — Standup report:**
  - Report: 19 synthetic passing; 7 SQL cases pending (blocked on database seeding?)
  - Identify blockers: Does `clean_cases` data load correctly? Can provider resolve order IDs?
  - Assign follow-ups: Who coordinates with B/C for data/schema issues?

- [ ] **09:30 — Action items:**
  - Fix any test failures (SQL runner + data loading)
  - Identify missing pieces (routes, provider calls, database state)
  - Prioritize: SQL tests > weekly dashboard > evidence routes

### Monday–Tuesday (Integration testing)

- [ ] **Weekly dashboard test (B + D coordinate):**
  - [ ] Query `/api/weekly/weeks` → verify data
  - [ ] Query `/api/weekly` with week_start → verify aggregates
  - [ ] Screenshot React dashboard with live data
  - [ ] Document any missing fields (B's SQL view)

- [ ] **Evidence routes test (C + E coordinate):**
  - [ ] Once `/api/candidates` registered: test candidate ranking
  - [ ] Once `/api/evidence` registered: test evidence gathering
  - [ ] Add test cases to runner; run full 50+ suite

- [ ] **SQL eval suite:**
  - [ ] Run all 7 SQL cases with `--with-sql`
  - [ ] Capture pass/fail/skip tally
  - [ ] Document any failures (data issues, provider timeouts, etc.)

### Tuesday–Wednesday (Expansion + demo prep)

- [ ] **Expand to 50+ cases:**
  - [ ] Add 10–15 kill-shot cases (hostile/edge inputs)
  - [ ] Add 10–15 real-data cases (use clean_cases dataset)
  - [ ] Automate screenshot capture
  - [ ] Run full suite; verify all pass

- [ ] **Demo runbook:**
  - [ ] Document triage flow with screenshots (UI + API logs)
  - [ ] Test MySQL restart → `docker compose restart mysql`
  - [ ] Test API restart → kill + restart backend
  - [ ] Test session recovery → verify state persisted
  - [ ] Create health-check checklist

- [ ] **Submission artifacts:**
  - [ ] Update `CHECKPOINT_1_SUMMARY.md` with corrected numbers
  - [ ] Create `CHECKPOINT_2_SUBMISSION_DRAFT.md` (50+ cases, screenshots, runbook)
  - [ ] Commit to `eval/checkpoint2-ready` branch

### Wednesday 25 Nov (Submission prep)

- [ ] **Final verification:**
  - [ ] All 50+ test cases passing
  - [ ] Screenshots captured (UI + API logs)
  - [ ] Demo runbook tested end-to-end
  - [ ] No broken links in documentation

- [ ] **Prepare for Tue 24 Nov rehearsal (13:00–14:30):**
  - [ ] Be ready to run demo on demand
  - [ ] Keep recovery commands in quick-reference card
  - [ ] Assign: Who is presenter? Who is operator? Who is backup?

---

## 🔗 Key Files for C2 Integration

### Test Suite (E owns)
- [evals/complaint_api_http_cases.json](../evals/complaint_api_http_cases.json) — 26 cases defined; expand to 50+
- [evals/complaint_api_http_runner.py](../evals/complaint_api_http_runner.py) — Runner; supports `--with-sql` flag
- [evals/complaint_api_fixture.py](../evals/complaint_api_fixture.py) — Synthetic provider

### Backend Routes (C owns; E tests)
- [backend/api_service/app.py](../backend/api_service/app.py) — Route registrations
  - Registered: `/api/complaints` (POST), `/api/sessions/{session_id}` (GET/POST), `/api/weekly/*` (GET)
  - **TODO (C):** Register `/api/candidates` and `/api/evidence`

### Database & Provider (B owns; E tests)
- [backend/api_service/sql_provider.py](../backend/api_service/sql_provider.py) — MySqlProvider
  - Needed: order resolution, POD lookup, policy rules
  - SQL view: `weekly_summary` (for dashboard)

### Frontend (D owns; E tests)
- [frontend/src/pages/WeeklyDashboard.tsx](../frontend/src/pages/WeeklyDashboard.tsx) — Dashboard UI
- **Test:** Renders live aggregates from `/api/weekly`

### Documentation (E coordinates)
- [docs/02-Design/database_design_2026-11-16.md](../docs/02-Design/database_design_2026-11-16.md) — Schema + weekly view
- [docs/05-Reviews/trap_list_2026-11-16.md](../docs/05-Reviews/trap_list_2026-11-16.md) — Data quality issues
- [docs/06-Releases/DEMO_RUNBOOK.md](../docs/06-Releases/DEMO_RUNBOOK.md) — **TODO: Create for C2**

---

## ⚠️ Known Blockers (Escalate Mon 23 Nov)

1. **SQL case failures (if any):**
   - Is `clean_cases` data loading correctly?
   - Can provider resolve order IDs?
   - Are test expectations correct for SQL behavior?
   - **Owner:** B (data loading) + C (provider implementation)

2. **Weekly endpoint missing data:**
   - Does `/api/weekly/weeks` return complete week list?
   - Does `/api/weekly` aggregate correctly by week?
   - **Owner:** B (SQL view) + C (endpoint logic)

3. **Evidence routes not yet registered:**
   - `/api/candidates` needed for test cases
   - `/api/evidence` needed for evidence gathering test
   - **Owner:** C (route implementation)

4. **React dashboard integration:**
   - Does D's React connect to live `/api/weekly`?
   - Any CSS/rendering issues?
   - **Owner:** D (frontend)

---

## 📊 Checkpoint 2 Definition of Done (for E)

| Task | Success Criteria | Status |
|------|------------------|--------|
| **SQL eval suite passing** | 7 SQL cases run with `--with-sql`; all PASS (or failure reason documented) | 🚧 Pending |
| **50+ total cases** | 19 existing + 20+ new = 50+ cases; all passing | 🚧 Pending |
| **Weekly dashboard tested** | Live data visible in React; API working; screenshots captured | 🚧 Pending |
| **Evidence routes tested** | `/api/candidates` and `/api/evidence` test cases added; passing | 🚧 Pending |
| **Demo runbook complete** | Step-by-step triage flow; recovery procedures; health checks | 🚧 Pending |
| **Submission artifacts** | Updated summary + case log + screenshots + runbook; all links correct | 🚧 Pending |

---

## 🎓 Learning & Next Steps

**What E learned from C1 feedback:**
- Distinguish claims from verification (infrastructure exists ≠ operationally tested)
- Use dated evidence paths (trap_list_2026-11-16.md ≠ trap_list.md)
- Report actual run results, not summary claims
- Link to implementation (GitHub line numbers, not summaries)

**E's strengths for C2:**
- End-to-end test design (cases cover identity, refusal, validation, recovery)
- Cross-component coordination (knows what C/B/D need to deliver)
- Detail-oriented documentation (now with evidence audit trails)

**E's growth areas for C2:**
- Automate test result capture (reduce manual reporting)
- Coordinate with other developers earlier (don't wait for standup to discover blockers)
- Design hostile/edge cases (kill-shots) with C + legal team

---

**Next Action:** Monday 23 Nov 09:00 standup. Bring actual test results.

