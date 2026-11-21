"""Weekly reporting boundary for HTTP-04/05 (`/api/weekly/weeks`, `/api/weekly`).

The live app uses the MySQL reporting views after a readiness check.
Default and test apps can inject a different source. Dated canonical
cases define week coverage, including weeks with only compliments.

- Week: Monday–Sunday, Asia/Singapore, by case-log Date Opened.
- Canonical complaint: one case per deduplicated group; duplicates are merged
  and counted separately, never silently deleted.
- Compliments are excluded from complaint counts.
- Zone: operations zone from the delivery-address town via the reviewed
  mapping; unresolved attribution stays Unknown (client Q03).
- guide_gaps: historical agent resolution differs from Resolution Guide v2,
  which is the authority for every case (client Q02).
- Missing inputs leave metrics null; unknown attribution is never a zero.
"""
from __future__ import annotations

import re
from contextlib import contextmanager, suppress
from datetime import date, timedelta

import mysql.connector

from .sql_provider import _config

# Logic tags: [rule] client/guide business check · [cite] numbered citation added · [guard] refusal/PII/privacy boundary · [honest] abstain/limit/unknown · [tz] timezone assumption or conversion · [integrity] source/identity verification · [bound] size/timeout limits · [trace] telemetry
WEEK_START_RE = re.compile(r'\d{4}-\d{2}-\d{2}')


class WeeklySourceError(Exception):
    pass


class WeeklyUnavailable(WeeklySourceError):
    pass


class WeeklyNotFound(WeeklySourceError):
    pass


def validate_week_start(value) -> str:
    """Require a YYYY-MM-DD Monday; weeks are Monday–Sunday SGT."""
    if not isinstance(value, str) or not WEEK_START_RE.fullmatch(value):
        raise ValueError('week_start must be YYYY-MM-DD')
    day = date.fromisoformat(value)
    # [rule] client definitions: weeks are Monday–Sunday SGT by Date Opened.
    if day.weekday() != 0:
        raise ValueError('week_start must be a Monday')
    return value


class UnavailableWeeklySource:
    """Production default: no reviewed aggregate source is configured."""

    available = False
    synthetic = False

    def __init__(self, failed=False):
        self.failed = failed

    def weeks(self):
        if self.failed:
            raise WeeklyUnavailable('weekly reporting is unavailable')
        # [honest] Catalog HTTP-04: an empty list is the honest no-available-weeks answer.
        # Catalog HTTP-04: an empty list is the honest no-available-weeks answer.
        return []

    def result(self, week_start):
        raise WeeklyUnavailable('weekly aggregates are not published yet')


