# New source ingestion guide

Run commands from the repository root. The `merlion_express` database is
additive; do not drop or recreate it for a normal source update.

Never commit:

- files under `data/`
- files under `output/unstructured/`
- customer names, email addresses, phone numbers or source credentials
- `.env` files or API keys

## 1. Revised instructor SQL dump

Use this process for new or revised `orders`, `drivers`, or `deliveries`
data. Do not edit or overwrite [merlion_ops.sql](../data/sql/merlion_ops.sql).
Preserve the original dump and record the new dump filename and SHA-256.

Record the file hash before import:

```bash
sha256sum path/to/new_merlion_ops.sql
```

Record the filename, SHA-256, received date, source/version label, file size
and whether the SQL file is identified as a full snapshot or incremental update.

For a full snapshot, first create an isolated staging database:

```bash
docker compose exec -T mysql mysql -uroot -pcapstone \
  -e "CREATE DATABASE IF NOT EXISTS merlion_ops_staging;"
```

If `merlion_ops_staging` already exists, inspect it first. Do not assume an
old staging database is empty or represents the current snapshot:

```bash
docker compose exec -T mysql mysql -uroot -pcapstone merlion_ops_staging -e "
SHOW TABLES;
"
```

For a repeatable full-snapshot test, recreate only the staging database:

```bash
docker compose exec -T mysql mysql -uroot -pcapstone \
  -e "DROP DATABASE IF EXISTS merlion_ops_staging;
      CREATE DATABASE merlion_ops_staging;"
```

Only use the staging reset after confirming that staging contains no required
live application data.

Import the full snapshot into staging:

```bash
docker compose exec -T mysql mysql -uroot -pcapstone merlion_ops_staging \
  < path/to/new_merlion_ops.sql
```

Verify the snapshot created the expected tables:

```bash
docker compose exec -T mysql mysql -uroot -pcapstone merlion_ops_staging -e "
SHOW TABLES;
"
```

Verify table counts and duplicate composite identities:

```bash
docker compose exec -T mysql mysql -uroot -pcapstone merlion_ops_staging -e "
SELECT COUNT(*) AS drivers FROM drivers;
SELECT COUNT(*) AS orders FROM orders;
SELECT COUNT(*) AS deliveries FROM deliveries;

SELECT COUNT(*) AS duplicate_composite_orders
FROM (
    SELECT system_version, order_id
    FROM orders
    GROUP BY system_version, order_id
    HAVING COUNT(*) > 1
) duplicate_orders;
"
```

Verify join coverage:

```bash
docker compose exec -T mysql mysql -uroot -pcapstone merlion_ops_staging -e "
SELECT COUNT(*) AS orphan_deliveries
FROM deliveries d
LEFT JOIN orders o
  ON o.system_version=d.system_version AND o.order_id=d.order_id
WHERE o.order_id IS NULL;

SELECT COUNT(*) AS orphan_drivers
FROM deliveries d
LEFT JOIN drivers r ON r.driver_id=d.driver_id
WHERE r.driver_id IS NULL;
"
```

Compare staging counts with live `merlion_express`:

```bash
docker compose exec -T mysql mysql -uroot -pcapstone merlion_ops_staging -e "
SELECT 'drivers' AS table_name, COUNT(*) AS count FROM drivers
UNION ALL
SELECT 'orders', COUNT(*) FROM orders
UNION ALL
SELECT 'deliveries', COUNT(*) FROM deliveries;
"

docker compose exec -T mysql mysql -uroot -pcapstone merlion_express -e "
SELECT 'drivers' AS table_name, COUNT(*) AS count FROM drivers
UNION ALL
SELECT 'orders', COUNT(*) FROM orders
UNION ALL
SELECT 'deliveries', COUNT(*) FROM deliveries;
"
```

Inspect changed identities rather than only totals:

```text
new order keys: present in staging, absent from live;
removed order keys: present in live, absent from staging;
changed order fields: order_date, promised_date, status or address;
new/removed/changed deliveries;
new/removed/changed drivers.
```

Before promotion, decide:

- Is the SQL file a full snapshot or incremental update?
- Does an absent staging row mean deletion or source omission?
- Does a new dump preserve v1/v2 identities?
- Are every delivery and driver join valid?
- Are changed fields expected or conflicting?
- Has a John/C reviewer approved promotion?

A full snapshot should not be promoted by running a blind dump against
`merlion_express`. It may contain destructive `DROP TABLE`, `CREATE TABLE`,
or full-snapshot `INSERT` statements.

Before promotion, reconcile:

- staging vs live row counts;
- v1/v2 order identities;
- delivery-to-order and delivery-to-driver joins;
- source hash and dump version;
- new, removed and changed records;
- whether absence is a snapshot deletion or a source omission.

### Incremental update method

Use staging for incremental updates only after confirming that the SQL file
does not recreate or replace the schema.

