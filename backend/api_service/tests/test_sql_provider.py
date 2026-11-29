"""Unit tests for the TOOL-05 MySQL provider (fake connection, no live DB)."""
import unittest
import os
from datetime import date, datetime
from unittest.mock import MagicMock, patch

from backend.api_service.sql_provider import MySqlProvider, SqlProviderError, _config, readiness_issue


class ConfigurationTests(unittest.TestCase):
    def test_project_dotenv_and_environment_precedence(self):
        with patch.dict(os.environ, {}, clear=True), patch(
                'backend.api_service.sql_provider.read_dotenv',
                return_value={'CAPSTONE_DB_USER': 'local_user',
                              'CAPSTONE_DB_PASSWORD': 'private-file-value',
                              'CAPSTONE_DB_PORT': '3307'}) as read:
            config = _config()
            self.assertEqual(config['user'], 'local_user')
            self.assertEqual(config['password'], 'private-file-value')
            self.assertEqual(config['port'], 3307)
            self.assertEqual(config['database'], 'merlion_express')
            self.assertEqual(read.call_args.args[0].name, '.env')
            with patch.dict(os.environ, {'CAPSTONE_DB_PASSWORD': ''}):
                self.assertEqual(_config()['password'], '')

    def test_readiness_diagnosis_never_exposes_driver_messages(self):
        for code, expected in [(1045, 'authentication failed'),
                               (1049, 'database missing'),
                               (1146, 'source table missing'),
                               (9999, 'Seeded orders are unavailable')]:
            with self.subTest(code=code):
                driver = RuntimeError('private-host private-user private-password')
                driver.errno = code
                wrapped = SqlProviderError('private wrapper')
                wrapped.__cause__ = driver
                message = readiness_issue(wrapped)
                self.assertIn(expected, message)
                self.assertNotIn('private', message)

    def test_live_factory_logs_safe_authentication_diagnosis(self):
        from backend.api_service.app import create_live_app
        driver = RuntimeError('private connection details')
        driver.errno = 1045
        failure = SqlProviderError('private wrapper')
        failure.__cause__ = driver
        with patch.object(MySqlProvider, 'check_ready', side_effect=failure), \
             patch('backend.api_service.weekly.MySqlWeeklySource.check_ready'), \
             patch('backend.api_service.app.create_app') as create, \
             self.assertLogs('merlion.api', level='WARNING') as logs:
            create_live_app()
        self.assertFalse(create.call_args.kwargs['provider'].available)
        self.assertIn('authentication failed', logs.output[0])
        self.assertNotIn('private', logs.output[0])


class FakeCursor:
    """Scripted cursor: executes recorded SQL, returns queued result sets."""

    def __init__(self, results):
        self.results = list(results)
        self.executed = []

    def execute(self, sql, params=()):
        self.executed.append((sql, params))
        sql_head = ' '.join(sql.split())[:40]
        if sql_head.startswith('SELECT COUNT'):
            self._current = self.results.pop(0)
        else:
            self._current = self.results.pop(0)

    def fetchone(self):
        return self._current

    def fetchall(self):
        return self._current

    def close(self):
        pass


def provider_with(results, today=date(2026, 11, 17)):
    cursor = FakeCursor(results)
    connection = MagicMock()
    connection.cursor.return_value = cursor
    return MySqlProvider(connection_factory=lambda: connection, today=lambda: today), cursor


ORDER_ROW = ('v1', 20095, date(2026, 1, 10), date(2026, 1, 12), 'DELIVERED', 'Synthetic Person', '012345', '123 Bedok North Avenue 1')


class ReadinessTests(unittest.TestCase):
    def test_seeded_orders_are_read_only(self):
        provider, cursor = provider_with([(1, '123'), ORDER_ROW])
        provider.check_ready()
        self.assertEqual(len(cursor.executed), 2)
        self.assertTrue(all(sql.startswith('SELECT ') for sql, _ in cursor.executed))
        self.assertIn('customer_name', cursor.executed[1][0])
        self.assertIn('postal_code', cursor.executed[1][0])

    def test_empty_or_invalid_orders_are_unavailable(self):
        for results in [[(0, '0'), None], [None]]:
            with self.subTest(results=results):
                provider, _ = provider_with(results)
                with self.assertRaises(SqlProviderError):
                    provider.check_ready()

    def test_connection_failure_is_unavailable(self):
        def broken():
            raise RuntimeError('private database details')
        with self.assertRaisesRegex(SqlProviderError, '^seeded orders are unavailable$'):
            MySqlProvider(connection_factory=broken).check_ready()


