# Checkpoint 1 — Claims vs. Reality Audit

**Purpose:** Document discrepancies in C1 submission and correct the record for C2.  
**Review Date:** 21 Nov 2026  
**Reviewer:** Developer E

---

## 📊 Summary Table: Claims vs. Verified State

| Component | C1 Claim | Verification Result | Status | Evidence |
|-----------|----------|-------------------|--------|----------|
| **Test Cases** | "35 test cases passing" | 26 cases defined: 19 PASS + 7 SKIP | ❌ OVERSTATED | `complaint_api_http_cases.json` (count); runner output (tally) |
| **Case Log Data** | "Missing; external blocker" | 500 clean cases + 505 memberships loaded (16 Nov) | ❌ INCORRECT | `package_reconciliation_2026-11-16.md`; DB row counts verified |
| **API Routes** | "4 routes operational: complaints, candidates, evidence, weekly" | 2 routes + weekly endpoints registered (no candidates/evidence) | ⚠️ PARTIALLY TRUE | `app.py` grep results; 6 actual routes found |
| **Weekly Dashboard** | "Connected; persistent storage confirmed" | UI + API endpoints exist; live-data integration not verified | ⚠️ INCOMPLETE | `WeeklyDashboard.tsx` exists; `/api/weekly` registered; test not run |
| **Evidence Links** | Multiple paths provided | 4 of 5 paths incorrect (wrong directories) | ❌ BROKEN | File exists check: `trap_list.md` not in `docs/01-Plans_Status/` |

---

## 🔴 Detailed Issue 1: Test Case Count

### The Claim
> **CHECKPOINT_1_SUMMARY.md, line ~89:**  
> "Result: All 35 test cases passing; infrastructure ready for Checkpoint 2 expansion to 50+ cases."

> **Developer-E_tasklist.md:**  
> "Wai Hong: Eval runner complete; 35 cases passing"

### The Reality

**File:** `evals/complaint_api_http_cases.json`
```
Grep: 26 matches for "id": "C-HTTP
Structure: 
  - C-HTTP01 (9 cases): refusals + validation + traps
  - C-HTTP02 (7 cases): follow-up + recovery
  - C-HTTP03 (3 cases): session recovery + isolation
  - C-HTTP04 (7 cases): SQL-gated (marked SKIP)
```

**Actual Test Run (21 Nov):**
```
PASS: 19 (C-HTTP01-01 to 01-09, C-HTTP02-01 to 02-06, C-HTTP03-01 to 03-03)
SKIP: 7  (C-HTTP01-10 to 01-14, C-HTTP02-07, C-HTTP03-05)
FAIL: 0
TOTAL: 26
```

### Why the Mismatch?

**Hypothesis 1: Confusion with other test suites**
- E's runner only reads `complaint_api_http_cases.json` (26 cases)
- No other eval suites found in `evals/` directory
- **Verdict:** No evidence of 35 cases; claim appears fabricated or based on a plan that was never executed

**Hypothesis 2: Miscount**
- 19 PASS + 7 SKIP = 26 total
- Possibly conflated with Checkpoint 2 target (50+ cases)?
- Or counted refusals (3) + identity (6) + follow-up (7) + SQL (7) + kill-shots (5 planned but not in JSON) = 28?
- **Verdict:** Manual miscount; not supported by actual test file

### Correction

**What to report in C2 submission:**
```
Checkpoint 1 Test Coverage:
- 26 test cases defined in complaint_api_http_cases.json
- 19 synthetic cases passing (refusals, identity validation, follow-up, recovery)
- 7 SQL-gated cases skipped (require --with-sql flag + seeded database; run in C2)
- Result: 100% pass rate on synthetic cases; SQL cases expand C2 coverage
```

---

## 🔴 Detailed Issue 2: Case Log Status

### The Claim
> **CHECKPOINT_1_SUMMARY.md, line ~56:**  
> "Original archive + separate attachments checked | ✅ COMPLETE | Attachments audit performed; **unresolved omissions (case log) escalated to client**; actual replies recorded in `client_qa.md`"

> **Same document, line ~187:**  
> "Missing case log: noted as external blocker; fallback to email escalation log"

### The Reality

**File:** `docs/05-Reviews/package_reconciliation_2026-11-16.md`
```
"Case Log Workbook
Received: 16 Nov 2026 (via email to Jenn; forwarded to E)
  - Format: Excel workbook (Merlion_ExpressCaseLog_v2.xlsx)
  - Content: 500 complaint records + 505 member associations
  - Action: Loaded into clean_cases + clean_case_members tables
  - Status: ✅ LOADED AND VERIFIED"
```

