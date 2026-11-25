import json
from datetime import datetime, timezone

from fastapi.testclient import TestClient
from backend.api_service import gps
from backend.api_service.app import create_app
from backend.api_service.tests.test_api import Provider


def test_gps_conditional_window_and_missing_source(tmp_path):
    path = tmp_path / 'gps.jsonl'
    ts = int(datetime(2026, 1, 1, tzinfo=timezone.utc).timestamp())
    path.write_text(json.dumps({'driver': 'DRV006', 'ts': ts, 'lat': 1.3, 'lon': 103.8, 'speed_kmh': 10}) + '\n')
    found = gps.lookup('DRV006', '2026-01-01T16:00:00', path)
    assert found['status'] == 'partial'
    assert found['citations'][0]['locator'] == 'line:1'
    assert 'vendor confirmation is absent' in found['summary']
    assert gps.lookup('DRV006', '2026-01-01T19:00:00', path)['status'] == 'not_found'
    assert gps.lookup('DRV006', '2026-01-01T16:00:00', tmp_path / 'missing')['status'] == 'failed'


def test_gps_without_driver_or_time_is_a_flow_branch_not_a_failure(tmp_path):
    """No verified driver/time is an honest 'cannot check' branch, not a dependency failure."""
    for driver, delivered, phrase in [
        (None, '2026-01-01T19:00:00', 'no driver on record'),
        ('DRV006', None, 'no valid recorded delivery time'),
        ('DRV006', '2026-99-99T99:99:99', 'no valid recorded delivery time'),
    ]:
        result = gps.lookup(driver, delivered, path=tmp_path / 'unused')
        assert result['status'] == 'not_found', (driver, delivered)
        assert phrase in result['summary'] and result['citations'] == []
    # A genuinely unavailable or invalid GPS source is still a failure.
    assert gps.lookup('DRV006', '2026-01-01T16:00:00', path=tmp_path / 'missing')['status'] == 'failed'


def test_delivery_citation_validation_and_snapshot(tmp_path):
    class DeliveryProvider(Provider):
        def delivery_history(self, version, number):
            return {'status': 'found', 'delivery': {'delivered_time': '2026-01-01T16:00:00', 'outcome': 'DELIVERED', 'was_late': False, 'remarks': 'private'}, 'driver': None,
                    'citations': [{'source_id': 'sql:deliveries', 'type': 'sql', 'ref': 'merlion_express.deliveries', 'locator': 'system_version/order_id/latest', 'record_key': {'system_version': version, 'order_id': number}}]}
    client = TestClient(create_app(DeliveryProvider(), str(tmp_path / 'sessions.db')))
    result = client.post('/api/complaints', json={'email_text': 'order V1-12345'}).json()
    card = next(x for x in result['evidence'] if x['key'] == 'delivery')
    assert card['status'] == 'found' and card['citations']
    assert ['Recorded outcome', 'DELIVERED'] in card['facts']
    assert 'private' not in str(result)
    recovered = client.get('/api/sessions/' + result['session_id']).json()
    assert recovered['evidence'] == result['evidence']
    client.close()


def test_forged_delivery_citation_is_rejected(tmp_path):
    class Forged(Provider):
        def delivery_history(self, version, number):
            return {'status': 'found', 'delivery': {'outcome': 'DELIVERED', 'was_late': False},
                    'citations': [{'source_id': 'sql:deliveries', 'type': 'sql', 'ref': 'merlion_express.deliveries', 'locator': 'system_version/order_id/latest', 'record_key': {'system_version': 'v2', 'order_id': number}}]}
    with TestClient(create_app(Forged(), str(tmp_path / 'sessions.db'))) as client:
        result = client.post('/api/complaints', json={'email_text': 'order V1-12345'}).json()
        card = next(x for x in result['evidence'] if x['key'] == 'delivery')
        assert card['status'] == 'failed' and not card['facts'] and not card['citations']


