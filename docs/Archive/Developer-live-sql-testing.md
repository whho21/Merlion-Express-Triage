# Live SQL and UI testing handoff

> **Status (22 Nov):** ✅ Implemented and executed — the setup, D-L01–D-L06 journeys and the weekly check are all live and were run on real data 21–22 Nov (see `../04-Testing_Evals/D_run_log_2026-11-21.md` and `D_test_record_2026-11-22.md`); future demo checks live in `../06-Releases/demo_checklist.md`.

**Audience:** John/C, Ralph/A, Jeffrey/D, Wai/E
**Status:** Developer B evidence and live candidate/provider implementation
**Database:** `merlion_express`
**Base URL:** `http://127.0.0.1:8000`
**UI URL:** `http://localhost:5173`

## 1. Developer setup

From the repository root:

```bash
git switch main
git pull --ff-only origin main
docker compose up -d mysql
docker compose ps mysql
.venv/bin/python -m pip install -r backend/api_service/requirements.txt
.venv/bin/python -m pip install -r backend/api_service/requirements-dev.txt
npm --prefix frontend ci
```

If `merlion_express` is already seeded and verified, do not reimport
`merlion_ops.sql`.

For a fresh database:

```bash
docker compose exec -T mysql mysql -uroot -pcapstone \
  < data/sql/merlion_ops.sql
docker compose exec -T mysql mysql -uroot -pcapstone merlion_express \
  < database/case_log_migration.sql
.venv/bin/python database/load_case_log.py --database merlion_express
.venv/bin/python database/load_clean_cases.py \
  --database merlion_express \
  --rule-version client-dedup-v1
.venv/bin/python database/check_clean_cases.py \
  --database merlion_express
```

Do not drop `merlion_express` for normal reruns.

## 2. Verify database counts

```bash
docker compose exec -T mysql mysql -uroot -pcapstone merlion_express -e "
SELECT COUNT(*) AS orders FROM orders;
SELECT COUNT(*) AS drivers FROM drivers;
SELECT COUNT(*) AS deliveries FROM deliveries;
SELECT COUNT(*) AS raw_case_log FROM raw_case_log;
SELECT COUNT(*) AS clean_cases FROM clean_cases;
SELECT COUNT(*) AS memberships FROM clean_case_members;
"
```

Expected current values:

| Table | Count |
|---|---:|
| `orders` | 25,833 |
| `drivers` | 40 |
| `deliveries` | 24,802 |
| `raw_case_log` | 505 |
| `clean_cases` | 500 |
| `clean_case_members` | 505 |

The 500 clean cases and 505 memberships preserve 5 merged duplicate copies.

## 3. Start live API and UI

Terminal 1:

```bash
.venv/bin/python -m scripts.run_api_demo --provider sql
```

Confirm the launcher prints:

```text
Live SQL provider
```

Terminal 2:

```bash
npm --prefix frontend run dev:live
```

Open `http://localhost:5173`.

Confirm `.env.live`:

```text
VITE_USE_MOCK=false
VITE_API_FEATURES=triage
VITE_API_BASE_URL=
```

## 4. API preflight

```bash
curl -s http://127.0.0.1:8000/api/health
.venv/bin/python -m scripts.check_sql_provider 20095
.venv/bin/python -m scripts.check_sql_provider 24709
.venv/bin/python -m scripts.check_sql_provider 29816
```

Stop and raise a defect if:

- health does not report triage available;
- an explicit order lookup fails;
- database credentials or source tables are unavailable;
- the SQL provider falls back to synthetic data.

## 5. Live UI and API test cases

### D-L01: Qualified V1-20095

UI input:

```text
Parcel V1-20095 is very late.
```

Expected:

- candidate count 1;
- v1 system;
- order ID 20095;
- `status = DELIVERED`;
- zone `Central`;
- postal code `459216`;
- driver `DRV006`;
- latest delivery timestamp `2025-10-02T16:16:13`;
- SQL citations for orders, deliveries and drivers.

API request:

```bash
curl -s -X POST http://127.0.0.1:8000/api/complaints \
  -H 'Content-Type: application/json' \
  -d '{"email_text":"Parcel V1-20095 is very late."}'
```

