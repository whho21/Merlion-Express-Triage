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
- guide_gaps: confirmed gap = refund above S$50 without PN approval
  (client Q16); still-to-check flags are counted separately (client Q31).
- Missing inputs leave metrics null; unknown attribution is never a zero.
- Model spend: the estimated token cost A's tools logged for the week, from the
  file-backed spend log, split into batch ingestion and complaint-flow usage;
  an unpublished log stays null, never a zero.
"""
from __future__ import annotations

import re
from contextlib import contextmanager, suppress
import json
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import mysql.connector

from .sql_provider import _config

# Logic tags: [rule] client/guide business check · [cite] numbered citation added · [guard] refusal/PII/privacy boundary · [honest] abstain/limit/unknown · [tz] timezone assumption or conversion · [integrity] source/identity verification · [bound] size/timeout limits · [trace] telemetry
WEEK_START_RE = re.compile(r'\d{4}-\d{2}-\d{2}')
SGT = ZoneInfo('Asia/Singapore')
# [trace] model token spend is A's file-backed log (output/unstructured/spend_log.jsonl),
# written by the vision / embedding / answer tools; it is not a MySQL reporting input.
SPEND_LOG_REL = Path('output') / 'unstructured' / 'spend_log.jsonl'
# [bound] the spend log is capped like the other published artifacts.
SPEND_LOG_BYTES = 8_000_000
# [rule] batch ingestion = the one-off offline runs; everything else (answer phrasing,
# query-time embeddings) is complaint-flow usage, however small its cost.
BATCH_TOOLS = frozenset({'extract_images', 'build_index'})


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
        return []

    def result(self, week_start):
        # [honest] the unconfigured default never invents aggregates: it refuses.
        raise WeeklyUnavailable('weekly aggregates are not published yet')


class MySqlWeeklySource:
    """Read-only Developer B weekly aggregate source over MySQL views."""

    available = True
    synthetic = False

    @staticmethod
    def _published_amount(total, bucket, resolution_rows):
        """B-confirmed rule (issue #73): totals are parsed logged amounts only;
        a missing or unparseable amount is excluded, never published as a real
        zero. When the week has no case in the bucket at all, zero is real."""
        has_bucket = any(row['resolution'] == bucket for row in resolution_rows)
        if total is None:
            return None if has_bucket else 0.0
        return float(total)

    def __init__(self, connection_factory=None, spend_log_path=None):
        self._connection_factory = connection_factory or self._connect
        # [trace] injectable so tests can redirect the spend log; default is the repo artifact.
        self._spend_log_path = Path(spend_log_path) if spend_log_path else Path(__file__).resolve().parents[2] / SPEND_LOG_REL

    @staticmethod
    def _connect():
        # [bound] 3s connection timeout: readiness and reads fail fast, never hang.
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
            # [guard] raw database errors never leave this module: they become the
            # fixed, credential-free 'weekly reporting is unavailable' message.
            raise WeeklyUnavailable('weekly reporting is unavailable') from exc
        finally:
            if cursor is not None:
                with suppress(Exception):
                    cursor.close()
            if connection is not None:
                with suppress(Exception):
                    connection.close()

    def check_ready(self):
        # [integrity] readiness exercises every reporting input independently of the
        # orders provider: dated cases, then each reviewed view; startup reports the
        # weekly feature unavailable when any input is missing.
        # [bound] LIMIT 1 probes: readiness reads structure, never full result sets.
        with self._snapshot() as cursor:
            cursor.execute('SELECT opened_on FROM clean_cases WHERE opened_on IS NOT NULL LIMIT 1')
            if not cursor.fetchall():
                raise WeeklyUnavailable('weekly reporting is unavailable')
            cursor.execute('SELECT week_start, reporting_zone, complaints FROM view_weekly_complaints_by_zone LIMIT 1')
            cursor.fetchall()
            cursor.execute('SELECT week_start, driver_code, complaints FROM view_weekly_complaints_by_driver LIMIT 1')
            cursor.fetchall()

    def weeks(self):
        # [rule] client definitions: published weeks come from dated canonical cases,
        # bucketed Monday–Sunday SGT by Date Opened.
        # [honest] compliment-only weeks are published too — coverage, not complaint counts.
        with self._snapshot() as cursor:
            cursor.execute("""
                SELECT DISTINCT DATE_SUB(opened_on, INTERVAL WEEKDAY(opened_on) DAY) AS week_start
                FROM clean_cases WHERE opened_on IS NOT NULL ORDER BY week_start
            """)
            rows = cursor.fetchall()
        return [row['week_start'].isoformat() for row in rows]

    def _model_spend(self, week_start, week_end):
        """[trace] aggregate A's model token spend for one SGT week from the file-backed
        spend log (vision / embedding / answer runs). Returns the totals dict — week
        figures, to-date figures, and the batch-ingestion / complaint-flow split —
        or None when the log is not published (null on the screen, never an invented zero)."""
        try:
            raw = self._spend_log_path.read_bytes()[:SPEND_LOG_BYTES]
        except OSError:
            # [honest] an unpublished log is unknown, never a zero.
            return None
        start, end = date.fromisoformat(week_start), date.fromisoformat(week_end)
        spend = tokens = calls = 0
        total_spend = total_tokens = total_calls = 0
        # [rule] client requirement: the published total covers BOTH batch ingestion
        # (one-off vision + embedding runs) and complaint-flow usage (answer phrasing
        # and any query-time embeddings), so the two sources are totalled separately.
        batch_spend = flow_spend = 0
        any_valid = in_week = False
        for line in raw.decode('utf-8', 'replace').splitlines():
            if not line.strip():
                continue
            try:
                entry = json.loads(line)
                run_at = datetime.fromisoformat(str(entry['run_at']))
                # [tz] the log is written in UTC (extract_images._now); bucket by the SGT
                # calendar week; naive timestamps are read as Singapore wall time.
                day = run_at.astimezone(SGT).date() if run_at.tzinfo else run_at.date()
                any_valid = True
                cost = float(entry.get('est_cost_usd') or 0.0)
                used = int(entry.get('prompt_tokens') or 0) + int(entry.get('completion_tokens') or 0)
                runs = int(entry.get('paid_calls') or 0) + int(entry.get('failed_calls') or 0)
                # [rule] the cumulative to-date figures are model spend across all weeks,
                # so the tile stays meaningful on weeks inside the case-log timeline.
                total_spend += cost
                total_tokens += used
                total_calls += runs
                if entry.get('tool') in BATCH_TOOLS:
                    batch_spend += cost
                else:
                    # [honest] unknown or unnamed tools count as complaint flow, so the
                    # published total never loses a logged run to a schema surprise.
                    flow_spend += cost
                if not start <= day <= end:
                    continue
                in_week = True
                spend += cost
                tokens += used
                calls += runs
            except (ValueError, TypeError, KeyError):
                # [honest] malformed lines are skipped, never guessed into totals.
                continue
        if not any_valid:
            return None
        if not in_week:
            # [honest] an active log with no entries this week is a real zero for the week;
            # the to-date totals still carry the whole published log.
            return {'model_spend_usd': 0.0, 'model_tokens': 0, 'model_calls': 0,
                    'model_spend_usd_total': round(total_spend, 6), 'model_tokens_total': total_tokens,
                    'model_calls_total': total_calls,
                    'model_spend_batch_usd': round(batch_spend, 6), 'model_spend_flow_usd': round(flow_spend, 6)}
        return {'model_spend_usd': round(spend, 6), 'model_tokens': tokens, 'model_calls': calls,
                'model_spend_usd_total': round(total_spend, 6), 'model_tokens_total': total_tokens,
                'model_calls_total': total_calls,
                'model_spend_batch_usd': round(batch_spend, 6), 'model_spend_flow_usd': round(flow_spend, 6)}

    def result(self, week_start):
        validate_week_start(week_start)
        week_end = date.fromisoformat(week_start) + timedelta(days=6)
        with self._snapshot() as cursor:
            # [integrity] coverage first: an unknown or empty week is 404 WeeklyNotFound,
            # never zero-filled; compliment-only weeks still count as coverage.
            # [tz] opened_on is a DATE; the Mon–Sun SGT bucket is the comparison window.
            cursor.execute("""
                SELECT opened_on FROM clean_cases
                WHERE opened_on >= %s AND opened_on < DATE_ADD(%s, INTERVAL 7 DAY)
                LIMIT 1
            """, (week_start, week_start))
            if not cursor.fetchall():
                raise WeeklyNotFound()
            # [rule] client definitions: zone and driver weekly aggregates come from
            # B's reviewed views — dedup canonical cases, compliments excluded,
            # unresolved attribution stays Unknown (Q01/Q03/Q21).
            # [bound] aggregates are precomputed in the views; no row scanning here.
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
            # [rule] client Q13: the log's five resolution buckets are already uniform
            # (Refund / Re-deliver / Reject / Apology only / Compensate); the guide
            # itself specifies 'Apology only', so it stays the fifth outcome.
            cursor.execute("""
                SELECT COALESCE(NULLIF(TRIM(c.historical_resolution), ''), 'Unrecorded') AS resolution,
                       COUNT(*) AS cases
                FROM clean_cases c
                WHERE c.opened_on >= %s AND c.opened_on < DATE_ADD(%s, INTERVAL 7 DAY)
                  AND LOWER(COALESCE(c.category, '')) NOT LIKE '%%compliment%%'
                GROUP BY resolution
                ORDER BY cases DESC, resolution
            """, (week_start, week_start))
            resolution_rows = cursor.fetchall()
            # [rule] client Q01/Q21: compliments are logged but excluded from complaints;
            # one complaint = one case, duplicates merged but never deleted.
            cursor.execute("""
                SELECT COUNT(*) AS compliments FROM clean_cases c
                WHERE c.opened_on >= %s AND c.opened_on < DATE_ADD(%s, INTERVAL 7 DAY)
                  AND LOWER(COALESCE(c.category, '')) LIKE '%%compliment%%'
            """, (week_start, week_start))
            compliments_row = cursor.fetchone() or {}
            cursor.execute("""
                SELECT COUNT(*) AS rows_logged FROM clean_case_members m
                JOIN clean_cases c ON c.case_id = m.case_id
                WHERE c.opened_on >= %s AND c.opened_on < DATE_ADD(%s, INTERVAL 7 DAY)
            """, (week_start, week_start))
            members_row = cursor.fetchone() or {}
            # [rule] client Q14/Q16: refunds and vouchers are the logged amounts; every
            # refund above S$50 needs PN approval (Head of CX), so a logged refund above
            # S$50 without PN approval is a confirmed guide gap (client Q31: confirmed
            # cases published, checks still needed counted separately).
            cursor.execute("""
                SELECT SUM(c.refund_amount) AS refunds_sgd, SUM(c.voucher_amount) AS vouchers_sgd,
                       SUM(c.refund_amount > 50) AS approvals_needed,
                       SUM(c.refund_amount > 50 AND c.approval_status <> 'PN_APPROVED') AS approvals_missing,
                       SUM(c.guide_gap_status IN ('late_not_assessed', 'cod_not_assessed',
                                                  'corporate_not_assessed')) AS to_check
                FROM clean_cases c
                WHERE c.opened_on >= %s AND c.opened_on < DATE_ADD(%s, INTERVAL 7 DAY)
            """, (week_start, week_start))
            money_row = cursor.fetchone() or {}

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
            # [rule] deterministic tie-break so published rankings are reproducible.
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
        # [honest] a driver missing from the attribute rows still publishes with the
        # Unknown/unclassified defaults — attribution gaps are never dropped.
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
        # [rule] the heat map aligns each zone's values to the sorted category list;
        # missing combinations publish as 0 (no complaints of that kind), never null.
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

        # [rule] client Q31: confirmed guide gaps and still-to-check cases are two
        # separate numbers; the confirmed set is refunds above S$50 without PN
        # approval (client Q16). 'guide_gaps_to_check' is additive to the published
        # totals contract until B/D adopt it.
        # [rule] B-confirmed identity (issue #73): rows_logged = complaints +
        # compliments_excluded + duplicates_merged; member rows follow the
        # canonical case's week.
        rows_logged = int((members_row.get('rows_logged') if members_row else 0) or 0)
        compliments_excluded = int((compliments_row.get('compliments') if compliments_row else 0) or 0)
        confirmed_gaps = int((money_row.get('approvals_missing') if money_row else 0) or 0)
        to_check = int((money_row.get('to_check') if money_row else 0) or 0)
        totals = {
            'rows_logged': rows_logged,
            'complaints': zone_complaints,
            'duplicates_merged': max(rows_logged - zone_complaints - compliments_excluded, 0),
            'compliments_excluded': compliments_excluded,
            # [honest] unknown attribution stays visible, never dropped or reassigned.
            'unknown_zone': sum(int(row['complaints']) for row in zone_rows if row['reporting_zone'] == 'Unknown'),
            'unknown_driver': sum(int(row['complaints']) for row in driver_rows if row['driver_code'] == 'Unknown'),
            # [rule] B-confirmed (issue #73): logged, parsed amounts only; missing or
            # unparseable values are excluded, never treated as a real zero. A week
            # whose resolution buckets imply no refunds/compensations at all is a
            # real zero; a bucket present with no parsed amount stays null (unknown).
            'refunds_sgd': self._published_amount(money_row.get('refunds_sgd') if money_row else None,
                                                  'Refund', resolution_rows),
            'vouchers_sgd': self._published_amount(money_row.get('vouchers_sgd') if money_row else None,
                                                   'Compensate', resolution_rows),
            'approvals_needed': int((money_row.get('approvals_needed') if money_row else 0) or 0),
            'approvals_missing': confirmed_gaps,
            'guide_gaps': confirmed_gaps,
            'guide_gaps_to_check': to_check,
        }
        # [trace] model token spend joins the published totals; the file-backed log is
        # aggregated outside the MySQL snapshot on purpose (A's artifact, not B's views).
        spend = self._model_spend(week_start, week_end.isoformat())
        # [honest] an unpublished log publishes nulls, never missing keys or zeros.
        totals.update(spend or {'model_spend_usd': None, 'model_tokens': None, 'model_calls': None,
                                'model_spend_usd_total': None, 'model_tokens_total': None,
                                'model_calls_total': None,
                                'model_spend_batch_usd': None, 'model_spend_flow_usd': None})
        by_resolution = [{'resolution': row['resolution'], 'cases': int(row['cases'])}
                         for row in resolution_rows]

        limitations = [
            # [honest] limitations travel with the result.
            'Canonical/deduplication and unresolved identity rules remain under review.',
            'Guide-gap comparison covers refunds above S$50 only; late/COD/corporate checks stay in guide_gaps_to_check.',
            'Category counts use the logged category value; the client\'s spelling confirmation (Q15) is pending.',
        ]
        if spend is None:
            # [honest] an unpublished spend log is unknown on the screen, never a zero.
            limitations.append('Model spend is not published; the token-spend log stays unknown.')
        else:
            limitations.append('Model spend covers A\'s logged vision / embedding / answer runs; costs are estimates, not invoices.')
        return {
            'period': {
                'week_start': week_start,
                'week_end': week_end.isoformat(),
                # [tz] the reporting period is Singapore time by client definition (Q01).
                'timezone': 'Asia/Singapore',
            },
            # [rule] the counting definitions travel with the result so the page can show them.
            'definitions': [
                ['Week', 'Monday-Sunday, Asia/Singapore, by Date Opened'],
                ['Canonical complaint', 'Cases in the published clean case log; compliment categories excluded'],
                ['Zone', 'Operations zone or Unknown'],
                ['Driver', 'Driver code or Unknown'],
                # [rule] client Q13/Q14/Q16/Q31: resolution buckets and gap counting travel with the result.
                ['Resolution', 'Logged resolution: re-deliver, refund, compensate, reject, apology only (client Q13)'],
                ['Guide gaps', 'Confirmed: refunds above S$50 without PN approval (client Q16). To-check counts stay separate (client Q31)'],
                ['Refunds', 'Parsed logged amounts only; missing or unparseable values are excluded, never counted as zero (B-confirmed, issue #73)'],
                # [trace] the spend definition travels with the result so the page can show it.
                ['Model spend', 'Estimated token cost logged by the vision / embedding / answer tools for this SGT week; total covers batch ingestion and complaint flow (shown separately on the tile); unpublished log stays null'],
            ],
            'totals': totals,
            'by_zone': by_zone,
            'by_driver': by_driver,
            'by_category': by_category,
            'by_resolution': by_resolution,
            'zone_category': zone_category,
            'trend': trend,
            'limitations': limitations,
            'citations': [],
            # [honest] no numbered citations: the page's provenance is the definitions
            # array (the counting rules above) plus the limitations — aggregates are
            # computed from the reviewed views, not cited documents.
        }
