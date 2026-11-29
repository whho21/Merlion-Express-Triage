"""Issue #46: conflicts shown when sources disagree, and the Wrong-address resolution."""
import json
from datetime import date

from fastapi.testclient import TestClient

from backend.api_service.app import create_app
from backend.api_service.claims import (ORDER_AGE_TOLERANCE_DAYS, age_disagrees, claimed_order_date,
                                        display_status, safe_claims)
from backend.api_service.tests.test_api import Provider


DEMO_EMAIL = ("From: lee.pei.shan@hotmail.com\nTo: support@merlionexpress.sg\n"
              "Date: Fri, 19 Jun 2026 12:13:00 +0800\nSubject: Wrong address delivered\n\n"
              "You delivered my parcel to the wrong block!! I stay blk 357 but the POD photo shows blk 779. "
              "Order 22574. Please retrieve ASAP.\n")

TRANSIT_EMAIL = ("From: loh.zhi.hao@gmail.com\nTo: support@merlionexpress.sg\n"
                 "Date: Sun, 21 Jun 2026 13:59:00 +0800\nSubject: Where is my parcel?!\n\n"
                 "I ordered 7 days ago and tracking still say IN_TRANSIT. Order number 30561. "
                 "This is ridiculous, my daughter birthday present inside. Call me at 96323710.\n")


def test_safe_claims_keep_only_structured_values():
    claims, locators = safe_claims(DEMO_EMAIL)
    assert claims == {'stay_block': '357', 'pod_block': '779'}
    assert set(locators) == {'stay_block', 'pod_block'}
    claims, locators = safe_claims(TRANSIT_EMAIL)
    assert claims == {'days_ago': 7, 'status_claimed': 'IN_TRANSIT'}
    assert '96323710' not in json.dumps([claims, locators])
    assert safe_claims('no claims here') == ({}, {})


def test_claim_date_helpers():
    assert claimed_order_date(7, date(2026, 6, 21)) == date(2026, 6, 14)
    assert claimed_order_date('7', date(2026, 6, 21)) is None
    assert claimed_order_date(-1, date(2026, 6, 21)) is None
    assert display_status('IN_TRANSIT') == 'still in transit'
    assert display_status('UNKNOWN') == 'unknown'
    near = date(2026, 6, 21)
    assert not age_disagrees(date(2026, 6, 18), near, ORDER_AGE_TOLERANCE_DAYS)  # implied == created
    assert age_disagrees(date(2026, 5, 25), near, 7)


def order22574():
    return {'system_version': 'v1', 'order_id': 22574, 'created': '2025-10-27', 'promised_date': '2025-10-28',
            'customer': 'Public Order Customer', 'postal_code': '501969', 'status': 'DELIVERED',
            'citation': {'type': 'sql', 'source_id': 'sql:orders', 'ref': 'orders', 'locator': 'order:row',
                         'record_key': {'system_version': 'v1', 'order_id': 22574}}}


def order30561(created='2026-05-25'):
    return {'system_version': 'v2', 'order_id': 30561, 'created': created, 'promised_date': '2026-05-28',
            'customer': 'Public Order Customer', 'postal_code': '123456', 'status': 'DELIVERED',
            'citation': {'type': 'sql', 'source_id': 'sql:orders', 'ref': 'orders', 'locator': 'order:row',
                         'record_key': {'system_version': 'v2', 'order_id': 30561}}}


class WrongAddressProvider(Provider):
    def resolve(self, text):
        self.calls += 1
        return {'status': 'found', 'source_version': self.version, 'received_date': '2026-11-20',
                'candidates': [order22574()]}

    def case_resolution(self, number):
        self.case_calls = getattr(self, 'case_calls', 0) + 1
        assert number == 22574
        return {'status': 'found', 'cases': [{'case_no': 'CS-2606-0467', 'category': 'Wrong addr',
                 'resolution': 'Re-deliver', 'opened_on': '2026-06-19',
                 'citation': {'type': 'sql', 'source_id': 'sql:raw_case_log', 'ref': 'merlion_express.raw_case_log',
                              'locator': 'case:CS-2606-0467', 'record_key': {'case_no': 'CS-2606-0467'}}}]}


def test_demo_email_warns_and_recommends_reject(tmp_path):
    provider = WrongAddressProvider()
    with TestClient(create_app(provider, str(tmp_path / 's.db'))) as client:
        result = client.post('/api/complaints', json={'email_text': DEMO_EMAIL}).json()
        fields = [c['field'] for c in result['conflicts']]
        assert fields == ['block', 'cash on delivery', 'resolution']
        block = result['conflicts'][0]
        assert [v['value'] for v in block['values']] == ['357', '779', '751', '751']
        assert 'we trust our records' in block['note']
        cash = result['conflicts'][1]
        assert [v['value'] for v in cash['values']] == ['$12.57', 'no cash shown']
        resolution = result['conflicts'][2]
        assert [v['value'] for v in resolution['values']] == ['Reject (the POD matches the order)', 'Re-deliver']
        assert 'Client case log CS-2606-0467' in resolution['values'][1]['source']
        recommendation = result['recommendation']
        assert recommendation['action'] == 'Reject'
        assert recommendation['approval_required'] is False
        assert result['abstention'] is None
        # Every conflict value cites a numbered citation, and no case-log personal data is exposed.
        numbers = {c['n'] for c in result['citations']}
        assert all(v['citation'] in numbers for c in result['conflicts'] for v in c['values'])
        assert 'Wong Zhi Hao' not in json.dumps(result['conflicts'])
        # The case log was consulted once and the session keeps everything.
        assert provider.case_calls == 1
        recovered = client.get('/api/sessions/' + result['session_id']).json()
        assert recovered['conflicts'] == result['conflicts']
        assert recovered['recommendation'] == recommendation


