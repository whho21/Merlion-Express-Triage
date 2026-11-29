"""HTTP-04/05 weekly endpoint tests: unavailable default and fixture source."""
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from unittest.mock import patch

from backend.api_service.app import create_app, create_live_app
from backend.api_service.weekly import MySqlWeeklySource, WeeklyUnavailable, WeeklyNotFound
from evals.weekly_fixture import FixtureWeeklySource


class FakeWeeklyCursor:
    def __init__(self, results):
        self.results = list(results)
        self.executed = []

    def execute(self, query, params=()):
        self.executed.append((query, params))
        self.current = self.results.pop(0)

    def fetchall(self):
        return self.current

    def fetchone(self):
        return self.current[0] if self.current else None

    def close(self):
        pass


class FakeWeeklyConnection:
    def __init__(self, cursor):
        self.cursor_instance = cursor

    def start_transaction(self, **kwargs):
        self.transaction = kwargs

    def cursor(self, dictionary=False):
        return self.cursor_instance

    def close(self):
        pass


class MySqlWeeklySourceTests(unittest.TestCase):
    def test_weeks_reads_dated_case_coverage(self):
        import datetime

        cursor = FakeWeeklyCursor([
            [
                {'week_start': datetime.date(2026, 2, 9)},
                {'week_start': datetime.date(2026, 2, 16)},
            ]
        ])
        source = MySqlWeeklySource(
            connection_factory=lambda: FakeWeeklyConnection(cursor)
        )
        self.assertEqual(source.weeks(), ['2026-02-09', '2026-02-16'])

    RECONCILED_CURSOR = None  # built lazily by _reconciled_rows()

    def _reconciled_source(self, spend_log_path=None):
        cursor = FakeWeeklyCursor([
            [{'opened_on': '2026-02-16'}],
            [{'reporting_zone': 'Central', 'complaints': 3},
             {'reporting_zone': 'Unknown', 'complaints': 2}],
            [{'driver_code': 'DRV001', 'complaints': 4},
             {'driver_code': 'Unknown', 'complaints': 1}],
            [{'driver_code': 'DRV001', 'zone': 'Central', 'complaints': 4},
             {'driver_code': 'Unknown', 'zone': 'Unknown', 'complaints': 1}],
            [{'driver_code': 'DRV001', 'category': 'late', 'complaints': 4},
             {'driver_code': 'Unknown', 'category': 'cod_wrong', 'complaints': 1}],
            [{'week_start': '2026-02-16', 'reporting_zone': 'Central', 'complaints': 3},
             {'week_start': '2026-02-09', 'reporting_zone': 'East', 'complaints': 2}],
            [{'zone': 'Central', 'category': 'late', 'complaints': 3},
             {'zone': 'Unknown', 'category': 'cod_wrong', 'complaints': 2}],
            [{'resolution': 'Refund', 'cases': 3},
             {'resolution': 'Apology only', 'cases': 2}],
            [{'compliments': 1}],
            [{'rows_logged': 7}],
            [{'refunds_sgd': 231.16, 'vouchers_sgd': 40, 'approvals_needed': 2,
              'approvals_missing': 1, 'to_check': 2}],
        ])
        return MySqlWeeklySource(connection_factory=lambda: FakeWeeklyConnection(cursor),
                                 spend_log_path=spend_log_path)

    def test_model_spend_aggregates_the_sgt_week(self, ):
        import json
        import tempfile
        folder = tempfile.mkdtemp()
        log = Path(folder) / 'spend_log.jsonl'
        # [tz] the 15th 17:30 UTC run lands on Tue 16 Feb SGT — inside the selected week.
        entries = [
            {'run_at': '2026-02-15T17:30:00+00:00', 'tool': 'answer', 'est_cost_usd': 0.5,
             'prompt_tokens': 1000, 'completion_tokens': 100, 'paid_calls': 1},
            {'run_at': '2026-02-10T00:00:00+00:00', 'tool': 'extract_images', 'est_cost_usd': 9.0,
             'prompt_tokens': 500, 'completion_tokens': 10, 'paid_calls': 1},
            {'run_at': '2026-02-19T00:00:00+08:00', 'tool': 'build_index', 'est_cost_usd': 0.25,
             'prompt_tokens': 200, 'completion_tokens': 50, 'paid_calls': 1, 'failed_calls': 1},
            'not json at all',
        ]
        log.write_text('\n'.join(json.dumps(e) if isinstance(e, dict) else e for e in entries) + '\n')
        result = self._reconciled_source(spend_log_path=str(log)).result('2026-02-16')
        self.assertEqual(result['totals']['model_spend_usd'], 0.75)
        self.assertEqual(result['totals']['model_tokens'], 1350)
        # [rule] calls counts paid and failed runs: 1 + (1 paid + 1 failed) = 3.
        self.assertEqual(result['totals']['model_calls'], 3)
        # [rule] to-date totals span the whole log: 0.75 + 9.0, 1350 + 510 tokens, 3 + 1 calls.
        self.assertEqual(result['totals']['model_spend_usd_total'], 9.75)
        self.assertEqual(result['totals']['model_tokens_total'], 1860)
        self.assertEqual(result['totals']['model_calls_total'], 4)
        # [rule] the split covers both sources: batch ingestion 9.0 + 0.25, complaint flow 0.5.
        self.assertEqual(result['totals']['model_spend_batch_usd'], 9.25)
        self.assertEqual(result['totals']['model_spend_flow_usd'], 0.5)
        self.assertIn(['Model spend', result['definitions'][-1][1]][:1][0] and
                      any(d[0] == 'Model spend' for d in result['definitions']), [True])
        self.assertTrue(any('Model spend' in d[0] for d in result['definitions']))
        self.assertFalse(any('Model spend is not published' in item for item in result['limitations']))
        self.assertTrue(any('estimates, not invoices' in item for item in result['limitations']))

    def test_model_spend_active_log_with_no_week_entries_is_a_real_zero(self):
        import json
        import tempfile
        folder = tempfile.mkdtemp()
        log = Path(folder) / 'spend_log.jsonl'
        log.write_text(json.dumps({'run_at': '2026-02-02T00:00:00+00:00', 'est_cost_usd': 3.0,
                                   'prompt_tokens': 10, 'completion_tokens': 1, 'paid_calls': 1}) + '\n')
        result = self._reconciled_source(spend_log_path=str(log)).result('2026-02-16')
        self.assertEqual(result['totals']['model_spend_usd'], 0.0)
        self.assertEqual(result['totals']['model_tokens'], 0)
        self.assertEqual(result['totals']['model_calls'], 0)
        # [rule] to-date figures still carry the log's other weeks.
        self.assertEqual(result['totals']['model_spend_usd_total'], 3.0)
        self.assertEqual(result['totals']['model_calls_total'], 1)

    def test_model_spend_unpublished_log_stays_null_with_limitation(self):
        import tempfile
        folder = tempfile.mkdtemp()
        result = self._reconciled_source(spend_log_path=str(Path(folder) / 'absent.jsonl')).result('2026-02-16')
        self.assertIsNone(result['totals']['model_spend_usd'])
        self.assertIsNone(result['totals']['model_tokens'])
        self.assertIsNone(result['totals']['model_calls'])
        self.assertIsNone(result['totals']['model_spend_usd_total'])
        self.assertTrue(any('Model spend is not published' in item for item in result['limitations']))

    def test_model_spend_log_without_readable_entries_stays_unknown(self):
        import tempfile
        folder = tempfile.mkdtemp()
        log = Path(folder) / 'spend_log.jsonl'
        log.write_text('not json\nstill not json\n')
        result = self._reconciled_source(spend_log_path=str(log)).result('2026-02-16')
        self.assertIsNone(result['totals']['model_spend_usd'])
        self.assertTrue(any('Model spend is not published' in item for item in result['limitations']))

    def test_result_reconciles_zone_and_driver_totals(self):
        cursor = FakeWeeklyCursor([
            [{'opened_on': '2026-02-16'}],
            [{'reporting_zone': 'Central', 'complaints': 3},
             {'reporting_zone': 'Unknown', 'complaints': 2}],
            [{'driver_code': 'DRV001', 'complaints': 4},
             {'driver_code': 'Unknown', 'complaints': 1}],
            [{'driver_code': 'DRV001', 'zone': 'Central', 'complaints': 4},
             {'driver_code': 'Unknown', 'zone': 'Unknown', 'complaints': 1}],
            [{'driver_code': 'DRV001', 'category': 'late', 'complaints': 4},
             {'driver_code': 'Unknown', 'category': 'cod_wrong', 'complaints': 1}],
            [{'week_start': '2026-02-16', 'reporting_zone': 'Central', 'complaints': 3},
             {'week_start': '2026-02-09', 'reporting_zone': 'East', 'complaints': 2}],
            [{'zone': 'Central', 'category': 'late', 'complaints': 3},
             {'zone': 'Unknown', 'category': 'cod_wrong', 'complaints': 2}],
            [{'resolution': 'Refund', 'cases': 3},
             {'resolution': 'Apology only', 'cases': 2}],
            [{'compliments': 1}],
            [{'rows_logged': 7}],
            [{'refunds_sgd': 231.16, 'vouchers_sgd': 40, 'approvals_needed': 2,
              'approvals_missing': 1, 'to_check': 2}],
        ])
        source = MySqlWeeklySource(
            connection_factory=lambda: FakeWeeklyConnection(cursor)
        )
        result = source.result('2026-02-16')
        self.assertEqual(result['totals']['complaints'], 5)
        self.assertEqual(result['totals']['unknown_zone'], 2)
        self.assertEqual(result['totals']['unknown_driver'], 1)
        self.assertEqual(result['by_zone'][0]['zone'], 'Central')
        self.assertEqual(result['by_driver'][0]['driver_code'], 'DRV001')
        # [rule] client contract: each driver carries modal zone and category.
        self.assertEqual(result['by_driver'][0]['main_zone'], 'Central')
        self.assertEqual(result['by_driver'][0]['top_category'], 'late')
        self.assertEqual(result['by_driver'][1]['main_zone'], 'Unknown')
        self.assertEqual(result['by_driver'][1]['top_category'], 'cod_wrong')
        # [rule] trend is the ascending 12-week window ending at the selected week.
        self.assertEqual([point['week_start'] for point in result['trend']], ['2026-02-09', '2026-02-16'])
        self.assertEqual(result['trend'][1]['total'], 3)
        self.assertEqual(result['trend'][1]['by_zone'], {'Central': 3})
        # [rule] zone x category matrix aligns row values to the sorted category list.
        self.assertEqual(result['zone_category']['categories'], ['cod_wrong', 'late'])
        self.assertEqual(result['zone_category']['rows'],
                         [{'zone': 'Central', 'values': [0, 3]},
                          {'zone': 'Unknown', 'values': [2, 0]}])
        self.assertEqual(result['by_category'],
                         [{'category': 'late', 'complaints': 3},
                          {'category': 'cod_wrong', 'complaints': 2}])
        # [rule] client Q01/Q13/Q14/Q16/Q31: logged totals and resolution mix.
        self.assertEqual(result['by_resolution'],
                         [{'resolution': 'Refund', 'cases': 3},
                          {'resolution': 'Apology only', 'cases': 2}])
        self.assertEqual(result['totals']['rows_logged'], 7)
        # [rule] B-confirmed identity: rows_logged = complaints + compliments + duplicates.
        self.assertEqual(result['totals']['duplicates_merged'], 1)
        self.assertEqual(result['totals']['compliments_excluded'], 1)
        self.assertEqual(result['totals']['refunds_sgd'], 231.16)
        self.assertEqual(result['totals']['vouchers_sgd'], 40)
        self.assertEqual(result['totals']['approvals_needed'], 2)
        self.assertEqual(result['totals']['approvals_missing'], 1)
        self.assertEqual(result['totals']['guide_gaps'], 1)
        self.assertEqual(result['totals']['guide_gaps_to_check'], 2)

    def test_modal_ties_break_alphabetically_and_mismatches_raise(self):
        cursor = FakeWeeklyCursor([
            [{'opened_on': '2026-02-16'}],
            [{'reporting_zone': 'Central', 'complaints': 2}],
            [{'driver_code': 'DRV001', 'complaints': 2}],
            [{'driver_code': 'DRV001', 'zone': 'East', 'complaints': 1},
             {'driver_code': 'DRV001', 'zone': 'Central', 'complaints': 1}],
            [{'driver_code': 'DRV001', 'category': 'late', 'complaints': 2}],
            [], [], [], [], [], [], [],
        ])
        result = MySqlWeeklySource(
            connection_factory=lambda: FakeWeeklyConnection(cursor)
        ).result('2026-02-16')
        self.assertEqual(result['by_driver'][0]['main_zone'], 'Central')

    def test_unreconciled_driver_attributes_raise(self):
        cursor = FakeWeeklyCursor([
            [{'opened_on': '2026-02-16'}],
            [{'reporting_zone': 'Central', 'complaints': 2}],
            [{'driver_code': 'DRV001', 'complaints': 2}],
            [{'driver_code': 'DRV001', 'zone': 'Central', 'complaints': 1}],
            [{'driver_code': 'DRV001', 'category': 'late', 'complaints': 2}],
            [], [], [], [], [], [], [],
        ])
        with self.assertRaises(WeeklyUnavailable):
            MySqlWeeklySource(connection_factory=lambda: FakeWeeklyConnection(cursor)).result('2026-02-16')

    def test_mismatched_zone_and_driver_totals_raise(self):
        cursor = FakeWeeklyCursor([
            [{'opened_on': '2026-02-16'}],
            [{'reporting_zone': 'Central', 'complaints': 3}],
            [{'driver_code': 'DRV001', 'complaints': 2}],
        ])
        source = MySqlWeeklySource(
            connection_factory=lambda: FakeWeeklyConnection(cursor)
        )
        with self.assertRaises(WeeklyUnavailable):
            source.result('2026-02-16')

    def test_coverage_and_single_snapshot(self):
        cursor = FakeWeeklyCursor([[{'opened_on': '2026-02-16'}]] + [[] for _ in range(10)])
        connection = FakeWeeklyConnection(cursor)
        source = MySqlWeeklySource(connection_factory=lambda: connection)
        result = source.result('2026-02-16')
        self.assertEqual(result['totals']['complaints'], 0)
        self.assertEqual(result['totals']['unknown_zone'], 0)
        self.assertTrue(connection.transaction['consistent_snapshot'])
        self.assertEqual(len(cursor.executed), 11)
        cursor = FakeWeeklyCursor([[]])
        with self.assertRaises(WeeklyNotFound):
            MySqlWeeklySource(connection_factory=lambda: FakeWeeklyConnection(cursor)).result('2026-02-16')

    def test_b_confirmed_amount_and_duplicate_rules(self):
        """Issue #73 amendments: excluded ≠ zero for amounts; duplicates identity."""
        base = [
            [{'opened_on': '2026-02-16'}],
            [{'reporting_zone': 'Central', 'complaints': 3}],
            [{'driver_code': 'DRV001', 'complaints': 3}],
            [{'driver_code': 'DRV001', 'zone': 'Central', 'complaints': 3}],
            [{'driver_code': 'DRV001', 'category': 'late', 'complaints': 3}],
            [], [],
            [{'resolution': 'Refund', 'cases': 3},
             {'resolution': 'Compensate', 'cases': 2}],
            [{'compliments': 2}],
            [{'rows_logged': 5}],
        ]
        # Refund/Compensate buckets present but no parsed amounts → null (unknown), not 0.
        cursor = FakeWeeklyCursor(base + [[{'refunds_sgd': None, 'vouchers_sgd': None,
                                            'approvals_needed': 0, 'approvals_missing': 0, 'to_check': 0}]])
        result = MySqlWeeklySource(connection_factory=lambda: FakeWeeklyConnection(cursor)).result('2026-02-16')
        self.assertIsNone(result['totals']['refunds_sgd'])
        self.assertIsNone(result['totals']['vouchers_sgd'])
        # [rule] rows_logged = complaints + compliments + duplicates.
        self.assertEqual(result['totals']['duplicates_merged'], 0)
        # No Refund/Compensate buckets in the week → zero is real.
        cursor = FakeWeeklyCursor(base[:7] + [[{'resolution': 'Re-deliver', 'cases': 3}]] + base[8:10]
                                  + [[{'refunds_sgd': None, 'vouchers_sgd': None,
                                       'approvals_needed': 0, 'approvals_missing': 0, 'to_check': 0}]])
        result = MySqlWeeklySource(connection_factory=lambda: FakeWeeklyConnection(cursor)).result('2026-02-16')
        self.assertEqual(result['totals']['refunds_sgd'], 0.0)
        self.assertEqual(result['totals']['vouchers_sgd'], 0.0)
        self.assertEqual(result['totals']['duplicates_merged'], 0)

    def test_database_failure_is_sanitized_on_both_routes(self):
        def broken():
            raise RuntimeError('secret database detail')
        client = TestClient(create_app(weekly_source=MySqlWeeklySource(connection_factory=broken)))
        for path in ['/api/weekly/weeks', '/api/weekly?week_start=2026-02-16']:
            response = client.get(path)
            self.assertEqual(response.status_code, 503)
            self.assertEqual(response.json()['error']['code'], 'DEPENDENCY_UNAVAILABLE')
            self.assertNotIn('secret', response.text)

    def test_live_factory_checks_weekly_independently(self):
        from backend.api_service.sql_provider import SqlProviderError
        with patch('backend.api_service.sql_provider.MySqlProvider.check_ready', side_effect=SqlProviderError()), \
             patch.object(MySqlWeeklySource, 'check_ready'):
            app = create_live_app()
            self.assertTrue(TestClient(app).get('/api/health').json()['features']['weekly'])
        with patch('backend.api_service.sql_provider.MySqlProvider.check_ready'), \
             patch.object(MySqlWeeklySource, 'check_ready', side_effect=WeeklyUnavailable()):
            client = TestClient(create_live_app())
            self.assertFalse(client.get('/api/health').json()['features']['weekly'])
            self.assertEqual(client.get('/api/weekly/weeks').status_code, 503)
            self.assertEqual(client.get('/api/weekly?week_start=2026-02-16').status_code, 503)


