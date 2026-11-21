# Case Log migration and raw loader

This guide creates the proposed case-log tables and loads the 505 source rows
from the workbook into `raw_case_log`.

It does not populate `clean_cases` or `clean_case_members`. Those tables are
for the later cleaned and deduplicated implementation.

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

## Create a fresh scratch database

This removes the existing `scratch_merlion` database. Use it only for testing.
Do not use this command for `merlion_express`.

```bash
docker compose exec -T mysql mysql -uroot -pcapstone \
  -e "DROP DATABASE IF EXISTS scratch_merlion; CREATE DATABASE scratch_merlion;"
```

## Apply the migration

```bash
docker compose exec -T mysql mysql -uroot -pcapstone scratch_merlion \
  < database/case_log_migration.sql
```

Verify the tables:

```bash
docker compose exec -T mysql mysql -uroot -pcapstone scratch_merlion \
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
  --database scratch_merlion
```

The loader prints the workbook SHA-256, the number of source rows processed,
and the matching `raw_case_log` count.

For this workbook version, the expected source count is 505.

## Verify the load

```bash
docker compose exec -T mysql mysql -uroot -pcapstone scratch_merlion -e "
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
docker compose exec -T mysql mysql -uroot -pcapstone scratch_merlion -e "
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
  --database scratch_merlion
```

Then verify the count:

```bash
docker compose exec -T mysql mysql -uroot -pcapstone scratch_merlion \
  -e "SELECT COUNT(*) AS raw_rows FROM raw_case_log;"
```

The count must remain 505. The workbook hash in the unique source key prevents
a second copy of the same workbook/sheet/row.

## Merge target

After the PR is reviewed, the migration can be applied additively to
`merlion_express`:

```bash
docker compose exec -T mysql mysql -uroot -pcapstone merlion_express \
  < database/case_log_migration.sql
```

Only do this after John approves the migration and cleaning stage remains
explicitly tracked as pending.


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

`load_clean_cases.py` **clears all enrichment on every run** (PR26 review P1):
order identity, reporting zones and driver attribution are lost, and the weekly
views then show `Unknown` for almost every complaint. Two enrichment steps must
always follow it, in this order:

1. `load_clean_cases.py` — full rebuild (the loader).
2. `populate_clean_zones.py` — client Q03/Q26: reporting zones from the
   delivery-address town.
3. `populate_clean_identity.py` — client Q18: driver attribution from the
   latest delivery, not the hand-typed case-log `Driver` column.

`database/rebuild_clean_cases.sh` runs the three steps together and prints the
verification counts. Connection settings are read from `CAPSTONE_DB_*` in
`.env` when no arguments are given; explicit arguments always win.

```bash
database/rebuild_clean_cases.sh
```

Or with explicit connection settings:

```bash
read -rs 'merlion_db_password?Local MySQL password: '
printf '\n'
database/rebuild_clean_cases.sh \
  --host 127.0.0.1 \
  --port 3306 \
  --user root \
  --database merlion_express \
  --password "$merlion_db_password"
unset merlion_db_password
```

**Expected output (baseline numbers):**

```text
== 1/3 load_clean_cases.py (full rebuild; clears enrichment) ==
Rule version: case-clean-v0.1
raw_case_log: 505
clean_cases: 500
clean_case_members: 505
mapped source rows: 505
== 2/3 populate_clean_zones.py (client Q03/Q26 address-town zones) ==
Address zones populated: 40
Address zones unresolved: 5
== 3/3 populate_clean_identity.py (client Q18 delivery-backed drivers) ==
Driver rows updated: 405
Resolved clean-case drivers: 462
Unresolved clean-case drivers: 38
```

`Address zones unresolved: 5` and `Unresolved clean-case drivers: 38` are the
known unknowns from the data quality report — they stay Unknown on purpose
(client Q26/Q30: keep unknowns visible, never invent an attribution). If the
driver unresolved count is far higher, the delivery tables were not loaded
before step 3.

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

`scripts/start.sh` runs the same check after the database starts
(`scripts/start_services.py`): a failure stops live-mode startup with the
hints, demo mode continues with a warning. Use `--skip-data-check` to bypass
it. Exit codes: 0 healthy, 1 a count check failed, 2 could not connect.

## Verify using SQL

```bash
mysql -h 127.0.0.1 -u root -p --table merlion_express <<'SQL'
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