# Case Log migration and raw loader

This guide creates the case-log tables in the existing `merlion_express`
database, loads the 505 source rows from the workbook into `raw_case_log`, and
rebuilds the cleaned and deduplicated case data.

Complete [Create database and seed local MySQL data](createdb_seed_sql_data.md)
first. The `merlion_express` database must already contain the `orders`,
`deliveries` and `drivers` tables from the supplied SQL dump.

Run all commands from the repository root.

## Prerequisites

Start Docker Desktop, then start MySQL:

```bash
docker compose up -d mysql
docker compose ps mysql
```

Wait until MySQL reports as healthy.

Install the Python packages:

```bash
.venv/bin/python -c "import openpyxl"
.venv/bin/python -c "import mysql.connector"
```

If either package is missing:

```bash
.venv/bin/python -m pip install openpyxl mysql-connector-python
```

## Apply the migration

```bash
docker compose exec -T mysql mysql -uroot -pcapstone merlion_express \
  < database/case_log_migration.sql
```

Verify the tables:

```bash
docker compose exec -T mysql mysql -uroot -pcapstone merlion_express \
  -e "SHOW TABLES;"
```

Expected tables:

```text
clean_case_members
clean_cases
raw_case_log
```

## Load the case-log workbook

```bash
.venv/bin/python database/load_case_log.py \
  --workbook data/tabular/CS_case_log_Oct25-Jun26.xlsx \
  --database merlion_express
```

The loader prints the workbook SHA-256, the number of source rows processed,
and the matching `raw_case_log` count.

For this workbook version, the expected source count is 505.

## Verify the load

```bash
docker compose exec -T mysql mysql -uroot -pcapstone merlion_express -e "
SELECT COUNT(*) AS raw_rows FROM raw_case_log;
SELECT COUNT(*) AS clean_cases FROM clean_cases;
SELECT COUNT(*) AS memberships FROM clean_case_members;
"
```

Expected current result:

```text
raw_rows: 505
clean_cases: 0
memberships: 0
```

Verify source row coverage:

```bash
docker compose exec -T mysql mysql -uroot -pcapstone merlion_express -e "
SELECT MIN(\`row_number\`) AS first_row,
       MAX(\`row_number\`) AS last_row,
       COUNT(DISTINCT \`row_number\`) AS distinct_source_rows
FROM raw_case_log;
"
```

Expected range: Excel rows 2–506, with 505 distinct source rows.

## Verify rerun behavior

Run the loader again:

```bash
.venv/bin/python database/load_case_log.py \
  --workbook data/tabular/CS_case_log_Oct25-Jun26.xlsx \
  --database merlion_express
```

Then verify the count:

```bash
docker compose exec -T mysql mysql -uroot -pcapstone merlion_express \
  -e "SELECT COUNT(*) AS raw_rows FROM raw_case_log;"
```

The count must remain 505. The workbook hash in the unique source key prevents
a second copy of the same workbook/sheet/row.

## Create Weekly view tables

### Local MySQL

**Verify view tables created**

```bash
mysql -u root -p merlion_express -e "SHOW FULL TABLES LIKE 'view_weekly_complaints_by_%'"
```

Expected output

```
+---------------------------------------------------------+------------+
| Tables_in_merlion_express (view_weekly_complaints_by_%) | Table_type |
+---------------------------------------------------------+------------+
| view_weekly_complaints_by_driver                        | VIEW       |
| view_weekly_complaints_by_zone                          | VIEW       |
+---------------------------------------------------------+------------+
```

If the view tables have not been created yet, run the case log migration.sql .

**Create the view tables**

```bash
mysql -h 127.0.0.1 -u root -p merlion_express < database/case_log_migration.sql
```

- Enter the password for mysql
- check the view tables are created using the commands above.

## Run load_clean_cases.py

```bash
read -rs 'merlion_db_password?Local MySQL root password: '
printf '\n'
.venv/bin/python database/load_clean_cases.py \
  --host 127.0.0.1 \
  --port 3306 \
  --user root \
  --database merlion_express \
  --password "$merlion_db_password"
unset merlion_db_password
```

**Expected output:**

```text
Rule version: case-clean-v0.1
raw_case_log: 505
clean_cases: 500
clean_case_members: 505
mapped source rows: 505
```

## Rebuild the clean cases in one step (recommended)

`load_clean_cases.py` resets the cleaned cases on every run (PR26 review P1):
order identity, reporting zones and driver attribution are recomputed from the
raw workbook alone, dropping the address-town zones, the email-backed corporate
accounts and the delivery-backed driver enrichment — and the weekly views then
show `Unknown` for almost every complaint. Three enrichment steps must
therefore always follow the loader, in this order:

1. `load_clean_cases.py` — full rebuild (the loader).
2. `populate_clean_zones.py` — client Q03/Q26: reporting zones from the
   delivery-address town.
