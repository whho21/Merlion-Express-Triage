from fastapi.testclient import TestClient

from backend.api_service.app import create_app
from backend.api_service.corporate import (ESCALATION_THRESHOLD, account_in, apply_escalation,
                                           month_of, valid_history)
from backend.api_service.tests.test_api import Provider


ORDER = {'system_version': 'v1', 'order_id': 24709}


def sql_citation():
    return {'type': 'sql', 'source_id': 'sql:clean_cases', 'ref': 'merlion_express.clean_cases',
            'locator': 'corporate:MERL-C-0042:2026-03',
            'record_key': {'account': 'MERL-C-0042', 'month': '2026-03'}}


def candidate(customer):
    return {**ORDER, 'created': '2025-11-20', 'customer': customer, 'postal_code': '582247',
            'citation': {'type': 'sql', 'source_id': 'sql:orders', 'ref': 'orders',
                         'locator': 'order:row', 'record_key': dict(ORDER)}}


class SingleOrderProvider(Provider):
    def __init__(self, order_customer='Sim Yi Xuan', case_customers=('Sim Yi Xuan',)):
        super().__init__()
        self.order_customer = order_customer
        self.case_customers = list(case_customers)

    def resolve(self, text):
        self.calls += 1
        return {'status': 'found', 'source_version': self.version, 'received_date': '2026-11-20',
                'candidates': [candidate(self.order_customer)]}

    def case_customer(self, number):
        return {'status': 'found' if self.case_customers else 'not_found', 'customers': self.case_customers}


class CorporateProvider(SingleOrderProvider):
    def __init__(self, count, **kwargs):
        super().__init__(**kwargs)
        self.count = count

    def corporate_history(self, account, month):
        self.history = (account, month)
        result = {'status': 'found' if self.count else 'not_found',
                  'account': account, 'month': month, 'count': self.count}
        if self.count:
            result['citation'] = sql_citation()
        return result


def submit(client, text, **extra):
    return client.post('/api/complaints', json={'email_text': text, **extra}).json()


def test_account_and_month_helpers():
    assert account_in('we are corporate account MERL-C-0042') == 'MERL-C-0042'
    assert account_in('no account here') is None
    assert month_of('2026-03-02') == '2026-03'
    assert month_of('nonsense') is None
    assert month_of('2026-13-01') is None


def test_valid_history_shape():
    assert valid_history({'status': 'found', 'account': 'MERL-C-0042', 'month': '2026-03', 'count': 3})
    assert valid_history({'status': 'not_found', 'account': 'MERL-C-0042', 'month': '2026-03', 'count': 0})
    assert not valid_history({'status': 'found', 'account': 'MERL-C-0042', 'month': '2026-03', 'count': -1})
    assert not valid_history({'status': 'found', 'account': 'nope', 'month': '2026-03', 'count': 3})
    assert not valid_history('found')


def test_apply_escalation_marks_approval_and_limitation():
    result = {'recommendation': {'approval_required': False, 'approver': None, 'citations': [1, 2]}, 'limitations': []}
    assert apply_escalation(result, 'MERL-C-0042', '2026-03', ESCALATION_THRESHOLD, citation=7)
    assert result['recommendation']['approval_required'] is True
    assert result['recommendation']['approver'] == 'Head of CX'
    assert 7 in result['recommendation']['citations']
    assert any('Head of CX' in item for item in result['limitations'])


def test_apply_escalation_below_threshold_is_ignored():
    result = {'recommendation': {'approval_required': False, 'approver': None, 'citations': []}, 'limitations': []}
    assert not apply_escalation(result, 'MERL-C-0042', '2026-03', ESCALATION_THRESHOLD - 1)
    assert result['recommendation']['approval_required'] is False
    assert result['limitations'] == []


def test_apply_escalation_basis_states_the_arithmetic():
    result = {'limitations': []}
    assert apply_escalation(result, 'MERL-C-0042', '2026-03', ESCALATION_THRESHOLD, basis='2 logged + this complaint (3)')
    assert any('2 logged + this complaint (3)' in item for item in result['limitations'])


