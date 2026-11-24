"""GPS chart data (distance from the driver's position at delivery time) and the guarded model wording."""
import io
import json
from datetime import datetime, timedelta, timezone

from backend.api_service import answer, gps

DELIVERY = datetime(2026, 6, 14, 14, 13)


def ping(minutes, lat, lon, speed=0, driver='DRV009'):
    # Raw epoch is 16 h behind the aligned SGT wall time (gps.py, Q09).
    aligned = DELIVERY + timedelta(minutes=minutes)
    ts = int((aligned - timedelta(hours=16)).replace(tzinfo=timezone.utc).timestamp())
    return json.dumps({'driver': driver, 'ts': ts, 'lat': lat, 'lon': lon, 'speed_kmh': speed})


def test_distances_are_measured_from_the_position_at_delivery_time(tmp_path):
    path = tmp_path / 'gps.jsonl'
    path.write_text('\n'.join([
        ping(-40, 1.3000, 103.8000, 30),   # line 1: about 1.1 km away, driving
        ping(-2, 1.3100, 103.8000, 0),     # line 2: closest in time = the reference
        ping(5, 1.3101, 103.8001, 3),      # line 3: about 16 m from the reference
        ping(90, 1.3500, 103.8500, 40),    # line 4: outside the one-hour window
        ping(0, 1.3100, 103.8000, 0, driver='DRV001'),  # other driver: ignored
    ]) + '\n')
    found = gps.lookup('DRV009', DELIVERY.isoformat(), path)
    assert found['status'] == 'partial'
    assert [p['t'] for p in found['gps']] == ['13:33', '14:11', '14:18']
    assert [p['dist'] for p in found['gps']][1] == 0
    assert 1000 < found['gps'][0]['dist'] < 1200 and found['gps'][2]['dist'] < 30
    assert found['deliveredAt'] == '14:13' and found['deliveredIndex'] == 2
    assert found['citations'][0]['locator'] == 'line:2'  # the reference ping's own log line
    facts = dict(found['facts'])
    assert facts['Matching pings in conditional window'] == '3'
    assert facts['Closest ping to delivery time'] == '14:11 (2 min before delivery)'
    assert facts['Pings within 200 m of that position'] == '2 of 3'
    assert 'not from the customer' in found['note']
    assert 'name' not in json.dumps(found['numbers']).lower()


def numbers():
    return {'pings_in_window': 3, 'delivered_at': '14:13', 'closest_ping_time': '14:11', 'minutes_from_delivery': 2,
            'closest_ping_is': 'before', 'speed_at_closest_ping_kmh': 0, 'pings_within_200m_of_stop': 2,
            'farthest_ping_from_stop_m': 1112}


def test_model_sentence_is_checked_before_it_is_shown():
    n = numbers()
    assert answer.gps_words_ok('The driver was stationary at 14:11, 2 minutes before the 14:13 delivery; 2 of 3 pings were within 200 m.', n)
    assert not answer.gps_words_ok('The driver was 15 m from the stop at 14:11.', n)          # invented number
    assert not answer.gps_words_ok('GPS proves the driver reached the customer at 14:11.', n)  # overclaim
    assert not answer.gps_words_ok('Too short.', n)


def test_no_model_means_fixed_sentence_and_no_network(monkeypatch):
    monkeypatch.setenv('CAPSTONE_ANSWER_MODEL', '')
    monkeypatch.setattr(answer.urllib.request, 'urlopen', lambda *a, **k: (_ for _ in ()).throw(AssertionError('network')))
    text = answer.describe_gps(numbers())
    assert text == answer.gps_fallback(numbers())
    assert '14:11' in text and '2 min before delivery' in text and '2 of 3' in text


def fake_model(content):
    class Response(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False
    body = {'choices': [{'message': {'content': content}}], 'usage': {'prompt_tokens': 120, 'completion_tokens': 30}}
    return lambda *a, **k: Response(json.dumps(body).encode())


def test_model_wording_is_used_when_valid_and_spend_is_logged(monkeypatch, tmp_path):
    monkeypatch.setenv('CAPSTONE_ANSWER_MODEL', 'gpt-4o-mini')
    monkeypatch.setattr(answer, 'settings', lambda root: {'api_key': 'test-key', 'base_url': 'https://example.invalid/v1'})
    monkeypatch.setattr(answer, 'SPEND_LOG', tmp_path / 'spend_log.jsonl')
    good = 'The driver was stopped at 14:11, 2 minutes before the 14:13 delivery, and 2 of 3 pings were within 200 m.'
    monkeypatch.setattr(answer.urllib.request, 'urlopen', fake_model(good))
    assert answer.describe_gps(numbers()) == good
    entry = json.loads((tmp_path / 'spend_log.jsonl').read_text().splitlines()[-1])
    assert entry['tool'] == 'gps_summary' and entry['paid_calls'] == 1 and entry['prompt_tokens'] == 120
    monkeypatch.setattr(answer.urllib.request, 'urlopen', fake_model('The driver was at the customer address at 14:11.'))
    assert answer.describe_gps(numbers()) == answer.gps_fallback(numbers())