3. `populate_clean_corporate.py` — client Q16: corporate accounts from complaint
   emails, linked to clean cases by exact order, email sender/contact, optional
   V1/V2 hint, and same/next-day case opening in Singapore time.
4. `populate_clean_identity.py` — client Q18: driver attribution from the
   latest delivery, not the hand-typed case-log `Driver` column.

`scripts/rebuild_clean_cases.sh` (macOS/Linux/WSL) and
`scripts\rebuild_clean_cases.ps1` (Windows PowerShell) run all four steps
together and finish with the data health check
(`database/check_clean_data.py`). Connection settings are read from
`CAPSTONE_DB_*` in `.env` when no arguments are given; explicit arguments
always win (the same `--host/--port/--user/--password/--database` flags on
both platforms).

```bash
scripts/rebuild_clean_cases.sh
```

Windows PowerShell:

```powershell
.\scripts\rebuild_clean_cases.ps1
```

Or with explicit connection settings (POSIX prompt; the flags are identical
for the PowerShell script):

```bash
read -rs 'merlion_db_password?Local MySQL password: '
printf '\n'
scripts/rebuild_clean_cases.sh \
  --host 127.0.0.1 \
  --port 3306 \
  --user root \
  --database merlion_express \
  --password "$merlion_db_password"
unset merlion_db_password
```

**Expected output (baseline numbers):**

```text
== preflight: corporate email artifact ==
Corporate email links valid: 11
== 1/4 load_clean_cases.py (full rebuild; clears enrichment) ==
Rule version: case-clean-v0.1
raw_case_log: 505
clean_cases: 500
clean_case_members: 505
mapped source rows: 505
== 2/4 populate_clean_zones.py (client Q03/Q26 address-town zones) ==
Address zones populated: 40
Address zones unresolved: 5
== 3/4 populate_clean_corporate.py (client Q16 email-backed accounts) ==
Corporate email links read: 11
Corporate clean-case rows linked: 15
Corporate clean-case conflicts: 0
Corporate emails unresolved: 0
== 4/4 populate_clean_identity.py (client Q18 delivery-backed drivers) ==
Driver rows updated: 405
Resolved clean-case drivers: 462
Unresolved clean-case drivers: 38
== verification (database/check_clean_data.py: counts, enrichment, weekly views) ==
[ok  ] clean_cases: 500 rows (contract 500)
...
Data check passed.
```

`Address zones unresolved: 5` and `Unresolved clean-case drivers: 38` are the
known unknowns from the data quality report — they stay Unknown on purpose
(client Q26/Q30: keep unknowns visible, never invent an attribution). If the
driver unresolved count is far higher, the delivery tables were not loaded
before step 4.

Both scripts exit non-zero when any step fails or the final check fails; the
checker prints `[FAIL]` lines with fix hints (which populate script to run),
so a failed verification names its own remedy.

## Data health check

`database/check_clean_data.py` is a read-only checker that validates the
database connection and the counts that must not be null: the 505/500/505
case-log contract, the source tables, driver attribution (client Q18), order
identity, reporting zones (client Q03/Q26) and the weekly views' Unknown share.
It fails with a fix hint when enrichment is missing — exactly the state a
loader rerun without enrichment leaves behind.

Standalone (settings from `CAPSTONE_DB_*` in `.env`, or pass the usual flags):

```bash
.venv/bin/python database/check_clean_data.py
```

`scripts/start_services.py` — invoked by **both** launchers (`start.sh` and
`start.ps1`) — runs the same check after the database starts: a failure stops
live-mode startup with the hints, demo mode continues with a warning. Use
`--skip-data-check` to bypass it. Exit codes: 0 healthy, 1 a count check
failed, 2 could not connect.

## Verify using SQL

```bash
docker compose exec -T mysql mysql \
  -uroot -pcapstone --table merlion_express <<'SQL'
SELECT 'raw_case_log' AS table_name, COUNT(*) AS row_count FROM raw_case_log
UNION ALL
SELECT 'clean_cases', COUNT(*) FROM clean_cases
UNION ALL
SELECT 'clean_case_members', COUNT(*) FROM clean_case_members;

SELECT dedup_status, COUNT(*) AS row_count
FROM clean_case_members
GROUP BY dedup_status;

SHOW FULL TABLES WHERE Table_type = 'VIEW';
SQL
```

**Expected Output**

```text
+--------------------+-----------+
| table_name         | row_count |
+--------------------+-----------+
| raw_case_log       |       505 |
| clean_cases        |       500 |
| clean_case_members |       505 |
+--------------------+-----------+
+------------------+-----------+
| dedup_status     | row_count |
+------------------+-----------+
| canonical        |       500 |
| merged_duplicate |         5 |
+------------------+-----------+
+----------------------------------+------------+
| Tables_in_merlion_express        | Table_type |
+----------------------------------+------------+
| view_weekly_complaints_by_driver | VIEW       |
| view_weekly_complaints_by_zone   | VIEW       |
+----------------------------------+------------+
```