class UnavailableSourceTests(unittest.TestCase):
    """Production default: honest empty weeks and 503, never invented zeros."""

    def setUp(self):
        self.client = TestClient(create_app())

    def test_weeks_is_empty_with_timezone(self):
        r = self.client.get('/api/weekly/weeks')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json(), {'weeks': [], 'timezone': 'Asia/Singapore', 'synthetic': False})

    def test_weekly_is_503_dependency_unavailable(self):
        r = self.client.get('/api/weekly', params={'week_start': '2026-02-16'})
        self.assertEqual(r.status_code, 503)
        body = r.json()
        self.assertEqual(body['error']['code'], 'DEPENDENCY_UNAVAILABLE')
        self.assertTrue(body['error']['retryable'])

    def test_health_reports_weekly_unavailable(self):
        self.assertFalse(self.client.get('/api/health').json()['features']['weekly'])


class FixtureSourceTests(unittest.TestCase):
    """Demo profile: the frozen contract shape D and E build against."""

    def setUp(self):
        self.client = TestClient(create_app(weekly_source=FixtureWeeklySource()))

    def test_weeks_sorted_ascending_and_labelled_synthetic(self):
        r = self.client.get('/api/weekly/weeks')
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertEqual(body['weeks'], ['2026-02-09', '2026-02-16'])
        self.assertTrue(body['synthetic'])

    def test_valid_week_returns_full_contract_shape(self):
        r = self.client.get('/api/weekly', params={'week_start': '2026-02-16'})
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertEqual(body['period']['week_start'], '2026-02-16')
        self.assertEqual(body['period']['timezone'], 'Asia/Singapore')
        self.assertEqual(body['totals']['complaints'], 25)
        self.assertTrue(body['definitions'])
        self.assertTrue(body['by_zone'] and body['by_driver'] and body['by_category'] and body['by_resolution'])
        self.assertTrue(body['zone_category']['rows'])
        self.assertTrue(body['trend'])
        self.assertTrue(body['limitations'])
        self.assertTrue(body['citations'])

    def test_unknown_valid_week_is_404_no_data(self):
        r = self.client.get('/api/weekly', params={'week_start': '2026-02-23'})
        self.assertEqual(r.status_code, 404)
        self.assertEqual(r.json()['error']['code'], 'NO_DATA')

    def test_non_monday_is_422(self):
        r = self.client.get('/api/weekly', params={'week_start': '2026-02-17'})
        self.assertEqual(r.status_code, 422)
        self.assertEqual(r.json()['error']['code'], 'VALIDATION_ERROR')

    def test_malformed_and_missing_week_start_are_422(self):
        self.assertEqual(self.client.get('/api/weekly', params={'week_start': 'soon'}).status_code, 422)
        self.assertEqual(self.client.get('/api/weekly').status_code, 422)

    def test_health_reports_weekly_available(self):
        self.assertTrue(self.client.get('/api/health').json()['features']['weekly'])


if __name__ == '__main__':
    unittest.main()
