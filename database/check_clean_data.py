#!/usr/bin/env python3
"""Read-only data health check for the cleaned case log and weekly views.

Doubles as a database connectivity test: any connection problem is reported
with the same credential-free diagnosis the API uses.

Run from the repository root:

    python3 database/check_clean_data.py            # settings from .env (CAPSTONE_DB_*)
    python3 database/check_clean_data.py --host 127.0.0.1 --user root --password ...

Exit code 0 = healthy, 1 = a check failed, 2 = could not connect.
Reads nothing but counts and status columns; never prints customer data.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.api_service.sql_provider import _config, readiness_issue  # noqa: E402

import mysql.connector  # noqa: E402

# Audit baselines (docs/04-Testing_Evals/data_quality_report.md).
SOURCE_BASELINES = {'drivers': 40, 'orders': 25_833, 'deliveries': 24_802}
CASE_CONTRACT = {'raw_case_log': 505, 'clean_cases': 500, 'clean_case_members': 505}
REQUIRED_TABLES = ('raw_case_log', 'clean_cases', 'clean_case_members',
                   'drivers', 'orders', 'deliveries')
REQUIRED_VIEWS = ('view_weekly_complaints_by_driver', 'view_weekly_complaints_by_zone')

# Shares above which the enrichment pipeline is considered broken, not merely
# incomplete. Baselines: drivers 38/500 unresolved (7.6%), orders 75/500
# ambiguous (15%), zones 5/500 (1%), weekly Unknown well under half.
FAIL_SHARES = {'driver_null': 0.20, 'order_unresolved': 0.25, 'zone_null': 0.10,
               'weekly_unknown_driver': 0.30}


def arguments(argv=None):
    config = _config()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database', default=config['database'])
    parser.add_argument('--host', default=config['host'])
    parser.add_argument('--port', type=int, default=config['port'])
    parser.add_argument('--user', default=config['user'])
    parser.add_argument('--password', default=config['password'])
    return parser.parse_args(argv)


def collect(cursor):
    """All counts in one connection; raises if anything is missing."""
    checks = {}
    existing = set()
    cursor.execute("SHOW FULL TABLES")
    for row in cursor.fetchall():
        existing.add(row[0])
    for name in REQUIRED_TABLES:
        if name not in existing:
            raise RuntimeError(f"table {name} is missing; import the seed and run the loaders")
        cursor.execute(f'SELECT COUNT(*) FROM {name}')
        checks[name] = cursor.fetchone()[0]
    for name in REQUIRED_VIEWS:
        if name not in existing:
            raise RuntimeError(f"view {name} is missing; run database/case_log_migration.sql")
        cursor.execute(f'SELECT COUNT(*) FROM {name}')
        checks[name] = cursor.fetchone()[0]

    def one(sql):
        cursor.execute(sql)
        return cursor.fetchone()[0]

    total = checks['clean_cases']
    checks['driver_null'] = one('SELECT COUNT(*) FROM clean_cases WHERE driver_id IS NULL')
    checks['order_unresolved'] = one(
        "SELECT COUNT(*) FROM clean_cases WHERE system_version IS NULL OR order_id IS NULL")
    checks['zone_null'] = one('SELECT COUNT(*) FROM clean_cases WHERE reporting_zone IS NULL')
    checks['weekly_unknown_driver'] = one(
        "SELECT COALESCE(SUM(CASE WHEN driver_code = 'Unknown' THEN complaints ELSE 0 END), 0) "
        "FROM view_weekly_complaints_by_driver")
    checks['weekly_total'] = one('SELECT COALESCE(SUM(complaints), 0) FROM view_weekly_complaints_by_driver')
    checks['clean_total'] = total
    return checks


def evaluate(checks):
    """(level, message) pairs: 'ok', 'warn' or 'fail'. Pure; no database access."""
    results = []
    for name, expected in CASE_CONTRACT.items():
        actual = checks.get(name)
        level = 'ok' if actual == expected else 'fail'
        results.append((level, f'{name}: {actual} rows (contract {expected})'))
    for name, expected in SOURCE_BASELINES.items():
        actual = checks.get(name, 0)
        if actual == 0:
            results.append(('fail', f'{name}: empty; the SQL dump is not imported'))
        elif actual < expected * 0.75:
            results.append(('warn', f'{name}: {actual} rows (audit baseline {expected})'))
        else:
            results.append(('ok', f'{name}: {actual} rows (audit baseline {expected})'))

    total = max(checks.get('clean_total') or 0, 1)
    for key, label in (('driver_null', 'clean cases without driver attribution'),
                       ('order_unresolved', 'clean cases without an order identity'),
                       ('zone_null', 'clean cases without a reporting zone')):
        share = checks.get(key, total) / total
        level = 'ok' if share <= FAIL_SHARES[key] else 'fail'
        results.append((level, f'{label}: {checks.get(key, 0)}/{checks.get("clean_total")} '
                               f'({share:.0%}, limit {FAIL_SHARES[key]:.0%})'))
    weekly_total = checks.get('weekly_total') or 0
    if weekly_total:
        share = checks.get('weekly_unknown_driver', 0) / weekly_total
        level = 'ok' if share <= FAIL_SHARES['weekly_unknown_driver'] else 'fail'
        results.append((level, f'weekly complaints with driver Unknown: '
                               f'{checks.get("weekly_unknown_driver")}/{weekly_total} ({share:.0%})'))
    else:
        results.append(('warn', 'weekly views return no complaint rows; check opened_on and categories'))
    return results


def hints(results):
    failed = {message.split(':')[0] for level, message in results if level == 'fail'}
    if 'clean cases without driver attribution' in failed:
        yield 'Run database/populate_clean_identity.py (client Q18) — see database/rebuild_clean_cases.sh.'
    if 'clean cases without an order identity' in failed:
        yield 'Run database/rebuild_clean_cases.sh to rebuild and re-apply enrichment.'
    if 'clean cases without a reporting zone' in failed:
        yield 'Run database/populate_clean_zones.py (client Q03/Q26).'
    if 'view_weekly_complaints_by_driver' in failed or 'view_weekly_complaints_by_zone' in failed:
        yield 'Run database/case_log_migration.sql to create the weekly views.'


def main(argv=None):
    args = arguments(argv)
    try:
        connection = mysql.connector.connect(
            host=args.host, port=args.port, user=args.user,
            password=args.password, database=args.database, charset='utf8mb4')
    except mysql.connector.Error as exc:
        print(f'FAIL: could not connect to {args.user}@{args.host}:{args.port}/{args.database}')
        print(readiness_issue(exc))
        return 2
    try:
        cursor = connection.cursor()
        try:
            checks = collect(cursor)
        except RuntimeError as exc:
            print(f'FAIL: {exc}')
            return 1
        finally:
            cursor.close()
    finally:
        connection.close()

    results = evaluate(checks)
    for level, message in results:
        print(f"[{'ok' if level == 'ok' else level.upper():4}] {message}")
    failed = any(level == 'fail' for level, _ in results)
    for hint in hints(results):
        print(f'       hint: {hint}')
    print('Data check passed.' if not failed else 'Data check FAILED.')
    return 1 if failed else 0


if __name__ == '__main__':
    raise SystemExit(main())