An incremental file should contain only intended `INSERT`, `UPDATE`, or
`DELETE` statements for `orders`, `drivers`, or `deliveries`. It does not
require a new staging database by itself, but staging is still recommended
for a first verification.

First ensure the staging schema exists:

```bash
docker compose exec -T mysql mysql -uroot -pcapstone merlion_ops_staging \
  -e "SHOW TABLES;"
```

If staging does not contain the three tables, seed its schema from the
current approved snapshot first:

```bash
docker compose exec -T mysql mysql -uroot -pcapstone merlion_ops_staging \
  < data/sql/merlion_ops.sql
```

Then apply the incremental update to staging:

```bash
docker compose exec -T mysql mysql -uroot -pcapstone merlion_ops_staging \
  < path/to/merlion_ops_incremental.sql
```

Record the incremental file hash and source metadata:

```bash
sha256sum path/to/merlion_ops_incremental.sql
```

Record the filename, SHA-256, received date, source version, affected tables
and approved purpose in the PR or ingestion handoff.

Verify the changed row/identity, not only total counts. For example:

```bash
docker compose exec -T mysql mysql -uroot -pcapstone merlion_ops_staging -e "
SELECT system_version, order_id, delivered_time, outcome
FROM deliveries
WHERE system_version='v2' AND order_id=29816;
"
```

Verify staging before promotion:

```bash
docker compose exec -T mysql mysql -uroot -pcapstone merlion_ops_staging -e "
SELECT COUNT(*) AS drivers FROM drivers;
SELECT COUNT(*) AS orders FROM orders;
SELECT COUNT(*) AS deliveries FROM deliveries;

SELECT COUNT(*) AS orphan_deliveries
FROM deliveries d
LEFT JOIN orders o
  ON o.system_version=d.system_version AND o.order_id=d.order_id
WHERE o.order_id IS NULL;

SELECT COUNT(*) AS orphan_drivers
FROM deliveries d
LEFT JOIN drivers r ON r.driver_id=d.driver_id
WHERE r.driver_id IS NULL;
"
```

Compare staging with live `merlion_express` and inspect each changed
`system_version/order_id` or `delivery_id`. An incremental `DELETE` must be
reviewed because it may remove a source row that later systems use for
provenance or candidate lookup.

Compare table counts in both databases:

```bash
docker compose exec -T mysql mysql -uroot -pcapstone merlion_ops_staging -e "
SELECT 'drivers' AS table_name, COUNT(*) AS count FROM drivers
UNION ALL
SELECT 'orders', COUNT(*) FROM orders
UNION ALL
SELECT 'deliveries', COUNT(*) FROM deliveries;
"

docker compose exec -T mysql mysql -uroot -pcapstone merlion_express -e "
SELECT 'drivers' AS table_name, COUNT(*) AS count FROM drivers
UNION ALL
SELECT 'orders', COUNT(*) FROM orders
UNION ALL
SELECT 'deliveries', COUNT(*) FROM deliveries;
"
```

Only promote after confirming:

- staging counts are expected;
- duplicate composite order identities are absent;
- delivery-to-order joins have no unexpected orphans;
- delivery-to-driver joins have no unexpected orphans;
- every `UPDATE` or `INSERT` was reviewed;
- every `DELETE` is intentional and preserved in review evidence;
- the source hash and dump version are recorded.

Apply only the reviewed incremental statements to live `merlion_express`.
Do not copy an entire staging database or run a blind full-dump replacement.

After promotion, verify the live changed row:

```bash
docker compose exec -T mysql mysql -uroot -pcapstone merlion_express -e "
SELECT system_version, order_id, delivered_time, outcome
FROM deliveries
WHERE system_version='v2' AND order_id=29816;
"
```

Run application reconciliation:

```bash
.venv/bin/python -m scripts.check_sql_provider 29816
.venv/bin/python database/check_clean_cases.py --database merlion_express
```

Do not load the dump directly into `merlion_express` when it contains
`DROP TABLE`, `CREATE TABLE`, or full-snapshot instructions unless John/C
has reviewed an explicit promotion and cutover procedure.

After staging and reconciliation are approved, promote the three instructor
tables into `merlion_express` only through the reviewed migration/procedure.
Do not drop `raw_case_log`, `clean_cases`, `clean_case_members`, or existing
weekly views during promotion.

## 2. New or revised complaint emails

Place text files in:

```text
data/docs/complaint_emails/
```

Run:

```bash
.venv/bin/python -m backend.unstructured.ingest
```

This creates or refreshes file-backed email evidence and policy chunks under
`output/unstructured/`.

Verify with:

```bash
ls output/unstructured/emails.jsonl
ls output/unstructured/manifest.json
```

Email ingestion does not:

- add rows to `orders`, `drivers`, or `deliveries`;
- add or update `raw_case_log`;
- create cleaned complaints;
- copy UI submissions into this folder.