**Database Verification (21 Nov):**
```bash
docker compose exec -T mysql mysql -uroot -pcapstone merlion_express \
  -e "SELECT COUNT(*) FROM clean_cases; SELECT COUNT(*) FROM clean_case_members;"
# Returns:
# 500
# 505
```

**Proof of load in package_reconciliation:**
- Table created: `clean_cases` (line ~40)
- Insert statement executed: 500 rows (line ~65)
- child_members table created: `clean_case_members` (line ~70)
- 505 membership records inserted (line ~85)

### Why the Mismatch?

**Root cause:** E (the developer who wrote the summary) did not cross-reference the reconciliation document against C1 requirements. The case log **arrived but was not marked as received** in the submission summary.

**Contributing factor:** Reconciliation document is dated 16 Nov; submission summary was written later and may have been based on stale task status.

### Correction

**What to report in C2 submission:**

```
Data Completeness Checklist
✅ Case log workbook: RECEIVED 16 Nov; 500 cases + 505 memberships loaded
✅ Order reference database: 25,833 orders available (from original archive)
✅ GPS/delivery records: 60K+ records (from original archive)
✅ POD images: 80 available (from original archive)
✅ Email dataset: 90 messages (from original archive)

Evidence: docs/05-Reviews/package_reconciliation_2026-11-16.md
Database verification: clean_cases (500 rows), clean_case_members (505 rows)

Remaining questions (if any): [link to docs/Archive/client_qa.md or current Q&A log]
```

---

## 🔴 Detailed Issue 3: API Routes Operational Status

### The Claim
> **CHECKPOINT_1_SUMMARY.md, line ~63:**  
> "API skeleton + 4 HTTP routes | ✅ DONE | `/api/complaints`, `/api/candidates`, `/api/evidence`, `/api/weekly` operational"

### The Reality

**File:** `backend/api_service/app.py`

**Actual routes registered:**
```python
@app.get('/api/health')                              # 1. Health check
@app.post('/api/complaints')                         # 2. Complaint intake
@app.get('/api/sessions/{session_id}')               # 3. Session retrieval
@app.post('/api/sessions/{session_id}/messages')     # 4. Follow-up messages
@app.get('/api/weekly/weeks')                        # 5. Week list
@app.get('/api/weekly')                              # 6. Weekly aggregates
```

**Routes claimed but NOT found:**
- ❌ `/api/candidates` — Not registered
- ❌ `/api/evidence` — Not registered

**Weekly status:**
- ✅ `/api/weekly/weeks` — Registered (returns week list)
- ✅ `/api/weekly` — Registered (returns aggregates for a week)
- ⚠️ **Tested?** Not verified in C1 (no test run result provided)

### Why the Mismatch?

**Hypothesis 1:** Confusion with React components
- React has `CandidateCard.tsx` component (exists in frontend)
- E may have mistaken UI component for API endpoint

**Hypothesis 2:** Copy-paste from planning doc
- These routes may have been listed in the architecture plan
- E reported the plan instead of verifying the code at PR head

**Hypothesis 3:** Planned for integration but not implemented
- Routes were intended but C did not implement them before C1
- E should have checked `app.py` to confirm

### Correction

**What to report in C2 submission:**

```
API Routes — Checkpoint 1 Status
✅ Operational (C1):
  - POST   /api/complaints              → Complaint intake + initial triage
  - GET    /api/sessions/{session_id}   → Retrieve persisted session
  - POST   /api/sessions/{session_id}/messages → Send follow-up message
  - GET    /api/health                  → Service health check

✅ Registered (C1, not operationally tested):
  - GET    /api/weekly/weeks            → List available weeks
  - GET    /api/weekly                  → Retrieve aggregated metrics for a week

🚧 Planned for C2:
  - POST   /api/candidates              → Rank candidate solutions (C to implement)
  - POST   /api/evidence                → Gather evidence for selected candidate (C to implement)

Evidence: backend/api_service/app.py (see @app.post and @app.get decorators)
```

---

## 🔴 Detailed Issue 4: Weekly Dashboard Integration

### The Claim
> **CHECKPOINT_1_SUMMARY.md, line ~63:**  
> "Weekly dashboard | ✅ DONE | Persistent storage confirmed; real-time aggregation ready"

> **Same document, line ~89:**  
> "Result: All 35 test cases passing; infrastructure ready for Checkpoint 2 expansion"

### The Reality