Defect if:

- v2 is offered without an explicit v2 hint;
- zone or driver is blank;
- wrong delivery/driver is returned;
- SQL citations are missing;
- a recommendation is made without evidence.

### D-L02: Shared number 24709

UI/API input:

```text
Corporate account MERL-C-0042 says order 24709 is late for the third time this month.
```

Expected:

- v1 candidate
- v2 candidate
- status `ambiguous`
- clarification asks for the relevant candidate
- no automatic corporate escalation
- SQL citations for both candidates
- no delivery/policy/refund conclusion without evidence

Defect if:

- a v1 or v2 candidate is silently selected;
- both systems are not displayed;
- a corporate escalation is inferred without 3/month verified evidence;
- customer personal data is exposed.

### D-L03: Shared number 29816

UI/API input:

```text
COD amount wrong for order 29816.
```

Expected:

- v1 candidate
- v2 candidate
- status `ambiguous`
- no automatic refund
- no COD difference is claimed
- SQL citations for both candidates
- no policy or approval inference

Defect if:

- the customer's claimed $10 is treated as verified;
- v1 or v2 is selected automatically;
- SQL COD/delivery evidence is not explained as missing or conflicting;
- a refund recommendation is displayed.

### D-L04: Missing order reference

UI/API input:

```text
My parcel is late.
```

Expected:

- status `ambiguous`;
- clarification asks for an order number;
- no candidate or recommendation;
- no provider match is fabricated.

### D-L05: Session recovery

Steps:

1. Submit an explicit or ambiguous order.
2. Select a candidate if one is offered.
3. Record the session ID.
4. Stop/restart the API.
5. Recover the saved session through the UI or:

```bash
curl -s http://127.0.0.1:8000/api/sessions/<session_id>
```

Expected:

- same saved result or honest source-change response;
- no duplicate tool calls;
- no stale candidate after source data changes;
- session recovery request returns 200 or a documented source-change error.

### D-L06: Source citations

For every live SQL claim verify:

- `source_id`
- `type = sql`
- `ref`
- `locator`
- `record_key.system_version`
- `record_key.order_id`

Defect if:

- citation is missing;
- locator cannot be verified;
- a candidate and citation record key differ;
- a customer name/phone/address is exposed;
- evidence comes from the wrong system.

## 6. Weekly reporting test

Start the app in live mode. The API enables Weekly Insights when it can read
dated canonical cases and both reporting views. The weekly page uses the live
API when the launcher enables that feature.

Follow the [case-log load and enrichment sequence](../../database/new_data_ingestion.md#6-revised-cs-case-workbook)
before running the reconciliation checks. Verify the populated views:

```bash
docker compose exec -T mysql mysql -uroot -pcapstone merlion_express -e "
SELECT COUNT(*) AS canonical_cases FROM clean_cases;
SELECT * FROM view_weekly_complaints_by_zone LIMIT 20;
SELECT * FROM view_weekly_complaints_by_driver LIMIT 20;
"
```

For the reviewed workbook after zone and driver enrichment, both views total
500 complaints, with 5 unknown zones and 38 unknown drivers. Some known driver
IDs come from the case log when delivery evidence is unavailable. Unreviewed
amounts, approvals and guide gaps remain unpublished.

## 7. Defect report fields

Open one GitHub issue per root cause and include:

- developer/owner
- reproduction steps
- expected result
- actual result
- request text, without customer PII
- session/request ID
- SQL counts
- source/citation values
- screenshot or UI state
- API status/HTTP code
- browser/API logs
- whether synthetic or live SQL was used

Do not paste:

- customer names
- phone numbers
- email addresses
- passwords
- `.env` values
- client source data

## 8. Ownership

| Issue area | Owner |
|---|---|
| SQL order/delivery/driver evidence | Developer B |
| HTTP provider, weekly source, health and source publication | John/C |
| POD, policy and rate evidence | Ralph/A |
| Live UI rendering and session UX | Jeffrey/D |
| Fresh setup, SQL preflight and eval suite | Wai/E |