UI complaint text is a session request, not a new source email file.

## 3. New proof-of-delivery images

Place POD images in:

```text
data/images/proof_of_delivery/
```

For a nested package, use:

```text
data/team2_merlion_express_package/images/proof_of_delivery/
```

Preview the extraction work:

```bash
.venv/bin/python -m backend.unstructured.extract_images --dry-run
```

Run extraction:

```bash
.venv/bin/python -m backend.unstructured.extract_images
```

If no paid image call is required and cached results should be checked:

```bash
.venv/bin/python -m backend.unstructured.extract_images --limit 2
```

POD extraction produces file-backed records and a cache under
`output/unstructured/`. It does not change `merlion_ops.sql` or MySQL
operational tables.

Verify:

```bash
ls output/unstructured/pod_records.jsonl
ls output/unstructured/image_manifest.json
```

Do not remove or rewrite existing PODs without recording the source version.

## 4. New or revised rate card

Place the rate-card image in:

```text
data/images/rate_cards/
```

For a nested package:

```text
data/team2_merlion_express_package/images/rate_cards/
```

Run image extraction:

```bash
.venv/bin/python -m backend.unstructured.extract_images
```

Do not overwrite or silently back-date a new card without client authority.
The April 2026 card is the approved retrospective authority in the current
package. A future card needs an explicit effective date and verification.

Verify:

```bash
ls output/unstructured/rate_cards.jsonl
ls output/unstructured/image_manifest.json
```

Rate-card changes remain file-backed until a SQL migration is explicitly
approved.

## 5. New GPS data

Place JSONL updates in:

```text
data/logs/gps_pings_sample.jsonl
```

GPS is currently file-backed. Do not overwrite the source file silently.
Preserve:

- raw epoch
- JSON line number
- driver code
- latitude/longitude
- speed
- source hash
- timezone/alignment status

Run available GPS analysis or B's profiling command:

```bash
.venv/bin/python -m scripts.check_sql_provider
```

Before production use, reconcile:

- 60,000 supplied GPS records
- 40 driver codes
- Unix timestamp semantics
- Singapore-time alignment
- duplicate driver/time observations
- missing or conflicting pings

Do not apply a UTC-to-SGT offset as a confirmed fix until it is reviewed.

## 6. Revised CS case workbook

Place the workbook in:

```text
data/tabular/
```

For a nested package:

```text
data/team2_merlion_express_package/tabular/
```

Apply the main-database migration once or after a schema change:

```bash
docker compose exec -T mysql mysql -uroot -pcapstone merlion_express \
  < database/case_log_migration.sql
```

Load raw workbook rows:

```bash
.venv/bin/python database/load_case_log.py \
  --workbook data/tabular/CS_case_log_Oct25-Jun26.xlsx \
  --database merlion_express
```

Load the cleaned canonical cases:

```bash
.venv/bin/python database/load_clean_cases.py \
  --database merlion_express \
  --rule-version client-dedup-v1
```

Populate reporting zones and delivery-backed driver IDs on the loaded cases.
Repeat these steps after rerunning the clean loader, which recomputes attribution
from the workbook.

```bash
.venv/bin/python database/populate_clean_zones.py --database merlion_express
.venv/bin/python database/populate_clean_corporate.py --database merlion_express
.venv/bin/python database/populate_clean_identity.py --database merlion_express
```

Verify:

```bash
.venv/bin/python database/check_clean_cases.py \
  --database merlion_express
```

Expected counts for the verified current workbook:

```text
raw_case_log: 505
clean_cases: 500
clean_case_members: 505
unmapped memberships: 0
merged duplicate memberships: 5
```

If the workbook is revised, do not assume these counts remain. Update the
rule version and reconciliation script with reviewed evidence.

## 7. Refresh the running API

After file-backed ingestion or MySQL reloading, restart the live API demo:

```bash
.venv/bin/python -m scripts.run_api_demo --provider sql
```

Check health and an order candidate:

```bash
curl -s http://127.0.0.1:8000/api/health
.venv/bin/python -m scripts.check_sql_provider 29816
```

Weekly HTTP reporting remains unavailable until John/C publishes a real
reviewed weekly source.

## 8. Repeatability checks

Rerun the relevant ingestion command and confirm:

- identical source files do not create duplicate raw rows;
- clean reruns leave canonical and membership counts unchanged;
- source hashes and workbook/line locators remain traceable;
- new source versions do not silently replace old evidence;
- unresolved zones/drivers/dates stay unknown rather than guessed;
- API evidence matches the published source.

Stop and review the ingestion if:

- source counts change unexpectedly;
- duplicate candidates appear beyond reviewed groups;
- row/column headers differ;
- image hashes or source files change unexpectedly;
- an order identity is ambiguous;
- date or zone parsing becomes uncertain.