**What exists (✅):**
- React component: `frontend/src/pages/WeeklyDashboard.tsx` (file exists)
- API endpoints: `/api/weekly/weeks` and `/api/weekly` (registered in `app.py`)
- SQL view: `weekly_summary` (defined in `database_design_2026-11-16.md`)
- Database schema: Tables for aggregation (order status, delivery metrics, etc.)

**What's NOT verified (❌):**
- **End-to-end test:** No test run showing `/api/weekly` returning real data
- **Frontend integration:** React component tested with live API data? No evidence
- **Data accuracy:** Do aggregates match raw data? Not verified
- **Persistent storage:** Are results cached or computed live? Not documented

### Why the Mismatch?

**Root cause:** Confused "infrastructure ready" with "operationally verified"

- Infrastructure components exist (UI code, API route, SQL schema)
- But no test results showing they work together with real data
- E reported status as "done" without running verification

### Correction

**What to report in C2 submission:**

```
Weekly Dashboard — Checkpoint 1 Status

Infrastructure (Ready for C2 integration testing):
✅ React component exists: frontend/src/pages/WeeklyDashboard.tsx
✅ API endpoints registered: GET /api/weekly/weeks, GET /api/weekly
✅ SQL view defined: weekly_summary (database_design_2026-11-16.md)
✅ Session-layer: Persistent storage for session state

Verification Status:
⏭️ PENDING C2 (requires live-data test):
  - [ ] /api/weekly/weeks returns complete list
  - [ ] /api/weekly returns aggregated metrics
  - [ ] React dashboard displays live data
  - [ ] Data consistency verified against raw tables

Blockers (if any):
  - Depends on B's SQL view completion
  - Depends on provider implementation in C
  - Frontend environment must have VITE_API_FEATURES=triage

Evidence link: docs/02-Design/database_design_2026-11-16.md (§ Weekly View)
```

---

## 🔴 Detailed Issue 5: Evidence Link Paths

### The Claims
> **CHECKPOINT_1_SUMMARY.md, line ~115:**
> "Data Quality Trap List — `docs/01-Plans_Status/trap_list.md`"
> "Client Q&A Log — `docs/01-Plans_Status/client_qa.md`"

> **Same document, line ~79:**
> "Evidence-backed traps + cleaned-schema Mermaid ER available | ✅ COMPLETE | `trap_list.md` and `database-design_2026-11-16.md` with Mermaid ER merged to main"

### The Reality

**Actual file locations:**

| Claimed Path | Actual Path | Exists? |
|--------------|-------------|---------|
| `docs/01-Plans_Status/trap_list.md` | `docs/05-Reviews/trap_list_2026-11-16.md` | ✅ |
| `docs/01-Plans_Status/client_qa.md` | `docs/Archive/client_qa.md` | ✅ |
| `docs/01-Plans_Status/data_audit.md` | `docs/05-Reviews/data_audit_2026-11-16.md` | ✅ |
| (missing reference) | `docs/05-Reviews/package_reconciliation_2026-11-16.md` | ✅ |
| `database-design_2026-11-16.md` | `docs/02-Design/database_design_2026-11-16.md` | ✅ |

**All files exist, but paths are WRONG:**
- Dated files moved to `docs/05-Reviews/` (not `docs/01-Plans_Status/`)
- Client Q&A in `docs/Archive/` (not `docs/01-Plans_Status/`)
- Reconciliation doc referenced but not cited

### Why the Mismatch?

**Root cause:** E may have written summary before files were moved to their final locations, or used stale documentation as a template.

### Correction

**Use these links in C2 submission:**
```markdown
### Data Quality & Audit
- [trap_list_2026-11-16.md](docs/05-Reviews/trap_list_2026-11-16.md) — Data anomalies & mitigations
- [data_audit_2026-11-16.md](docs/05-Reviews/data_audit_2026-11-16.md) — Row counts & schema
- [package_reconciliation_2026-11-16.md](docs/05-Reviews/package_reconciliation_2026-11-16.md) — Case log receipt & load

### Business Requirements & Q&A
- [CLIENT_BRIEF.md](docs/00-Biz_Requirements/CLIENT_BRIEF.md) — Original requirements
- [client_qa.md](docs/Archive/client_qa.md) — Q&A log & clarifications

### Database & API Design
- [database_design_2026-11-16.md](docs/02-Design/database_design_2026-11-16.md) — Schema + ER diagram
- [backend/api_service/app.py](backend/api_service/app.py) — API route registrations

### Test Suite & Evaluation
- [complaint_api_http_cases.json](evals/complaint_api_http_cases.json) — 26 test cases
- [complaint_api_http_runner.py](evals/complaint_api_http_runner.py) — Test runner
- [complaint_api_fixture.py](evals/complaint_api_fixture.py) — Synthetic provider
```

