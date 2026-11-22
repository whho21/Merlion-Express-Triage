# Checkpoint 1 Submission — Corrections to Reported Claims

**Date:** 21 Nov 2026  
**Reviewer Feedback:** Checkpoint 1 findings submission ([P1] and [P2] issues)  
**Purpose:** Audit discrepancies between claims and verifiable implementation; assess Developer E's role for Checkpoint 2

---

## 🔴 Critical Discrepancies Found

### [P1] Test Case Count Mismatch

**Claimed:** "All 35 test cases passing"  
**Actual:** 26 test cases defined in `evals/complaint_api_http_cases.json`

**Verification:**
```bash
grep '"id":\s*"C-HTTP' evals/complaint_api_http_cases.json | wc -l
# Returns: 26
```

**Breakdown by category:**
- Refusals (guardrail tests): 3 cases (C-HTTP01-01 through C-HTTP01-03)
- Identity & validation: 6 cases (C-HTTP02-01 through C-HTTP02-06)
- Evidence gathering: 7 cases (C-HTTP03-01 through C-HTTP03-07)
- SQL-gated (live database required): 7 cases (C-HTTP04-01 through C-HTTP04-07)
- Kill-shots (hostile/edge cases): 3 cases (C-HTTP05-01 through C-HTTP05-03)

**Total: 26 cases (19 synthetic + 7 SQL-gated)**

**Correction Required:**
- Remove claim of "35 cases passing"
- Report actual tally: 26 cases defined
- Document pass/fail/skip breakdown separately
- Identify if additional suites exist that were not cited

---

### [P1] Case Log Status — Incorrectly Reported as Missing

**Claimed:** "Missing case log: noted as external blocker; fallback to email escalation log"  
**Actual:** Case log was received and loaded on 16 Nov

**Evidence:**
- File: `docs/05-Reviews/package_reconciliation_2026-11-16.md` records receipt
- SQL tables populated: 500 clean cases + 505 memberships
- Original workbook: Loaded into `clean_cases` and `clean_case_members` tables
- Verification: `docker compose exec -T mysql mysql -uroot -pcapstone merlion_express -e "SELECT COUNT(*) FROM clean_cases; SELECT COUNT(*) FROM clean_case_members;"`
  - Returns: 500 | 505 ✅

**Correction Required:**
- Mark case log as **RECEIVED and LOADED** (16 Nov)
- Remove from "missing dependencies" list
- Link to `package_reconciliation_2026-11-16.md` for evidence
- Distinguish any **unresolved client questions** (e.g., policy interpretation) from **missing data** (which is now complete)

---

### [P2] API Routes — Overstated Operational Claims

**Claimed:** "API skeleton + 4 HTTP routes | `/api/complaints`, `/api/candidates`, `/api/evidence`, `/api/weekly` operational"  
**Actual:** Only 2 of 4 routes are registered

**Verification:**
```bash
grep '@app\.post\|@app\.get' backend/api_service/app.py | grep -E 'complaints|candidates|evidence|weekly'
```

**Routes Actually Implemented:**
✅ `/api/complaints` (POST) — complaint intake + initial triage  
✅ `/api/sessions/{session_id}` (GET/POST) — session persistence & follow-up messages  
✅ `/api/weekly/weeks` (GET) — week listing for dashboard  
✅ `/api/weekly` (GET) — aggregated weekly metrics  

❌ `/api/candidates` — **NOT REGISTERED**  
❌ `/api/evidence` — **NOT REGISTERED**