class ResolveTests(unittest.TestCase):
    def test_found_returns_contract_shape(self):
        provider, cursor = provider_with([(250, '12345'), [ORDER_ROW]])
        result = provider.resolve('Problem with order 20095')
        self.assertEqual(result['status'], 'found')
        self.assertRegex(result['source_version'], r'^orders-[0-9a-f]{16}$')
        self.assertEqual(result['received_date'], '2026-11-17')
        candidate = result['candidates'][0]
        self.assertEqual(candidate['system_version'], 'v1')
        self.assertEqual(candidate['order_id'], 20095)
        self.assertEqual(candidate['created'], '2026-01-10')
        self.assertEqual(candidate['promised_date'], '2026-01-12')
        self.assertEqual(candidate['status'], 'DELIVERED')
        self.assertEqual(candidate['citation']['record_key'], {'system_version': 'v1', 'order_id': 20095})
        self.assertEqual(candidate['citation']['type'], 'sql')
        self.assertEqual(candidate['citation']['ref'], 'merlion_express.orders')
        # The address stays in SQL; only its reviewed zone leaves the provider.
        sql = ' '.join(cursor.executed[1][0].split()).lower()
        self.assertEqual(candidate['customer'], 'Synthetic Person')
        self.assertEqual(candidate['postal_code'], '012345')
        self.assertNotIn('phone', sql)
        self.assertIn('delivery_address', sql)
        self.assertEqual(candidate['zone'], 'East')
        self.assertNotIn('123 Bedok', str(candidate))

    def test_v1_v2_candidates_map_their_own_address_and_postal_sector(self):
        from backend.api_service.service import validate_source
        rows = [ORDER_ROW, ('v2', 20095, date(2026, 2, 1), None,
                            'OPEN', 'Another Person', '654321', '45 Sengkang East Road')]
        provider, cursor = provider_with([(250, '12345'), rows])
        raw = provider.resolve('order 20095')
        _, _, candidates, citations = validate_source(raw)
        self.assertEqual([(c.system_version, c.zone, c.postal_code) for c in candidates],
                         [('v1', 'East', '01****'), ('v2', 'North-East', '65****')])
        self.assertEqual([c.record_key['system_version'] for c in citations], ['v1', 'v2'])
        self.assertEqual(len(cursor.executed), 2)
        self.assertNotIn('Sengkang East Road', str(raw))
        self.assertNotIn('Bedok North', str(raw))

    def test_explicit_hint_restricts_system_version(self):
        provider, cursor = provider_with([(250, '12345'), []])
        provider.resolve('Order V1-20095 arrived late')
        sql, params = cursor.executed[1]
        self.assertIn('system_version IN', sql)
        self.assertIn('customer_name, postal_code', sql)
        self.assertEqual(params, (20095, 'v1'))
        # Placeholder count must match the parameter count for the real driver.
        self.assertEqual(sql.count('%s'), len(params))

    def test_not_found_is_empty_success(self):
        provider, _ = provider_with([(250, '12345'), []])
        result = provider.resolve('order 20095')
        self.assertEqual(result['status'], 'not_found')
        self.assertEqual(result['candidates'], [])

    def test_both_systems_when_unqualified(self):
        provider, cursor = provider_with([(250, '12345'), []])
        provider.resolve('order 20095')
        sql, params = cursor.executed[1]
        self.assertNotIn('system_version IN', sql)
        self.assertIn('customer_name, postal_code', sql)
        self.assertEqual(params, (20095,))

    def test_duplicate_identity_is_a_data_defect(self):
        provider, _ = provider_with([(250, '12345'),
                                     [ORDER_ROW, (ORDER_ROW[0], 20095, ORDER_ROW[2], None, 'OPEN', None, None, None)]])
        with self.assertRaises(SqlProviderError):
            provider.resolve('order 20095')

    def test_database_failure_raises(self):
        def broken():
            raise ConnectionError('down')
        p = MySqlProvider(connection_factory=broken)
        with self.assertRaises(SqlProviderError):
            p.resolve('order 20095')

    def test_candidate_limit_is_enforced(self):
        rows = [(f'v{1 + i % 2}', i, date(2026, 1, 1), None, 'OPEN', None, None, None) for i in range(51)]
        provider, _ = provider_with([(250, '12345'), rows])
        with self.assertRaises(SqlProviderError):
            provider.resolve('order 20095')

    def test_result_passes_api_validate_source(self):
        """The whole point: the provider shape must survive the API's strict checks."""
        from backend.api_service.service import validate_source
        provider, _ = provider_with([(250, '12345'), [ORDER_ROW]])
        raw = provider.resolve('order V1-20095')
        batch, received, candidates, citations = validate_source(raw)
        self.assertEqual(batch, raw['source_version'])
        self.assertEqual(received, '2026-11-17')
        self.assertEqual(len(candidates), 1)
        self.assertEqual(candidates[0].status, 'DELIVERED')
        self.assertEqual(candidates[0].citations, [1])
        self.assertEqual(candidates[0].promised_date, '2026-01-12')

    def test_invalid_or_missing_personal_values_are_withheld(self):
        for name, postal in [(None, None), (' ', '12345'), ('Person', '１２３４５６')]:
            with self.subTest(name=name, postal=postal):
                row = (*ORDER_ROW[:5], name, postal, None)
                provider, _ = provider_with([(1, '123'), [row]])
                candidate = provider.resolve('order V1-20095')['candidates'][0]
                self.assertIsNone(candidate['postal_code'])
                self.assertEqual(candidate['customer'], name if name and name.strip() else None)

    def test_null_promised_date(self):
        provider, _ = provider_with([(1, '123'), [('v1', 20095, date(2026, 1, 10), None, 'OPEN', None, None, None)]])
        self.assertIsNone(provider.resolve('order V1-20095')['candidates'][0]['promised_date'])