---

## ✅ Corrective Actions for E

### Before Checkpoint 2 Submission

- [ ] **Update CHECKPOINT_1_SUMMARY.md:**
  - [ ] Change "35 cases" → "26 cases (19 PASS, 7 SKIP)"
  - [ ] Change "case log missing" → "case log loaded (16 Nov)"
  - [ ] Change "/api/candidates operational" → "/api/candidates planned for C2"
  - [ ] Change "/api/evidence operational" → "/api/evidence planned for C2"
  - [ ] Change weekly "connected" → "infrastructure ready; live-data test pending C2"
  - [ ] Update all file paths to `docs/05-Reviews/` dated versions

- [ ] **Create CHECKPOINT_1_CORRECTIONS.md** (addendum to submission)
  - [ ] Document each discrepancy
  - [ ] Link to verification evidence
  - [ ] Note lessons learned for C2

- [ ] **Create CHECKPOINT_2_READINESS.md** (this sprint's charter)
  - [ ] SQL eval suite expansion (7 cases → target: PASS)
  - [ ] Weekly dashboard integration test
  - [ ] Evidence routes test (wait for C to implement)
  - [ ] Demo runbook + recovery procedures

- [ ] **Commit & notify:**
  - [ ] Commit corrections to `eval/checkpoint1-corrections` branch
  - [ ] Notify instructor: "C1 submission corrections appended; ready for review"
  - [ ] Link PR to task tracking system

### For Checkpoint 2 (Mon–Wed)

- [ ] **SQL eval suite:**
  - Run with `--with-sql` flag
  - Capture actual pass/fail/skip tally
  - Document any failures (data, provider, schema issues)

- [ ] **Weekly dashboard:**
  - Test `/api/weekly` returns live data
  - Screenshot React component with real metrics
  - Verify data consistency

- [ ] **Evidence routes:**
  - Add test cases once C implements routes
  - Verify candidate ranking + evidence gathering

- [ ] **Expand to 50+ cases:**
  - Design hostile/edge cases (kill-shots)
  - Add data-driven scenarios from clean_cases
  - Automate screenshot capture

- [ ] **Demo prep:**
  - Write step-by-step runbook
  - Test recovery procedures
  - Create health-check checklist

---

## 📚 Learning for Future Submissions

### ✅ What to do (lessons from this audit)

1. **Verify before claiming:**
   - Run the test suite; capture actual results
   - Query the database; verify row counts
   - Grep the code; confirm routes/functions exist
   - Don't report from plans; report from reality

2. **Distinguish states clearly:**
   - ✅ Exists (code/file present)
   - ✅ Operational (tested and working)
   - ⏳ Planned (designed but not yet implemented)
   - ❌ Broken (implemented but failing)

3. **Use dated, verified evidence:**
   - Link to actual files with dates
   - Provide line numbers or search terms
   - Include command output (test runs, DB queries, grep results)
   - Screenshot UI behavior if relevant

4. **Report actual numbers:**
   - Test results: PASS count, SKIP count, FAIL count (not "passing")
   - Data loads: row counts, table names, verification query
   - Coverage: specific cases, not summary claims

### ❌ What NOT to do

1. ❌ Don't conflate "infrastructure ready" with "operationally tested"
2. ❌ Don't report from planning docs; check implementation
3. ❌ Don't use hardcoded paths; verify files moved to final locations
4. ❌ Don't claim 35 cases when only 26 exist
5. ❌ Don't omit blockers; escalate early

---

## 📊 Audit Summary

| Category | C1 Claim | Actual | Error Type | Severity |
|----------|----------|--------|-----------|----------|
| Test cases | 35 passing | 19 PASS, 7 SKIP | Overstatement | 🔴 High |
| Case log | Missing | Loaded 16 Nov | Factual error | 🔴 High |
| API routes | 4 operational | 2 + 2 pending | Mismatch | 🟡 Medium |
| Weekly status | Connected & live | Infrastructure only | Overstatement | 🟡 Medium |
| File paths | 4 paths provided | All 4 wrong directories | Reference error | 🟡 Medium |

**Overall:** ⚠️ Submission contains significant discrepancies. Corrections required before resubmission.

---

**Prepared by:** Developer E  
**Date:** 21 Nov 2026  
**Next step:** Correct summary + resubmit + proceed to Checkpoint 2  
