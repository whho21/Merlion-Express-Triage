from fastapi.testclient import TestClient

from backend.api_service.app import create_app
from backend.api_service.tests.test_api import Provider


class DatedProvider(Provider):
    def __init__(self):
        super().__init__()
        self.evidence_calls = 0
        self.saved_date = None

    def resolve(self, text):
        self.calls += 1
        key = {'system_version': 'v2', 'order_id': 32460}
        return {'status': 'found', 'source_version': self.version, 'received_date': '2026-11-20',
                'candidates': [{**key, 'created': '2026-06-12', 'customer': 'Wrong Customer',
                    'postal_code': '123456', 'citation': {'type': 'sql', 'source_id': 'sql:orders',
                    'ref': 'orders', 'locator': 'order:row', 'record_key': key}}]}

    def revalidate(self, version, received, identity):
        self.saved_date = received
        result = self.resolve('')
        result['received_date'] = received
        return result

    def order_evidence(self, *args):
        self.evidence_calls += 1
        return {'status': 'not_found'}


def test_old_email_excludes_future_order_and_evidence(tmp_path):
    provider = DatedProvider()
    with TestClient(create_app(provider, str(tmp_path / 'sessions.db'))) as client:
        result = client.post('/api/complaints', json={'email_text':
            'Date: Mon, 09 Mar 2026 10:00:00 +0800\nSubject: order\n\nOrder 32460'}).json()
        assert result['status'] == 'not_found'
        assert not result['order'] and not result['candidates'] and not result['citations']
        assert 'Wrong Customer' not in str(result)
        assert provider.evidence_calls == 0


def test_date_survives_followup_and_timezone_conversion(tmp_path):
    provider = DatedProvider()
    with TestClient(create_app(provider, str(tmp_path / 'sessions.db'))) as client:
        initial = client.post('/api/complaints', json={'email_text':
            'Date: Sun, 08 Mar 2026 16:30:00 +0000\n\nWhere is my order?'}).json()
        result = client.post('/api/sessions/' + initial['session_id'] + '/messages',
                             json={'message': 'Order 32460'}).json()
        assert result['status'] == 'not_found'
        assert provider.evidence_calls == 0


def test_invalid_dates_never_call_provider(tmp_path):
    provider = DatedProvider()
    with TestClient(create_app(provider, str(tmp_path / 'sessions.db'))) as client:
        for header in ['Date: nonsense', 'Date: Mon, 09 Mar 2026 10:00:00',
                       'Date: Mon, 09 Mar 2026 10:00:00 SGT',
                       'Date: Tue, 09 Mar 2026 10:00:00 +0800',
                       'Date: Mon, 09 Mar 2026 10:00:00 +0060',
                       'Date: Mon, 09 Mar 2026 10:00:00 -0000',
                       'Date: Mon, 09 Mar 2026 10:00:00 +0800\nDate: Tue, 10 Mar 2026 10:00:00 +0800',
                       'Date: Fri, 01 Jan 2100 10:00:00 +0800']:
            assert client.post('/api/complaints', json={'email_text': header + '\n\nOrder 32460'}).status_code == 422
        assert provider.calls == 0


def test_legacy_snapshot_requires_restart(tmp_path):
    provider = DatedProvider()
    app = create_app(provider, str(tmp_path / 'sessions.db'))
    with TestClient(app) as client:
        result = client.post('/api/complaints', json={'email_text': 'Order 32460'}).json()
        sid = result['session_id']
        state = app.state.store.get(sid)
        state.pop('date_cutoff_version')
        assert app.state.store.update(sid, state)
        assert client.get('/api/sessions/' + sid).status_code == 409
        assert client.post('/api/sessions/' + sid + '/messages', json={'message': 'details'}).status_code == 409


def test_optional_weekday_and_folded_header(tmp_path):
    provider = DatedProvider()
    with TestClient(create_app(provider, str(tmp_path / 'sessions.db'))) as client:
        result = client.post('/api/complaints', json={'email_text':
            'Date: 09 Mar 2026\n 10:00:00 +0800\n\nOrder 32460'}).json()
        assert result['status'] == 'not_found'


def test_revalidation_uses_original_date(tmp_path):
    provider = DatedProvider()
    with TestClient(create_app(provider, str(tmp_path / 'sessions.db'))) as client:
        result = client.post('/api/complaints', json={'email_text':
            'Date: Sat, 13 Jun 2026 10:00:00 +0800\n\nOrder 32460'}).json()
        assert result['order']['order_id'] == 32460
        assert result['order']['created'] == '2026-06-12'
        response = client.post('/api/sessions/' + result['session_id'] + '/messages',
                               json={'selected_candidate': {'system_version': 'v2', 'order_id': 32460}})
        assert response.status_code == 200
        assert provider.saved_date == '2026-06-13'


def test_supplied_email_date_without_header(tmp_path):
    provider = DatedProvider()
    with TestClient(create_app(provider, str(tmp_path / 'sessions.db'))) as client:
        result = client.post('/api/complaints', json={'email_text': 'Order 32460',
            'email_date': '2026-03-09'}).json()
        assert result['status'] == 'not_found'
        assert not result['order'] and not result['candidates']


def test_supplied_email_date_allows_contemporary_order(tmp_path):
    provider = DatedProvider()
    with TestClient(create_app(provider, str(tmp_path / 'sessions.db'))) as client:
        result = client.post('/api/complaints', json={'email_text': 'Order 32460',
            'email_date': '2026-06-13'}).json()
        assert result['order']['order_id'] == 32460


def test_supplied_email_date_conflicts_with_header(tmp_path):
    provider = DatedProvider()
    with TestClient(create_app(provider, str(tmp_path / 'sessions.db'))) as client:
        assert client.post('/api/complaints', json={'email_text':
            'Date: Mon, 09 Mar 2026 10:00:00 +0800\n\nOrder 32460',
            'email_date': '2026-06-13'}).status_code == 422
        assert provider.calls == 0


def test_supplied_email_date_must_be_real_and_not_future(tmp_path):
    provider = DatedProvider()
    with TestClient(create_app(provider, str(tmp_path / 'sessions.db'))) as client:
        for value in ['2026-02-30', 'not-a-date', '2099-01-01']:
            assert client.post('/api/complaints', json={'email_text': 'Order 32460',
                'email_date': value}).status_code == 422
        assert provider.calls == 0