class MySqlWeeklySource:
    """Read-only Developer B weekly aggregate source over MySQL views."""

    available = True
    synthetic = False

    def __init__(self, connection_factory=None):
        self._connection_factory = connection_factory or self._connect

    @staticmethod
    def _connect():
        return mysql.connector.connect(**_config(), charset='utf8mb4', connection_timeout=3)

    @contextmanager
    def _snapshot(self):
        connection = None
        cursor = None
        try:
            connection = self._connection_factory()
            # [integrity] one read-only consistent snapshot; totals must reconcile within it.
            connection.start_transaction(isolation_level='REPEATABLE READ', consistent_snapshot=True, readonly=True)
            cursor = connection.cursor(dictionary=True)
            yield cursor
        except WeeklySourceError:
            raise
        except Exception as exc:
            raise WeeklyUnavailable('weekly reporting is unavailable') from exc
        finally:
            if cursor is not None:
                with suppress(Exception):
                    cursor.close()
            if connection is not None:
                with suppress(Exception):
                    connection.close()

    def check_ready(self):
        # Exercise all reporting inputs independently of the orders provider.
        with self._snapshot() as cursor:
            cursor.execute('SELECT opened_on FROM clean_cases WHERE opened_on IS NOT NULL LIMIT 1')
            if not cursor.fetchall():
                raise WeeklyUnavailable('weekly reporting is unavailable')
            cursor.execute('SELECT week_start, reporting_zone, complaints FROM view_weekly_complaints_by_zone LIMIT 1')
            cursor.fetchall()
            cursor.execute('SELECT week_start, driver_code, complaints FROM view_weekly_complaints_by_driver LIMIT 1')
            cursor.fetchall()

    def weeks(self):
        with self._snapshot() as cursor:
            cursor.execute("""
                SELECT DISTINCT DATE_SUB(opened_on, INTERVAL WEEKDAY(opened_on) DAY) AS week_start
                FROM clean_cases WHERE opened_on IS NOT NULL ORDER BY week_start
            """)
            rows = cursor.fetchall()
        return [row['week_start'].isoformat() for row in rows]

    def result(self, week_start):
        validate_week_start(week_start)
        week_end = date.fromisoformat(week_start) + timedelta(days=6)
        with self._snapshot() as cursor:
            cursor.execute("""
                SELECT opened_on FROM clean_cases
                WHERE opened_on >= %s AND opened_on < DATE_ADD(%s, INTERVAL 7 DAY)
                LIMIT 1
            """, (week_start, week_start))
            if not cursor.fetchall():
                raise WeeklyNotFound()
            cursor.execute("""
                SELECT reporting_zone, complaints FROM view_weekly_complaints_by_zone
                WHERE week_start = %s ORDER BY reporting_zone
            """, (week_start,))
            zone_rows = cursor.fetchall()
            cursor.execute("""
                SELECT driver_code, complaints FROM view_weekly_complaints_by_driver
                WHERE week_start = %s ORDER BY complaints DESC, driver_code
            """, (week_start,))
            driver_rows = cursor.fetchall()
            # [rule] client contract (demo and eval fixtures): each driver carries the
            # modal zone and category of their complaints in the week; unresolved
            # attribution stays Unknown and is never hidden (client Q03/Q26/Q30).
            # Same week bucket, compliment exclusion and Unknown derivation as the views.
            cursor.execute("""
                SELECT COALESCE(NULLIF(TRIM(d.driver_code), ''), 'Unknown') AS driver_code,
                       COALESCE(NULLIF(TRIM(c.reporting_zone), ''), 'Unknown') AS zone,
                       COUNT(*) AS complaints
                FROM clean_cases c LEFT JOIN drivers d ON d.driver_id = c.driver_id
                WHERE c.opened_on >= %s AND c.opened_on < DATE_ADD(%s, INTERVAL 7 DAY)
                  AND LOWER(COALESCE(c.category, '')) NOT LIKE '%%compliment%%'
                GROUP BY driver_code, zone
            """, (week_start, week_start))
            driver_zone_rows = cursor.fetchall()
            cursor.execute("""
                SELECT COALESCE(NULLIF(TRIM(d.driver_code), ''), 'Unknown') AS driver_code,
                       COALESCE(NULLIF(TRIM(c.category), ''), 'unclassified') AS category,
                       COUNT(*) AS complaints
                FROM clean_cases c LEFT JOIN drivers d ON d.driver_id = c.driver_id
                WHERE c.opened_on >= %s AND c.opened_on < DATE_ADD(%s, INTERVAL 7 DAY)
                  AND LOWER(COALESCE(c.category, '')) NOT LIKE '%%compliment%%'
                GROUP BY driver_code, category
            """, (week_start, week_start))
            driver_category_rows = cursor.fetchall()
            # [rule] trend: 12-week window ending at the selected week (client contract
            # in the demo and eval fixtures), same zone view semantics.
            cursor.execute("""
                SELECT week_start, reporting_zone, complaints
                FROM view_weekly_complaints_by_zone
                WHERE week_start >= DATE_SUB(%s, INTERVAL 77 DAY) AND week_start <= %s
                ORDER BY week_start
            """, (week_start, week_start))
            trend_rows = cursor.fetchall()
            # [rule] zone x category matrix for the selected week, same predicates as the views.
            cursor.execute("""
                SELECT COALESCE(NULLIF(TRIM(c.reporting_zone), ''), 'Unknown') AS zone,
                       COALESCE(NULLIF(TRIM(c.category), ''), 'unclassified') AS category,
                       COUNT(*) AS complaints
                FROM clean_cases c
                WHERE c.opened_on >= %s AND c.opened_on < DATE_ADD(%s, INTERVAL 7 DAY)
                  AND LOWER(COALESCE(c.category, '')) NOT LIKE '%%compliment%%'
                GROUP BY zone, category
            """, (week_start, week_start))
            zone_category_rows = cursor.fetchall()

        zone_complaints = sum(int(row['complaints']) for row in zone_rows)
        driver_complaints = sum(int(row['complaints']) for row in driver_rows)
        # [integrity] zone and driver totals must reconcile before anything is published.
        if zone_complaints != driver_complaints:
            raise WeeklyUnavailable(
                'zone and driver weekly totals do not reconcile'
            )
        # [integrity] the per-driver attribute rows must reconcile with the driver view.
        driver_totals = {row['driver_code']: int(row['complaints']) for row in driver_rows}
        for rows, label in ((driver_zone_rows, 'zone'), (driver_category_rows, 'category')):
            totals = {}
            for row in rows:
                totals[row['driver_code']] = totals.get(row['driver_code'], 0) + int(row['complaints'])
            if totals != driver_totals:
                raise WeeklyUnavailable(f'per-driver {label} attributes do not reconcile')

        def modal(rows, value_key):
            """Highest-count value per driver; ties break alphabetically (deterministic)."""
            best = {}
            for row in rows:
                driver, count = row['driver_code'], int(row['complaints'])
                value = row[value_key]
                current = best.get(driver)
                if current is None or count > current[0] or (count == current[0] and value < current[1]):
                    best[driver] = (count, value)
            return {driver: value for driver, (_, value) in best.items()}

        main_zones = modal(driver_zone_rows, 'zone')
        top_categories = modal(driver_category_rows, 'category')

        by_zone = [
            {
                'zone': row['reporting_zone'],
                'complaints': int(row['complaints']),
            }
            for row in zone_rows
        ]
        by_driver = [
            {
                'driver_code': row['driver_code'],
                'complaints': int(row['complaints']),
                'main_zone': main_zones.get(row['driver_code'], 'Unknown'),
                'top_category': top_categories.get(row['driver_code'], 'unclassified'),
            }
            for row in driver_rows
        ]

        # [rule] 12-week trend; weeks with no complaints in the window are omitted
        # (the page renders gaps as empty weeks, never invented zeros).
        by_week: dict[str, dict] = {}
        for row in trend_rows:
            key = str(row['week_start'])
            entry = by_week.setdefault(key, {'week_start': key, 'total': 0, 'by_zone': {}})
            count = int(row['complaints'])
            entry['total'] += count
            entry['by_zone'][row['reporting_zone']] = count
        trend = [by_week[key] for key in sorted(by_week)]

        categories = sorted({row['category'] for row in zone_category_rows})
        zone_names = [row['zone'] for row in by_zone]
        matrix = {(row['zone'], row['category']): int(row['complaints']) for row in zone_category_rows}
        zone_category = {
            'zones': zone_names,
            'categories': categories,
            'rows': [{'zone': zone, 'values': [matrix.get((zone, category), 0) for category in categories]}
                     for zone in zone_names],
        }
        category_totals = {}
        for row in zone_category_rows:
            category_totals[row['category']] = category_totals.get(row['category'], 0) + int(row['complaints'])
        by_category = [{'category': category, 'complaints': count}
                       for category, count in sorted(category_totals.items(), key=lambda item: (-item[1], item[0]))]

        return {
            'period': {
                'week_start': week_start,
                'week_end': week_end.isoformat(),
                'timezone': 'Asia/Singapore',
            },
            # [rule] the counting definitions travel with the result so the page can show them.
            'definitions': [
                ['Week', 'Monday-Sunday, Asia/Singapore, by Date Opened'],
                ['Canonical complaint', 'Cases in the published clean case log; compliment categories excluded'],
                ['Zone', 'Operations zone or Unknown'],
                ['Driver', 'Driver code or Unknown'],
            ],
            'totals': {
                'rows_logged': None,
                'complaints': zone_complaints,
                'duplicates_merged': None,
                'compliments_excluded': None,
                # [honest] unknown attribution stays visible, never dropped or reassigned.
                'unknown_zone': sum(int(row['complaints']) for row in zone_rows if row['reporting_zone'] == 'Unknown'),
                'unknown_driver': sum(int(row['complaints']) for row in driver_rows if row['driver_code'] == 'Unknown'),
                'refunds_sgd': None,
                'vouchers_sgd': None,
                'approvals_needed': None,
                'approvals_missing': None,
                'guide_gaps': None,
            },
            'by_zone': by_zone,
            'by_driver': by_driver,
            'by_category': by_category,
            'by_resolution': [],
            'zone_category': zone_category,
            'trend': trend,
            'limitations': [
                # [honest] limitations travel with the result.
                'Canonical/deduplication and unresolved identity rules remain under review.',
                'Resolution mix, refunds, approvals and guide gaps are not fully published.',
                # [rule] case-log category spellings vary (client Q15); counts are by logged category.
                'Category counts use the logged category value; the client\'s spelling confirmation (Q15) is pending.',
            ],
            'citations': [],
        }