def test_identity_mismatch_asks_before_showing_details(tmp_path):
    provider = SingleOrderProvider(order_customer='Sim Yi Xuan', case_customers=('Someone Else',))
    with TestClient(create_app(provider, str(tmp_path / 'sessions.db'))) as client:
        result = submit(client, 'Date: Mon, 02 Mar 2026 13:14:00 +0800\n\nOrder 24709')
        assert result['status'] == 'ambiguous'
        assert len(result['candidates']) == 1
        assert result['order'] is None
        assert 'match the complaint' in result['clarification']['question']
        assert 'different customer' in result['candidates'][0]['evidence_for']
        assert 'Sim Yi Xuan' not in str(result)


def test_matching_case_record_auto_selects(tmp_path):
    provider = SingleOrderProvider()
    with TestClient(create_app(provider, str(tmp_path / 'sessions.db'))) as client:
        result = submit(client, 'Date: Mon, 02 Mar 2026 13:14:00 +0800\n\nOrder 24709')
        assert result['status'] == 'partial'
        assert result['order']['customer'] == 'Sim Yi Xuan'
        assert result['clarification'] is None


def test_missing_case_record_is_not_a_mismatch(tmp_path):
    provider = SingleOrderProvider(case_customers=())
    with TestClient(create_app(provider, str(tmp_path / 'sessions.db'))) as client:
        result = submit(client, 'Date: Mon, 02 Mar 2026 13:14:00 +0800\n\nOrder 24709')
        assert result['status'] == 'partial'
        assert result['order'] is not None


def test_verified_history_escalates(tmp_path):
    provider = CorporateProvider(3)
    with TestClient(create_app(provider, str(tmp_path / 'sessions.db'))) as client:
        result = submit(client, 'Date: Mon, 02 Mar 2026 13:14:00 +0800\n\nCorporate account MERL-C-0042. Order 24709 is late.')
        assert provider.history == ('MERL-C-0042', '2026-03')
        card = next(c for c in result['evidence'] if c['key'] == 'corporate')
        assert card['status'] == 'found'
        assert '3 logged complaint(s)' in card['summary']
        assert 'including this complaint: 4' in card['summary']
        assert any('Head of CX' in item for item in result['limitations'])


def test_current_complaint_completes_the_threshold(tmp_path):
    # [rule] client Q16: the complaint being triaged is one of the month's
    # complaints — 2 logged + this one = 3 → Head of CX (spreadsheet TS-17,
    # MERL-C-0042 in 2026-03 has 2 logged cases).
    provider = CorporateProvider(2)
    with TestClient(create_app(provider, str(tmp_path / 'sessions.db'))) as client:
        result = submit(client, 'Date: Mon, 02 Mar 2026 13:14:00 +0800\n\nThis is the 3rd late delivery this month for corporate account MERL-C-0042. Order 24709 is late.')
        card = next(c for c in result['evidence'] if c['key'] == 'corporate')
        assert card['status'] == 'found'
        assert '2 logged complaint(s)' in card['summary']
        assert 'including this complaint: 3' in card['summary']
        assert any('2 logged + this complaint (3)' in item and 'Head of CX' in item
                   for item in result['limitations'])


def test_below_threshold_shows_count_without_escalation(tmp_path):
    provider = CorporateProvider(1)
    with TestClient(create_app(provider, str(tmp_path / 'sessions.db'))) as client:
        result = submit(client, 'Date: Mon, 02 Mar 2026 13:14:00 +0800\n\nCorporate account MERL-C-0042. Order 24709 is late.')
        card = next(c for c in result['evidence'] if c['key'] == 'corporate')
        assert card['status'] == 'found'
        assert all('Head of CX' not in item for item in result['limitations'])


def test_unverified_history_stays_honest(tmp_path):
    provider = CorporateProvider(0)
    with TestClient(create_app(provider, str(tmp_path / 'sessions.db'))) as client:
        result = submit(client, 'Date: Mon, 02 Mar 2026 13:14:00 +0800\n\nCorporate account MERL-C-0042. Order 24709 is late.')
        card = next(c for c in result['evidence'] if c['key'] == 'corporate')
        assert card['status'] == 'not_found'
        assert 'unverified' in card['summary']
        assert all('Head of CX' not in item for item in result['limitations'])
