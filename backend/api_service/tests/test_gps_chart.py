"""GPS chart data (distance from the closest recorded ping) and the guarded model wording."""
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


def test_distances_are_measured_from_the_closest_recorded_ping(tmp_path):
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
    assert [p['m'] for p in found['gps']] == [-40, -2, 5]  # real minutes from delivery, for the chart
    assert [p['dist'] for p in found['gps']][1] == 0
    assert 1000 < found['gps'][0]['dist'] < 1200 and found['gps'][2]['dist'] < 30
    assert found['deliveredAt'] == '14:13' and found['deliveredIndex'] == 2
    assert found['reference'] == 'closest_ping'
    assert found['citations'][0]['locator'] == 'line:2'  # the reference ping's own log line
    facts = dict(found['facts'])
    assert facts['Matching pings in conditional window'] == '3'
    assert facts['Closest recorded ping'] == '14:11 (2 min before delivery)'
    assert facts['Pings within 200 m of the closest ping'] == '2 of 3'
    assert 'closest recorded GPS ping' in found['note'] and 'not the driver’s known position' in found['note']
    assert found['slots']['timing'] == '2 min before the recorded delivery time'
    assert found['slots']['movement'] == 'at a recorded speed of 0 km/h'


def slots():
    return {'closest_ping_time': '14:28', 'timing': '15 min after the recorded delivery time',
            'movement': 'at a recorded speed of 35 km/h', 'near_count': '1 of 4 pings', 'radius': '200 m'}


def test_template_guard_checks_meaning_not_just_numbers():
    ok = 'The closest GPS ping was recorded at {closest_ping_time}, {timing}, {movement}, and {near_count} fell within {radius} of it.'
    assert answer.gps_template_ok(ok)
    # #111 review example: a movement claim the data does not support is rejected.
    assert not answer.gps_template_ok('The driver was stopped at {closest_ping_time}, {timing}, {movement}; {near_count}.')
    assert not answer.gps_template_ok('The ping at {closest_ping_time} came {timing} {movement}; {near_count} within 150 m.')  # own number
    assert not answer.gps_template_ok('The driver reached the customer at {closest_ping_time}, {timing}, {movement}; {near_count}.')
    assert not answer.gps_template_ok('GPS data at {closest_ping_time} {movement}; {near_count}.')  # {timing} missing
    assert not answer.gps_template_ok('At {closest_ping_time} {timing} {movement} {near_count} {driver}.')  # unknown slot
    assert answer.fill_gps(ok, slots()).startswith('The closest GPS ping was recorded at 14:28, 15 min after the recorded delivery time')


def test_no_model_means_fixed_sentence_and_no_network(monkeypatch):
    monkeypatch.setenv('CAPSTONE_ANSWER_MODEL', '')
    monkeypatch.setattr(answer.urllib.request, 'urlopen', lambda *a, **k: (_ for _ in ()).throw(AssertionError('network')))
    text = answer.describe_gps(slots())
    assert text == answer.gps_fallback(slots())
    assert '14:28, 15 min after the recorded delivery time, at a recorded speed of 35 km/h' in text and '1 of 4 pings' in text


def fake_model(content, seen=None):
    class Response(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False
    body = {'choices': [{'message': {'content': content}}], 'usage': {'prompt_tokens': 120, 'completion_tokens': 30}}

    def urlopen(request, *a, **k):
        if seen is not None:
            seen.append(request.data.decode())
        return Response(json.dumps(body).encode())
    return urlopen


def test_model_template_is_filled_by_code_and_spend_is_logged(monkeypatch, tmp_path):
    monkeypatch.setenv('CAPSTONE_ANSWER_MODEL', 'gpt-4o-mini')
    monkeypatch.setattr(answer, 'settings', lambda root: {'api_key': 'test-key', 'base_url': 'https://example.invalid/v1'})
    monkeypatch.setattr(answer, 'SPEND_LOG', tmp_path / 'spend_log.jsonl')
    seen = []
    template = 'GPS shows its closest ping at {closest_ping_time}, {timing}, {movement}; {near_count} were within {radius}.'
    monkeypatch.setattr(answer.urllib.request, 'urlopen', fake_model(template, seen))
    assert answer.describe_gps(slots()) == answer.gps_fallback(slots())  # "shows" is a claim word: rejected
    template = 'Its closest ping came at {closest_ping_time}, {timing}, {movement}; {near_count} were within {radius}.'
    monkeypatch.setattr(answer.urllib.request, 'urlopen', fake_model(template, seen))
    assert answer.describe_gps(slots()) == ('Its closest ping came at 14:28, 15 min after the recorded delivery time, '
                                            'at a recorded speed of 35 km/h; 1 of 4 pings were within 200 m.')
    assert not any(ch.isdigit() for ch in json.loads(seen[-1])['messages'][1]['content'])  # the model sees no numbers
    entry = json.loads((tmp_path / 'spend_log.jsonl').read_text().splitlines()[-1])
    assert entry['tool'] == 'gps_summary' and entry['paid_calls'] == 1 and entry['prompt_tokens'] == 120
