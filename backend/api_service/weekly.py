"""Weekly reporting boundary for HTTP-04/05 (`/api/weekly/weeks`, `/api/weekly`).

B (Jenn) computes the aggregates; this module only exposes them (contracts
"Weekly summary": B computes; C exposes). The source is injectable like the
structured provider: the production default is unavailable and stays honest
(empty week list, 503 with limitations) until B's reviewed data lands.

Definitions recorded below are C's proposed defaults pending B's confirmation
(client Q01–Q06; catalog section 8 "Reporting definitions"):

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
from datetime import date, timedelta
import os

import mysql.connector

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
    if day.weekday() != 0:
        raise ValueError('week_start must be a Monday')
    return value


class UnavailableWeeklySource:
    """Production default: no reviewed aggregate source is configured."""

    available = False
    synthetic = False

    def weeks(self):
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
        return mysql.connector.connect(
            host=os.environ.get('CAPSTONE_DB_HOST', '127.0.0.1'),
            port=int(os.environ.get('CAPSTONE_DB_PORT', '3306')),
            user=os.environ.get('CAPSTONE_DB_USER', 'root'),
            password=os.environ.get('CAPSTONE_DB_PASSWORD', 'capstone'),
            database=os.environ.get('CAPSTONE_DB_NAME', 'merlion_express'),
            charset='utf8mb4',
            connection_timeout=3,
        )

    def _fetchall(self, query, params=()):
        connection = self._connection_factory()
        try:
            cursor = connection.cursor(dictionary=True)
            cursor.execute(query, params)
            return cursor.fetchall()
        finally:
            try:
                cursor.close()
            except Exception:
                pass
            connection.close()

    def weeks(self):
        rows = self._fetchall(
            """
            SELECT DISTINCT week_start
            FROM view_weekly_complaints_by_zone
            ORDER BY week_start
            """
        )
        return [row['week_start'].isoformat() for row in rows]

    def result(self, week_start):
        validate_week_start(week_start)
        week_end = date.fromisoformat(week_start) + timedelta(days=6)

        zone_rows = self._fetchall(
            """
            SELECT reporting_zone, complaints
            FROM view_weekly_complaints_by_zone
            WHERE week_start = %s
            ORDER BY reporting_zone
            """,
            (week_start,),
        )
        driver_rows = self._fetchall(
            """
            SELECT driver_code, complaints
            FROM view_weekly_complaints_by_driver
            WHERE week_start = %s
            ORDER BY complaints DESC, driver_code
            """,
            (week_start,),
        )

        zone_complaints = sum(int(row['complaints']) for row in zone_rows)
        driver_complaints = sum(int(row['complaints']) for row in driver_rows)
        if zone_complaints != driver_complaints:
            raise WeeklyUnavailable(
                'zone and driver weekly totals do not reconcile'
            )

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
            }
            for row in driver_rows
        ]

        return {
            'period': {
                'week_start': week_start,
                'week_end': week_end.isoformat(),
                'timezone': 'Asia/Singapore',
            },
            'definitions': [
                ['Week', 'Monday-Sunday, Asia/Singapore, by Date Opened'],
                ['Canonical complaint', '500 canonical cases under client-dedup-v1'],
                ['Zone', 'Operations zone or Unknown'],
                ['Driver', 'Driver code or Unknown'],
            ],
            'totals': {
                'rows_logged': None,
                'complaints': zone_complaints,
                'duplicates_merged': None,
                'compliments_excluded': None,
                'unknown_zone': None,
                'unknown_driver': None,
                'refunds_sgd': None,
                'vouchers_sgd': None,
                'approvals_needed': None,
                'approvals_missing': None,
                'guide_gaps': None,
            },
            'by_zone': by_zone,
            'by_driver': by_driver,
            'by_category': [],
            'by_resolution': [],
            'zone_category': {
                'zones': [row['zone'] for row in by_zone],
                'categories': [],
                'rows': [],
            },
            'trend': [],
            'limitations': [
                'Canonical/deduplication and unresolved identity rules remain under review.',
                'Category, resolution, refunds, approvals and guide gaps are not fully published.',
            ],
            'citations': [],
        }
