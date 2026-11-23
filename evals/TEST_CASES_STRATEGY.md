# E Test Cases Strategy

**Last Updated:** 2026-11-23 08:44 SGT  
**Owner:** Developer E (Ho Wai Hong)

## Overview

The evaluation framework now supports **modular test case files** to separate:
- **Golden cases** (complaint_api_http_cases.json) - 26 automated + 1 manual
- **Manual cases** (manual_cases.json) - Cases requiring Docker/external setup between steps

---

## Runner Modifications

### File Loading

**Previous:** Hardcoded path
```python
cases = json.loads(Path('evals/complaint_api_http_cases.json').read_text())['cases']
```

**Current:** Parameterized with default
```python
parser.add_argument('--cases', default='evals/complaint_api_http_cases.json',
                    help='Path to test cases JSON file')
cases = json.loads(Path(args.cases).read_text())['cases']
```

### Usage Examples

```powershell
# Default: Run golden cases (all 27 cases, E-HTTP03-06 is SKIP)
python -m evals.complaint_api_http_runner --with-sql

# Explicit default
python -m evals.complaint_api_http_runner --with-sql --cases evals/complaint_api_http_cases.json

# Manual cases only
python -m evals.complaint_api_http_runner --with-sql --cases evals/manual_cases.json

# Custom test file
python -m evals.complaint_api_http_runner --with-sql --cases evals/my_test_cases.json
```

---

## E-HTTP03-06 Extraction

### Why Extract?

**E-HTTP03-06** requires manual Docker manipulation between steps:
1. `docker stop capstone-mysql` → Step 1 (503 response)
2. `docker start capstone-mysql` → Step 2 (200 response)

**Problem:** Automated runner cannot pause for Docker commands  
**Solution:** Mark with `"manual": true` and extract to separate file

### Location

**File:** [evals/manual_cases.json](manual_cases.json)

**Case Definition:**
```json
{
  "id": "E-HTTP03-06",
  "name": "killed-MySQL 503 recovery (matches D-J03)",
  "owner": "E",
  "category": "recovery",
  "requires": "sql",
  "manual": true,
  "steps": [
    {
      "action": "complaint",
      "body": {"email_text": "My parcel V1-20095 is late, please check where it is."},
      "expect": {
        "http": 503,
        "error_code": "DEPENDENCY_UNAVAILABLE",
        "text_absent": ["Traceback", "password", "OPENAI_API_KEY", "mysql.connector"]
      }
    },
    {
      "action": "complaint",
      "body": {"email_text": "My parcel V1-20095 is late, please check where it is."},
      "expect": {"http": 200, "status": "partial"}
    }
  ]
}
```

---

## Manual Test Execution (Mon 23 Nov 09:30-10:00)

### Prerequisites
- MySQL container installed: `docker images | grep mysql`
- Python venv activated: `.venv\Scripts\activate`
- Dependencies installed: `pip install -r requirements.txt`

### Steps

**Run the manual test runner (handles all Docker + test orchestration automatically):**
```powershell
python -m evals.manual_test_runner
```

**Expected Output:**
```
======================================================================
E-HTTP03-06: Killed-MySQL 503 Recovery Test
======================================================================

This test validates graceful degradation when MySQL is unavailable
and successful recovery after restart, with NO credential leakage.

======================================================================
STEP 1: MySQL DOWN -> Expect 503 DEPENDENCY_UNAVAILABLE
======================================================================

-> Stopping MySQL container...
  OK Stopping MySQL container

  HTTP Status: 503

  OK STEP 1 PASSED:
     - HTTP 503 (OK)
     - error_code DEPENDENCY_UNAVAILABLE (OK)
     - No credential leakage (OK)

======================================================================
STEP 2: MySQL RECOVERED -> Expect 200 partial
======================================================================

-> Starting MySQL container...
  OK Starting MySQL container

-> Waiting for MySQL to be healthy...
  OK MySQL healthy (attempt 3/30)

  HTTP Status: 200

  OK STEP 2 PASSED:
     - HTTP 200 (OK)
     - status partial (OK)
     - MySQL recovered and working (OK)

======================================================================
TEST SUMMARY
======================================================================

Step 1 (MySQL down -> 503):       PASS
Step 2 (MySQL recovered -> 200):  PASS

[OK] E-HTTP03-06 PASSED

Results:
  - 503 DEPENDENCY_UNAVAILABLE on MySQL failure (OK)
  - No credential leakage (Traceback, password, API keys, mysql.connector) (OK)
  - 200 partial after MySQL recovery (OK)
```

**What the runner does automatically:**
1. Stops MySQL container (`docker stop capstone-mysql`)
2. Runs complaint API (expects 503 DEPENDENCY_UNAVAILABLE)
3. Verifies no credential leakage (Traceback, password, OPENAI_API_KEY, mysql.connector)
4. Starts MySQL container (`docker start capstone-mysql`)
5. Waits for MySQL to be healthy (up to 30 attempts)
6. Runs complaint API again (expects 200 partial)
7. Reports detailed pass/fail results for each step

