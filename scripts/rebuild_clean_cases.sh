#!/usr/bin/env bash
# Rebuild the cleaned case log end to end in the supported order:
#
#   1. load_clean_cases.py        — full rebuild; wipes all enrichment on every run
#                                  (PR26 review P1), so the three enrichment steps
#                                  below must always follow it.
#   2. populate_clean_zones.py    — client Q03/Q26: address-town reporting zones.
#   3. populate_clean_corporate.py — client Q16: email-backed corporate accounts.
#   4. populate_clean_identity.py — client Q18: driver attribution from the
#                                  latest delivery, not the hand-typed case log.
#
# Connection settings: pass the same flags the Python scripts take, or set none
# and the script reads CAPSTONE_DB_* from .env (explicit arguments always win).
#
# Usage (from the repository root):
#   scripts/rebuild_clean_cases.sh
#   scripts/rebuild_clean_cases.sh --host 127.0.0.1 --user root --password ... --database merlion_express
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PYTHON="$ROOT/.venv/bin/python"
[ -x "$PYTHON" ] || PYTHON=python3

if [ "$#" -eq 0 ]; then
    if [ ! -f "$ROOT/.env" ]; then
        echo "No arguments given and $ROOT/.env not found; pass --host/--user/--password/--database." >&2
        exit 2
    fi
    set -a
    # shellcheck disable=SC1091
    . "$ROOT/.env"
    set +a
    ARGS=(--host "${CAPSTONE_DB_HOST:-127.0.0.1}"
          --port "${CAPSTONE_DB_PORT:-3306}"
          --user "${CAPSTONE_DB_USER:-root}"
          --password "${CAPSTONE_DB_PASSWORD:-capstone}"
          --database "${CAPSTONE_DB_NAME:-merlion_express}")
else
    ARGS=("$@")
fi

cd "$ROOT"

echo '== preflight: corporate email artifact =='
"$PYTHON" database/populate_clean_corporate.py --check "${ARGS[@]}"

echo '== 1/4 load_clean_cases.py (full rebuild; clears enrichment) =='
"$PYTHON" database/load_clean_cases.py "${ARGS[@]}"

echo '== 2/4 populate_clean_zones.py (client Q03/Q26 address-town zones) =='
"$PYTHON" database/populate_clean_zones.py "${ARGS[@]}"

echo '== 3/4 populate_clean_corporate.py (client Q16 email-backed accounts) =='
"$PYTHON" database/populate_clean_corporate.py "${ARGS[@]}"

echo '== 4/4 populate_clean_identity.py (client Q18 delivery-backed drivers) =='
"$PYTHON" database/populate_clean_identity.py "${ARGS[@]}"

echo '== verification =='
"$PYTHON" - "${ARGS[@]}" <<'PY'
import sys
import mysql.connector

opts = dict(zip(sys.argv[1::2], sys.argv[2::2]))
connection = mysql.connector.connect(
    host=opts['--host'], port=int(opts['--port']), user=opts['--user'],
    password=opts['--password'], database=opts['--database'], charset='utf8mb4')
cursor = connection.cursor()
for label, sql in (
    ('row counts', "SELECT 'clean_cases', COUNT(*) FROM clean_cases UNION ALL "
                   "SELECT 'clean_case_members', COUNT(*) FROM clean_case_members"),
    ('order identity', "SELECT COALESCE(order_link_status, 'NULL'), COUNT(*) FROM clean_cases "
                       "GROUP BY order_link_status ORDER BY 2 DESC"),
    ('zones (expect ~5 unresolved)', "SELECT COALESCE(reporting_zone, 'NULL'), COUNT(*) FROM clean_cases "
                                     "WHERE reporting_zone IS NULL OR zone_status = 'address_town_resolved' "
                                     "GROUP BY reporting_zone"),
    ('drivers (38 unresolved is the report baseline)', "SELECT COALESCE(driver_link_status, 'NULL'), COUNT(*) "
                                                       "FROM clean_cases GROUP BY driver_link_status"),
):
    print('--', label)
    cursor.execute(sql)
    for row in cursor.fetchall():
        print('  ', ' | '.join(str(value) for value in row))
connection.close()
PY

echo 'Done. Unknown drivers should be a small minority (report baseline: 38), not most cases.'
