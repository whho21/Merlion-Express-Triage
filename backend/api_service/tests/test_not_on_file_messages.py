"""The not-on-file abstention states the real cause (issue #61 item 7)."""
from fastapi.testclient import TestClient

from backend.api_service.app import create_app


class NumberedProvider:
    """Resolves only the order numbers on file, like the SQL provider."""

    def __init__(self, records):
        self.records = records  # {(version, number): created}
        self.version = 'batch1'

    def resolve(self, text):
        found = [{'system_version': v, 'order_id': n, 'created': created,
                  'citation': {'type': 'sql', 'source_id': 'sql:orders', 'ref': 'orders',
                               'locator': 'order:row', 'record_key': {'system_version': v, 'order_id': n}}}
                 for (v, n), created in self.records.items() if str(n) in text]
        return {'status': 'found' if found else 'not_found', 'source_version': self.version,
                'received_date': '2026-03-01', 'candidates': found}

    def revalidate(self, version, received, identity):
        return self.resolve('')


def result_for(tmp_path, records, text):
    with TestClient(create_app(NumberedProvider(records), str(tmp_path / 'sessions.db'))) as client:
        return client.post('/api/complaints', json={'email_text': text}).json()


def test_order_in_neither_system_says_so_not_the_date(tmp_path):
    # [honest] 99999 exists in neither system; the message must not blame
    # the complaint date (issue #61).
    result = result_for(tmp_path, {('v1', 20095): '2026-01-10'}, 'order 99999')
    assert result['status'] == 'not_found'
    assert 'No order with this reference was found in the systems checked' in result['abstention']['reason']
    assert 'complaint date' not in result['abstention']['reason']


def test_order_created_after_the_complaint_blames_the_date(tmp_path):
    records = {('v2', 32460): '2026-06-12'}
    result = result_for(tmp_path, records,
                        'Date: Mon, 09 Mar 2026 10:00:00 +0800\nSubject: order\n\nOrder 32460')
    assert 'No eligible order existed by the complaint date' in result['abstention']['reason']


def test_order_only_in_another_system_says_so(tmp_path):
    records = {('v2', 12345): '2026-02-02'}
    result = result_for(tmp_path, records, 'Order V1-12345')
    assert result['status'] == 'not_found'
    assert 'system the complaint does not name' in result['abstention']['reason']