class DeliveryHistoryTests(unittest.TestCase):
    def test_delivery_and_driver_citations(self):
        provider, cursor = provider_with([
            (
                datetime(2026, 3, 3, 16, 16),
                'DELIVERED',
                1,
                'left outside',
                6,
            ),
            ('DRV006',),
        ])
        result = provider.delivery_history('v1', 20095)

        self.assertEqual(result['status'], 'found')
        self.assertEqual(result['delivery']['outcome'], 'DELIVERED')
        self.assertEqual(result['delivery']['remarks'], 'left outside')
        self.assertEqual(result['driver']['driver_code'], 'DRV006')
        self.assertEqual(
            [citation['source_id'] for citation in result['citations']],
            ['sql:deliveries', 'sql:drivers'],
        )
        self.assertEqual(
            result['citations'][0]['record_key'],
            {'system_version': 'v1', 'order_id': 20095},
        )

    def test_missing_delivery_is_explicit(self):
        provider, _ = provider_with([None])
        result = provider.delivery_history('v2', 20095)

        self.assertEqual(result['status'], 'not_found')
        self.assertIsNone(result['delivery'])
        self.assertIsNone(result['driver'])
        self.assertEqual(result['citations'], [])

    def test_invalid_identity_is_rejected(self):
        provider, _ = provider_with([])
        with self.assertRaises(SqlProviderError):
            provider.delivery_history('v3', 20095)

    def test_missing_driver_code_is_explicit(self):
        provider, cursor = provider_with([
            (
                datetime(2026, 3, 3, 16, 16),
                'DELIVERED',
                1,
                'left outside',
                999,
            ),
            None,
        ])
        result = provider.delivery_history('v1', 20095)

        self.assertEqual(result['status'], 'found')
        self.assertEqual(result['driver']['driver_id'], 999)
        self.assertIsNone(result['driver']['driver_code'])
        self.assertEqual(
            [citation['source_id'] for citation in result['citations']],
            ['sql:deliveries'],
        )


class OrderEvidenceTests(unittest.TestCase):
    def test_v1_order_evidence_includes_zone_and_driver(self):
        provider, _ = provider_with([
            (
                'Blk 580 Geylang St 21 #12-691 Singapore 459216',
                '459216',
                datetime(2025, 10, 2, 16, 16, 13),
                6,
                'DRV006',
            ),
        ])
        result = provider.order_evidence('v1', 20095)

        self.assertEqual(result['status'], 'found')
        self.assertEqual(result['zone'], 'Central')
        self.assertEqual(result['zone_status'], 'resolved_address_town')
        self.assertEqual(result['driver_code'], 'DRV006')
        self.assertEqual(
            [citation['source_id'] for citation in result['citations']],
            ['sql:orders', 'sql:deliveries', 'sql:drivers'],
        )


class RevalidateTests(unittest.TestCase):
    def test_revalidate_echoes_saved_context(self):
        provider, cursor = provider_with([(250, '12345'), [ORDER_ROW]])
        result = provider.revalidate('orders-abc', '2026-03-01',
                                     {'system_version': 'v1', 'order_id': 20095})
        self.assertEqual(result['status'], 'found')
        self.assertEqual(result['received_date'], '2026-03-01')
        self.assertNotEqual(result['source_version'], '')  # fresh fingerprint
        sql, params = cursor.executed[1]
        self.assertEqual(params, (20095, 'v1'))

    def test_revalidate_rejects_bad_identity(self):
        provider, _ = provider_with([(250, '12345'), []])
        with self.assertRaises(SqlProviderError):
            provider.revalidate('orders-abc', '2026-03-01', {'order_id': 'x'})


