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
