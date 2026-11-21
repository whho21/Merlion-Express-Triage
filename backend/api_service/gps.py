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
        if not matches:
            return {'status': 'not_found', 'summary': 'No GPS records for the verified driver were found within one hour under the team’s conditional time alignment.', 'citations': [], 'version': hashlib.sha256(raw).hexdigest(), 'ref': ref}
        return {'status': 'partial', 'summary': 'GPS records fall within one hour under the team’s conditional time alignment (an extra eight hours after UTC-to-Singapore conversion); vendor confirmation is absent. Proximity to the delivery address cannot be determined.',
                'facts': [('Matching pings in conditional window', str(len(matches)))],
                'citations': [{'source_id': 'log:gps', 'type': 'log', 'ref': ref, 'locator': f'line:{matches[0]}', 'record_key': {'driver_code': driver_code}}],
                'version': hashlib.sha256(raw).hexdigest(), 'ref': ref}
    except (OSError, ValueError, TypeError, OverflowError):
        return {'status': 'failed', 'summary': 'GPS source is unavailable or invalid.', 'citations': []}
