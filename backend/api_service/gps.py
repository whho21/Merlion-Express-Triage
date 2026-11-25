"""Read-only GPS lookup; do not infer delivery proximity from unaligned clocks."""
import hashlib
import json
import math
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

# Logic tags: [rule] client/guide business check · [cite] numbered citation added · [guard] refusal/PII/privacy boundary · [honest] abstain/limit/unknown · [tz] timezone assumption or conversion · [integrity] source/identity verification · [bound] size/timeout limits · [trace] telemetry
ROOT = Path(__file__).resolve().parents[2]
REF = 'data/team2_merlion_express_package/logs/gps_pings_sample.jsonl'
REFS = (REF, 'data/logs/gps_pings_sample.jsonl')


SUMMARY = ('GPS records fall within one hour under the team’s conditional time alignment (an extra eight hours after '
           'UTC-to-Singapore conversion); vendor confirmation is absent. Proximity to the delivery address cannot be determined.')
# [honest] the chart's reference point is the closest recorded ping to the delivery
# time, which can be up to an hour away. It is not the driver's known position at
# delivery, and there are no coordinates for customer addresses (#111 review).
REFERENCE_NOTE = ('Distances are measured from the closest recorded GPS ping to the delivery time, which can be up to '
                  'an hour away. They are not the driver’s known position at delivery and not the distance to the '
                  'customer’s address: the data has no address coordinates.')
NEAR_M = 200


def metres(lat1, lon1, lat2, lon2):
    """Great-circle distance in metres (haversine)."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 6_371_000 * 2 * math.asin(min(1.0, math.sqrt(a)))


def closest_ping(window, delivery):
    """Chart points, facts and display slots for the pings in the window.

    The reference is the recorded ping closest in time to the delivery; every
    ping's distance is measured from it. Each point carries its minutes from the
    recorded delivery ('m') so the chart can plot real time, not equal spacing.
    Numbers only, no personal data.
    """
    pings = sorted(window, key=lambda p: (p[0], p[4]))
    ref = min(pings, key=lambda p: (abs(p[0] - delivery), p[4]))
    points = [{'t': t.strftime('%H:%M'), 'm': round((t - delivery).total_seconds() / 60),
               'dist': round(metres(ref[1], ref[2], lat, lon)), 'speed': round(speed)}
              for t, lat, lon, speed, _ in pings]
    gap = round((ref[0] - delivery).total_seconds() / 60)
    near = sum(1 for p in points if p['dist'] <= NEAR_M)
    delivered_index = next((i for i, p in enumerate(pings) if p[0] >= delivery), len(pings))
    timing = ('at the recorded delivery time' if gap == 0
              else f'{abs(gap)} min {"before" if gap < 0 else "after"} the recorded delivery time')
    # Display slots: the only factual text the GPS sentence may contain (answer.describe_gps).
    slots = {
        'closest_ping_time': ref[0].strftime('%H:%M'),
        'timing': timing,
        'movement': f'at a recorded speed of {round(ref[3])} km/h',
        'near_count': f'{near} of {len(points)} pings',
        'radius': f'{NEAR_M} m',
    }
    facts = [
        ('Closest recorded ping', f'{slots["closest_ping_time"]} ({timing.replace(" the recorded delivery time", " delivery")})'),
        ('Speed at that ping', f'{round(ref[3])} km/h'),
        (f'Pings within {NEAR_M} m of the closest ping', f'{near} of {len(points)}'),
    ]
    return {'points': points, 'facts': facts, 'line': ref[4], 'delivered_index': delivered_index, 'slots': slots}


def lookup(driver_code, delivered_time=None, path=None):
    # [rule] GPS is checked only for the verified order's driver.
    # [honest] A missing driver or delivery time is a normal program branch, not a
    # dependency failure: the card reports not_found ("Not on file"), while a real
    # source or timeout failure keeps status 'failed'.
    if not isinstance(driver_code, str) or not re.fullmatch(r'DRV[0-9]+', driver_code):
        return {'status': 'not_found', 'summary': 'GPS could not be checked: the verified order has no driver on record.', 'citations': []}
    try:
        delivery = datetime.fromisoformat(delivered_time)
        # [tz] MySQL delivered_time is assumed SGT wall time; tz-aware values are rejected.
        if delivery.tzinfo is not None:
            raise ValueError('unexpected offset')
    except (ValueError, TypeError):
        return {'status': 'not_found', 'summary': 'GPS could not be checked: no valid recorded delivery time for this order.', 'citations': []}
    ref = REF
    if path is None:
        ref = next((candidate for candidate in REFS if (ROOT / candidate).is_file()), REF)
        path = ROOT / ref
    else:
        path = Path(path)
    try:
        with path.open('rb') as stream:
            raw = stream.read(25_000_001)
        if len(raw) > 25_000_000:
            raise ValueError('oversized GPS source')
        matches = []
        window = []  # (aligned time, lat, lon, speed, line) for the chart
        for number, line in enumerate(raw.splitlines(), 1):
            row = json.loads(line)
            if not isinstance(row, dict) or not isinstance(row.get('driver'), str):
                raise ValueError('invalid GPS record')
            if row['driver'] != driver_code:
                continue
            ts, lat, lon, speed = (row.get(k) for k in ('ts', 'lat', 'lon', 'speed_kmh'))
            if (type(ts) is not int or ts <= 0 or any(type(v) not in (int, float) or not math.isfinite(v) for v in (lat, lon, speed))
                    or not -90 <= lat <= 90 or not -180 <= lon <= 180 or speed < 0):
                raise ValueError('invalid GPS record')
            # [tz] Q09: team's conditional finding adds eight hours after UTC to SGT (total +16h from the raw epoch).
            # Q09: team's conditional finding adds eight hours after UTC to SGT.
            aligned = datetime.fromtimestamp(ts, timezone.utc).replace(tzinfo=None) + timedelta(hours=16)
            # [bound] ±1h conditional window only; never a proximity or distance claim.
            if abs(aligned - delivery) <= timedelta(hours=1):
                matches.append(number)
                window.append((aligned, lat, lon, speed, number))
        if not matches:
            return {'status': 'not_found', 'summary': 'No GPS records for the verified driver were found within one hour under the team’s conditional time alignment.', 'citations': [], 'version': hashlib.sha256(raw).hexdigest(), 'ref': ref}
        closest = closest_ping(window, delivery)
        return {'status': 'partial', 'summary': SUMMARY,
                'facts': [('Matching pings in conditional window', str(len(matches)))] + closest['facts'],
                'citations': [{'source_id': 'log:gps', 'type': 'log', 'ref': ref, 'locator': f'line:{closest["line"]}', 'record_key': {'driver_code': driver_code}}],
                'gps': closest['points'], 'deliveredAt': delivery.strftime('%H:%M'), 'deliveredIndex': closest['delivered_index'],
                'reference': 'closest_ping', 'note': REFERENCE_NOTE, 'slots': closest['slots'],
                'version': hashlib.sha256(raw).hexdigest(), 'ref': ref}
    except (OSError, ValueError, TypeError, OverflowError):
        return {'status': 'failed', 'summary': 'GPS source is unavailable or invalid.', 'citations': []}