class SilentCaseLog(WrongAddressProvider):
    def case_resolution(self, number):
        raise AssertionError('case log must not be consulted without a recommendation')


def test_pod_and_order_disagree_gives_no_recommendation(tmp_path):
    class Evidence:
        def gather(self, identity, category=None, start_n=1, claims=None, claim_locators=None):
            card = {'key': 'pod', 'title': 'POD', 'status': 'partial', 'summary': 'Checked.', 'facts': [],
                    'citations': [start_n], '_pod_checks': {'order': True, 'block': False}}
            guide = {'key': 'policy', 'title': 'Resolution Guide', 'status': 'found', 'summary': 'Rule.',
                     'facts': [], 'citations': [start_n + 1]}
            cite = lambda n: {'n': n, 'source_id': f'src:{n}', 'type': 'image', 'ref': 'data/x.jpg',
                              'locator': 'row:1', 'record_key': None}
            return {'evidence': [card, guide], 'citations': [cite(start_n), cite(start_n + 1)],
                    'limitations': [], 'conflicts': [], 'source_versions': {}}
    with TestClient(create_app(SilentCaseLog(), str(tmp_path / 's.db'), evidence_service=Evidence())) as client:
        result = client.post('/api/complaints', json={'email_text': DEMO_EMAIL}).json()
        assert result['recommendation'] is None
        assert result['abstention']['reason'] == 'The available records do not establish a supported resolution.'


def test_no_guide_rule_gives_no_recommendation(tmp_path):
    class Evidence:
        def gather(self, identity, category=None, start_n=1, claims=None, claim_locators=None):
            card = {'key': 'pod', 'title': 'POD', 'status': 'found', 'summary': 'Checked.', 'facts': [],
                    'citations': [start_n], '_pod_checks': {'order': True, 'block': True}}
            return {'evidence': [card], 'citations': [], 'limitations': [], 'conflicts': [], 'source_versions': {}}
    with TestClient(create_app(WrongAddressProvider(), str(tmp_path / 's.db'), evidence_service=Evidence())) as client:
        result = client.post('/api/complaints', json={'email_text': DEMO_EMAIL}).json()
        assert result['recommendation'] is None


class TransitProvider(Provider):
    def resolve(self, text):
        self.calls += 1
        return {'status': 'found', 'source_version': self.version, 'received_date': '2026-11-20',
                'candidates': [order30561()]}

    def delivery_history(self, version, number):
        return {'status': 'found', 'delivery': {'delivered_time': '2026-05-30T14:10:00',
                'outcome': 'DELIVERED', 'was_late': True}, 'citations': [
                {'source_id': 'sql:deliveries', 'type': 'sql', 'ref': 'merlion_express.deliveries',
                 'locator': 'system_version/order_id/latest', 'record_key': {'system_version': version, 'order_id': number}}]}


def test_status_and_age_claims_warn_against_records(tmp_path):
    with TestClient(create_app(TransitProvider(), str(tmp_path / 's.db'))) as client:
        result = client.post('/api/complaints', json={'email_text': TRANSIT_EMAIL}).json()
        fields = [c['field'] for c in result['conflicts']]
        assert fields == ['delivery status', 'order date']
        status = result['conflicts'][0]
        assert status['values'][0]['value'] == 'still in transit'
        assert 'delivered on 2026-05-30' in status['values'][1]['value']
        age = result['conflicts'][1]
        assert 'around 2026-06-14' in age['values'][0]['value']
        assert age['values'][1]['value'] == '2026-05-25'
        assert result['recommendation'] is None
        numbers = {c['n'] for c in result['citations']}
        assert all(v['citation'] in numbers for c in result['conflicts'] for v in c['values'])
        assert '96323710' not in json.dumps(result['conflicts'])


def test_matching_age_and_status_give_no_warning(tmp_path):
    class MatchingProvider(TransitProvider):
        def resolve(self, text):
            data = super().resolve(text)
            data['candidates'][0]['created'] = '2026-06-14'  # exactly the claimed date
            return data
    with TestClient(create_app(MatchingProvider(), str(tmp_path / 's.db'))) as client:
        result = client.post('/api/complaints', json={'email_text': TRANSIT_EMAIL}).json()
        fields = [c['field'] for c in result['conflicts']]
        assert fields == ['delivery status']
        assert all(c['field'] != 'order date' for c in result['conflicts'])