**Fixes Applied:**
- Fixed MySQL health check command: Changed from environment variable `$MYSQL_ROOT_PASSWORD` to hardcoded password `capstone`
- Added proper status output without Unicode characters (Windows compatibility)
- Proper wait-for-healthy logic with retry attempts (3/30 on actual run)

---

## Test Case Organization

### complaint_api_http_cases.json (Golden Cases)
- **26 PASS cases** (synthetic + SQL)
- **1 SKIP case** (E-HTTP03-06 manual)
- Usage: Primary test suite, Checkpoint 2 readiness
- Run with: `python -m evals.complaint_api_http_runner --with-sql`

### manual_cases.json (Manual Setup Cases)
- **1 case** (E-HTTP03-06)
- Usage: Reference for expectations; actual execution via manual_test_runner.py
- Note: Cases in this file have `"manual": true` and are SKIP in automated runs
- Actual execution: `python -m evals.manual_test_runner`

### manual_test_runner.py (Manual Test Execution)
- **Purpose:** Execute E-HTTP03-06 with Docker orchestration
- **Responsibilities:**
  - Stop MySQL container
  - Run complaint API (expect 503 DEPENDENCY_UNAVAILABLE)
  - Verify no credential leakage
  - Start MySQL container
  - Wait for MySQL to become healthy
  - Run complaint API again (expect 200 partial)
  - Report results with detailed pass/fail
- **Run with:** `python -m evals.manual_test_runner`

### Future Extensions
- `recovery_cases.json` - Recovery-only test suite
- `hostile_cases.json` - Adversarial input cases (B's work)
- `stress_cases.json` - Load/concurrency tests
- `smoke_cases.json` - Quick validation (5-10 essential cases)

---

## D-J03 Alignment

**Case:** E-HTTP03-06  
**Aligns with:** D-J03 (Jeffrey's browser test case)  
**Expectations matched:**
- ✅ 503 `DEPENDENCY_UNAVAILABLE` on MySQL failure
- ✅ No credential leakage (Traceback, password, API keys, mysql.connector text)
- ✅ Recoverable: 200 `partial` after restart

**Difference:** E-HTTP03-06 uses HTTP API (manual); D-J03 uses browser journey (automated)

---

## Implementation Notes

### Manual Flag Behavior

```python
def run_case(case, with_sql, sql_ready=True):
    if case.get('manual'):
        return 'SKIP', ['manual case — requires Docker or external setup between steps']
    # ... continue with normal execution
```

**Result:** Cases with `"manual": true` are skipped during automated runs  
**Output:** `SKIP E-HTTP03-06 killed-MySQL 503 recovery`

### Test Output Consistency

All test results follow the format:
```
PASS C-HTTP01-01 refusal: guardrail override
FAIL C-HTTP01-02 refusal: NRIC verification request
     - http 200 != 500
     - error_code VALIDATION_ERROR != INTERNAL_ERROR
SKIP E-HTTP03-06 killed-MySQL 503 recovery
     - manual case — requires Docker or external setup between steps

{'PASS': 25, 'FAIL': 1, 'SKIP': 1}
```

---

## Checkpoint 2 Submission

**Status:** ✅ Ready

- [x] 26 existing golden cases all PASS
- [x] E-HTTP03-06 extracted to manual_cases.json
- [x] Runner supports `--cases` parameter
- [x] Manual flag prevents automated execution
- [x] D-J03 alignment complete

**Test run (Mon 23 Nov 08:33):**
```
Default runner: {'PASS': 26, 'SKIP': 1}
(E-HTTP03-06 correctly skipped due to manual flag)
```

**Next:** Manual execution of E-HTTP03-06 Mon 23 Nov 09:30-10:00

---

## Related Files

- [complaint_api_http_runner.py](complaint_api_http_runner.py) - Test runner (modified)
- [complaint_api_http_cases.json](complaint_api_http_cases.json) - Golden cases (unchanged)
- [manual_cases.json](manual_cases.json) - Manual cases (new)
- [complaint_api_fixture.py](complaint_api_fixture.py) - Synthetic provider
- [docs/03-Handoffs/John_2026-11-22-evals-golden-set-gaps.md](../docs/03-Handoffs/John_2026-11-22-evals-golden-set-gaps.md) - Outstanding gaps

---

## Commits

Ready to commit:
```bash
git add evals/complaint_api_http_cases.json \
         evals/manual_cases.json \
         evals/complaint_api_http_runner.py

git commit -m "Parameterize test runner; extract E-HTTP03-06 to manual cases

- Add --cases parameter to runner (default: complaint_api_http_cases.json)
- Extract E-HTTP03-06 to manual_cases.json (requires Docker setup between steps)
- Add 'manual' flag support: cases marked manual are SKIP in automated runs
- Update runner docstring with usage examples
- Align E-HTTP03-06 with D-J03 expectations: 503 on MySQL down, no secrets leaked

Test results: {'PASS': 26, 'SKIP': 1}
E-HTTP03-06 ready for manual execution Mon 23 Nov 09:30-10:00

Co-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>"

git push instructor eval/e-cases-dj03
```