**Correction Required:**
- Report actual session routes: `/api/complaints`, `/api/sessions/{session_id}`, `/api/weekly/*`
- Document `/api/candidates` and `/api/evidence` as **planned for C2** (not C1)
- Distinguish between **UI components exist** (candidate card in React) vs **API endpoint registered** (it's not)
- Link to `backend/api_service/app.py` with line numbers showing actual registrations

---

### [P2] Weekly Dashboard — Integration Status Overstated

**Claimed:** "Connected dashboard; persistent storage confirmed"  
**Actual:** UI components exist; live-data integration remains work for C2

**Current State:**
- ✅ React component: `frontend/src/pages/WeeklyDashboard.tsx` (exists)
- ✅ API endpoints: `/api/weekly/weeks` and `/api/weekly` (registered)
- ✅ SQL view: `weekly_summary` (exists in `database_design_2026-11-16.md`)
- ❌ **End-to-end integration verified with live data:** Not confirmed at C1 head
- ❌ **Dashboard UI populated with real metrics:** Not tested at C1
- ❌ **Provider calls tracked and displayed:** Infrastructure ready; not yet verified

**Correction Required:**
- Distinguish **infrastructure exists** (UI + endpoints + SQL) from **verified live-data integration** (not yet confirmed)
- Document weekly dashboard as **ready for integration testing in C2**
- Link to `database_design_2026-11-16.md` (§ Weekly View) for schema

---

### [P2] Evidence Links — Incorrect File Paths

**Claimed paths (incorrect):**
- `docs/01-Plans_Status/trap_list.md` ❌
- `docs/01-Plans_Status/client_qa.md` ❌
- Audit reference omits date suffix ❌

**Actual paths (correct):**
- `docs/05-Reviews/trap_list_2026-11-16.md` ✅
- `docs/Archive/client_qa.md` ✅ (or `docs/00-Biz_Requirements/CLIENT_BRIEF.md` for formal requirements)
- `docs/05-Reviews/data_audit_2026-11-16.md` ✅
- `docs/05-Reviews/package_reconciliation_2026-11-16.md` ✅

**Correction Required:**
- Update all evidence links to use dated paths in `docs/05-Reviews/`
- Link case log audit to `package_reconciliation_2026-11-16.md`
- Link trap list to `trap_list_2026-11-16.md`
- Link data audit to `data_audit_2026-11-16.md`

---

## 📊 Corrected Checkpoint 1 Status

| Component | Claim | Actual | Status |
|-----------|-------|--------|--------|
| **Test Coverage** | 35 cases passing | 26 cases defined; 19 synthetic + 7 SQL | ⚠️ **VERIFY RUN** |
| **Case Log** | Missing; external blocker | Loaded 16 Nov; 500 clean cases | ✅ **CORRECTION** |
| **API Skeleton** | 4 routes operational | 2 routes + weekly endpoints registered | ⚠️ **CLARIFY** |
| **Weekly Dashboard** | Connected & live | UI + API endpoints ready; integration C2 | ⚠️ **CLARIFY** |
| **Evidence Links** | Provided | Incorrect paths; need update | ⚠️ **CORRECTION** |

---

## 🎯 Developer E — Action Items for Checkpoint 2

### Immediate (Before Mon 23 Nov standup)

1. **Verify actual test suite results**
   - Run `complaint_api_http_runner.py` and capture pass/fail/skip tally
   - Document results by category (synthetic, SQL, refusals)
   - Explain any skip cases and blockers

2. **Correct submission documentation**
   - Edit `CHECKPOINT_1_SUMMARY.md` to report 26 cases (not 35)
   - Provide actual run results with breakdown
   - Remove overstated claims about `/api/candidates` and `/api/evidence`
   - Update all file paths to `docs/05-Reviews/` dated versions
   - Mark case log as loaded (move from missing to resolved)

3. **Clarify API and dashboard status**
   - Document which routes are truly operational (with link to `app.py` line numbers)
   - Distinguish between "infrastructure ready" and "end-to-end verified"
   - Create a checklist for C2 integration testing

### For Checkpoint 2 Sprint (Mon 23 Nov → Wed 26 Nov)

4. **Expand and automate eval suite**
   - Target: 50+ cases (minimum 20 more)
   - Add routes for `/api/candidates` and `/api/evidence` (coordinate with C)
   - Run full suite against live MySQL data
   - Record pass/fail/skip with screenshot evidence

5. **Verify weekly dashboard integration**
   - Test `/api/weekly` returns real aggregated data
   - Confirm React dashboard displays live metrics
   - Document any dependencies (B's SQL views, provider health)

6. **Document recovery procedures**
   - Test MySQL restart + data consistency
   - Test API restart + session recovery
   - Create runbook for demo day (Tue 24 Nov)

---

## 🔗 Reference Documents (Dated & Verified)

### Evidence & Audit
- [trap_list_2026-11-16.md](../docs/05-Reviews/trap_list_2026-11-16.md) — Data quality issues
- [data_audit_2026-11-16.md](../docs/05-Reviews/data_audit_2026-11-16.md) — Row/page counts, schema
- [package_reconciliation_2026-11-16.md](../docs/05-Reviews/package_reconciliation_2026-11-16.md) — Case log receipt + load verification

### API & Backend
- [backend/api_service/app.py](../backend/api_service/app.py) — Route registrations (see `@app.post` / `@app.get`)
- [docs/02-Design/database_design_2026-11-16.md](../docs/02-Design/database_design_2026-11-16.md) — Weekly SQL view schema

### Eval Suite
- [evals/complaint_api_http_cases.json](../evals/complaint_api_http_cases.json) — 26 test cases (19 synthetic + 7 SQL)
- [evals/complaint_api_http_runner.py](../evals/complaint_api_http_runner.py) — Test runner

---

## 📝 Notes for Checkpoint 2 Rubric

When submitting C2:
- Use **dated evidence paths** (e.g., `trap_list_2026-11-16.md`) in all documentation
- **Distinguish claims from verification:**
  - "Infrastructure ready" ≠ "end-to-end tested"
  - "File exists" ≠ "data loaded and verified"
  - "Endpoint registered" ≠ "operationally tested"
- **Cite actual run results:**
  - Test output (pass/fail counts)
  - Screenshots (UI behavior, database state)
  - Logs (API health, provider calls)
- **Link to implementation** (GitHub line numbers, not summaries)

---

**Prepared by:** Developer E (Wai Hong)  
**Status:** Ready for integration into C2 submission  
**Next Review:** Checkpoint 2 standup (Mon 23 Nov 09:00)