def case_row(customer):
    import json
    return (json.dumps({'Customer': {'type': 'str', 'value': customer},
                        'Order Ref': {'type': 'str', 'value': '24709'}}),)


class CaseCustomerTests(unittest.TestCase):
    def test_distinct_complaint_record_customers(self):
        provider, cursor = provider_with([[case_row('Sim Yi Xuan'), case_row('Sim Yi Xuan')]])
        result = provider.case_customer(24709)
        self.assertEqual(result, {'status': 'found', 'customers': ['Sim Yi Xuan']})
        sql, params = cursor.executed[0]
        self.assertTrue(sql.startswith('SELECT '))
        self.assertEqual(params, ('24709',))

    def test_no_logged_complaint_is_explicit(self):
        provider, _ = provider_with([[]])
        self.assertEqual(provider.case_customer(24709), {'status': 'not_found', 'customers': []})

    def test_broken_json_rows_are_skipped(self):
        provider, _ = provider_with([['not json', case_row('Sim Yi Xuan')]])
        self.assertEqual(provider.case_customer(24709), {'status': 'found', 'customers': ['Sim Yi Xuan']})

    def test_invalid_identity_is_rejected(self):
        provider, _ = provider_with([])
        for number in [0, -1, '24709']:
            with self.subTest(number=number):
                with self.assertRaises(SqlProviderError):
                    provider.case_customer(number)


class CaseResolutionTests(unittest.TestCase):
    def test_logged_cases_with_resolution(self):
        import json
        row = (json.dumps({'Case No': {'type': 'str', 'value': 'CS-2606-0467'},
                           'Category': {'type': 'str', 'value': 'Wrong addr'},
                           'Resolution': {'type': 'str', 'value': 'Re-deliver'},
                           'Date Opened': {'type': 'datetime', 'value': '2026-06-19T00:00:00'},
                           'Order Ref': {'type': 'str', 'value': '22574'}}),)
        provider, cursor = provider_with([[row]])
        result = provider.case_resolution(22574)
        self.assertEqual(result['status'], 'found')
        case = result['cases'][0]
        self.assertEqual(case['case_no'], 'CS-2606-0467')
        self.assertEqual(case['resolution'], 'Re-deliver')
        self.assertEqual(case['opened_on'], '2026-06-19')
        self.assertEqual(case['citation']['source_id'], 'sql:raw_case_log')
        self.assertEqual(case['citation']['locator'], 'case:CS-2606-0467')
        sql, params = cursor.executed[0]
        self.assertEqual(params, ('22574',))

    def test_no_logged_cases_is_explicit(self):
        provider, _ = provider_with([[]])
        self.assertEqual(provider.case_resolution(22574), {'status': 'not_found', 'cases': []})

    def test_rows_without_resolution_are_skipped(self):
        import json
        row = (json.dumps({'Case No': {'type': 'str', 'value': 'CS-1'},
                           'Resolution': {'type': 'null', 'value': None},
                           'Customer': {'type': 'str', 'value': 'Private Name'}}),)
        provider, _ = provider_with([[row]])
        self.assertEqual(provider.case_resolution(22574), {'status': 'not_found', 'cases': []})

    def test_invalid_identity_is_rejected(self):
        provider, _ = provider_with([])
        for number in [0, '22574']:
            with self.subTest(number=number):
                with self.assertRaises(SqlProviderError):
                    provider.case_resolution(number)


class CorporateHistoryTests(unittest.TestCase):
    def test_count_and_citation(self):
        provider, cursor = provider_with([(3,)])
        result = provider.corporate_history('merl-c-0042', '2026-03')
        self.assertEqual(result['status'], 'found')
        self.assertEqual(result['count'], 3)
        self.assertEqual(result['account'], 'MERL-C-0042')
        citation = result['citation']
        self.assertEqual(citation['source_id'], 'sql:clean_cases')
        self.assertEqual(citation['locator'], 'corporate:MERL-C-0042:2026-03')
        sql, params = cursor.executed[0]
        self.assertTrue(' '.join(sql.split()).startswith('SELECT COUNT(*)'))
        self.assertEqual(params[2], 'MERL-C-0042')

    def test_zero_complaints_have_no_citation(self):
        provider, _ = provider_with([(0,)])
        result = provider.corporate_history('MERL-C-0042', '2026-03')
        self.assertEqual(result['status'], 'not_found')
        self.assertNotIn('citation', result)

    def test_invalid_requests_are_rejected(self):
        provider, _ = provider_with([])
        for account, month in [('nope', '2026-03'), ('MERL-C-0042', '2026-13'), ('MERL-C-0042', 'x')]:
            with self.subTest(account=account, month=month):
                with self.assertRaises(SqlProviderError):
                    provider.corporate_history(account, month)


if __name__ == '__main__':
    unittest.main()