def test_selected_candidate_delivery_and_flat_gps(tmp_path, monkeypatch):
    path = tmp_path / 'data/logs/gps_pings_sample.jsonl'
    path.parent.mkdir(parents=True)
    ts = int(datetime(2026, 1, 1, tzinfo=timezone.utc).timestamp())
    path.write_text(json.dumps({'driver': 'DRV006', 'ts': ts, 'lat': 1.3, 'lon': 103.8, 'speed_kmh': 10}) + '\n')
    monkeypatch.setattr(gps, 'ROOT', tmp_path)
    class Operational(Provider):
        def order_evidence(self, version, number):
            identity = {'system_version': version, 'order_id': number}
            return {'status': 'found', 'zone': None, 'driver_id': 6, 'driver_code': 'DRV006', 'citations': [
                {'source_id': 'sql:deliveries', 'type': 'sql', 'ref': 'merlion_express.deliveries', 'locator': 'system_version/order_id/latest', 'record_key': identity},
                {'source_id': 'sql:drivers', 'type': 'sql', 'ref': 'merlion_express.drivers', 'locator': 'driver_id', 'record_key': {'driver_id': 6}}]}
        def delivery_history(self, version, number):
            citations = self.order_evidence(version, number)['citations']
            return {'status': 'found', 'delivery': {'delivered_time': '2026-01-01T16:00:00', 'outcome': 'FAILED_ATTEMPT', 'was_late': True}, 'driver': {'driver_id': 6, 'driver_code': 'DRV006'}, 'citations': citations}
    with TestClient(create_app(Operational(), str(tmp_path / 'sessions.db'))) as client:
        initial = client.post('/api/complaints', json={'email_text': 'order 12345'}).json()
        assert initial['status'] == 'ambiguous' and not initial['evidence']
        selected = client.post('/api/sessions/' + initial['session_id'] + '/messages', json={'selected_candidate': {'system_version': 'v1', 'order_id': 12345}}).json()
        delivery = next(c for c in selected['evidence'] if c['key'] == 'delivery')
        assert ['Recorded outcome', 'FAILED_ATTEMPT'] in delivery['facts']
        card = next(c for c in selected['evidence'] if c['key'] == 'gps')
        assert card['status'] == 'partial' and card['facts'][0] == ['Matching pings in conditional window', '1']
        # Chart data: one ping, which is itself the closest recorded ping.
        assert card['gps'] == [{'t': '16:00', 'm': 0, 'dist': 0, 'speed': 10}] and card['reference'] == 'closest_ping'
        assert card['deliveredAt'] == '16:00' and card['note'] == gps.REFERENCE_NOTE
        assert 'not the driver’s known position' in card['note'] and 'customer’s address' in card['note']
        assert 'vendor confirmation is absent' in card['summary']
        assert next(c for c in selected['citations'] if c['n'] == card['citations'][0])['ref'] == 'data/logs/gps_pings_sample.jsonl'
        assert client.get('/api/sessions/' + initial['session_id']).json()['evidence'] == selected['evidence']


def test_invalid_delivery_date_and_returned(tmp_path):
    class InvalidDate(Provider):
        def delivery_history(self, version, number):
            return {'status': 'found', 'delivery': {'delivered_time': '2026-99-99T99:99:99', 'outcome': 'returned'}, 'citations': [
                {'source_id': 'sql:deliveries', 'type': 'sql', 'ref': 'merlion_express.deliveries', 'locator': 'system_version/order_id/latest', 'record_key': {'system_version': version, 'order_id': number}}]}
    with TestClient(create_app(InvalidDate(), str(tmp_path / 'sessions.db'))) as client:
        result = client.post('/api/complaints', json={'email_text': 'order V1-12345'}).json()
        card = next(c for c in result['evidence'] if c['key'] == 'delivery')
        assert card['facts'] == [['Recorded outcome', 'RETURNED']]
