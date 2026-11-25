"""Apply the verified rate card to a single composite order."""
import hashlib
import json
from datetime import date, datetime, time
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from backend.unstructured import ratecard

from .public_holidays import HOLIDAY_SOURCE, is_public_holiday

# Logic tags: [rule] client/guide business check · [cite] numbered citation added · [guard] refusal/PII/privacy boundary · [honest] abstain/limit/unknown · [tz] timezone assumption or conversion · [integrity] source/identity verification · [bound] size/timeout limits · [trace] telemetry
CENT = Decimal('0.01')


def _nonnegative(value):
    if type(value) not in {int, float, Decimal}:
        raise ValueError('invalid rate amount')
    amount = Decimal(str(value))
    if not amount.is_finite() or amount < 0:
        raise ValueError('invalid rate amount')
    return amount


def _currency(amount):
    return f'S${amount.quantize(CENT, rounding=ROUND_HALF_UP):.2f}'


def gather_rate(provider, evidence_service, identity):
    """Return cited calculation components and a separate standard delivery fee."""
    card = {'key': 'rate', 'title': 'Rate card', 'status': 'failed',
            'summary': 'The order rate could not be checked.', 'facts': [], 'citations': []}
    result = {'card': card, 'citations': [], 'versions': {}, 'delivery_fee_sgd': None}
    inputs = provider.rate_inputs(identity['system_version'], identity['order_id'])
    if not isinstance(inputs, dict) or inputs.get('identity') != identity:
        card.update(status='not_found', summary='No verified order pricing inputs were found.')
        return result
    order_date, zone = inputs.get('order_date'), inputs.get('price_zone')
    if type(order_date) is not date or not zone or inputs.get('weight_kg') is None:
        card.update(status='not_found', summary='The order date, address pricing zone or parcel weight is unavailable.')
        return result

    try:
        weight = _nonnegative(inputs['weight_kg'])
        raw = evidence_service._bytes(evidence_service.out_dir / 'rate_cards.jsonl')
        records = [json.loads(line) for line in raw.splitlines() if line.strip()]
        # [bound] rate artifact bounds keep the reviewed card set reviewable.
        if len(records) > 30 or any(not isinstance(record, dict) for record in records):
            raise ValueError('rate artifacts')
        cards = [record for record in records if record.get('status') in {'ok', 'found', 'partial'}
                 and record.get('extraction', {}).get('status') != 'failed']
        manifest = evidence_service._manifest('image_manifest.json')
        rate = ratecard.lookup_rate(cards, zone=zone, weight_kg=weight, on_date=order_date.isoformat())
        if rate['status'] != 'found':
            card.update(status=rate['status'] if rate['status'] in {'not_found', 'ambiguous'} else 'failed',
                        summary='A single applicable standard rate could not be verified.')
            return result

        entry = rate['data']
        citation = entry['citation']
        matching = [record for record in cards if record.get('source_id') == citation['source_id']]
        if len(matching) != 1 or entry.get('currency') != 'SGD':
            raise ValueError('rate source')
        record = matching[0]
        versions = {'rate_cards.jsonl': hashlib.sha256(raw).hexdigest()}
        # [integrity] the cited rate card must hash-match the published image.
        evidence_service._verify_source(citation['ref'], manifest, versions)
        if record.get('image_sha256') != versions[citation['ref']] or not citation['locator'].startswith('row:'):
            raise ValueError('rate source')
        base = _nonnegative(entry['price'])
        gst_percent = _nonnegative(record['notes']['gst_pct'])
        if gst_percent > 100:
            raise ValueError('invalid GST')
        # [guard] refuse cards that already include GST or nonsensical percentages (GST is added in code).
        if entry.get('gst_included') or record['notes'].get('gst_included') is not False:
            raise ValueError('rate already includes GST')

        order_source = {'source_id': 'sql:orders', 'type': 'sql', 'ref': 'merlion_express.orders',
                        'locator': 'system_version/order_id', 'record_key': identity}
        result.update(citations=[order_source, citation], versions=versions)
        # [rule] COD assessment inputs (guide: collected vs cod_amount + handling fee;
        # client Q10): the order's cod_amount and the card's fee rule travel to the
        # assessment, which never computes an amount without a verified collection.
        result['expected_cod'] = inputs.get('expected_cod')
        result['cod_handling'] = record.get('notes', {}).get('cod_handling')
        card.update(status='partial', summary='The cited rate card gives the calculated standard delivery charge; actual payment and any repeat-attempt fee are unverified.')
        facts = card['facts']
        facts.extend([('Price zone', entry['price_zone']), ('Weight band', entry['band']),
                      ('Standard base before GST', _currency(base))])
        # [rule] client Q06: the April card applies retrospectively to all supplied orders.
        if entry['applied_retrospectively']:
            facts.append(('Rate authority', 'April card applied retrospectively per client Q06'))

        delivered_time = inputs.get('delivered_time')
        # [tz] the MySQL delivery time is treated as Singapore wall time; offsets are rejected.
        if not isinstance(delivered_time, datetime) or delivered_time.tzinfo is not None:
            facts.append(('Public holiday and CBD check', 'Recorded Singapore delivery time unavailable'))
            return result
        result['citations'].append({'source_id': 'sql:deliveries', 'type': 'sql', 'ref': 'merlion_express.deliveries',
                                    'locator': 'system_version/order_id/latest', 'record_key': identity})
        day = delivered_time.date()
        # [rule] rate card: no standard delivery on public holidays.
        holiday = is_public_holiday(day)
        if holiday is None:
            facts.append(('Public holiday check', 'Calendar does not cover this year'))
            return result
        # [cite] the MOM public-holidays reference is the authority for the holiday gate.
        result['citations'].append({'source_id': 'calendar:mom-sg', 'type': 'document',
                                    'ref': HOLIDAY_SOURCE, 'locator': str(day.year), 'record_key': None})
        if holiday:
            facts.append(('Public holiday check', 'No standard delivery under the rate card'))
            # [rule] guide 'Public holiday non-delivery' defers to this rate-card
            # footnote: no standard delivery on a PH, so the standard late-refund
            # must not be computed. Internal signal only; app.py pops it before
            # persistence and the public-holiday reject consumes it.
            result['_ph_delivery'] = {'date': day.isoformat()}
            return result

        in_cbd = inputs.get('in_cbd')
        if type(in_cbd) is not bool:
            facts.append(('CBD surcharge', 'Address classification unavailable'))
            return result
        surcharge = Decimal(0)
        # [rule] client Q19: CBD ERP-hours surcharge applies by address, 07:30–19:00 only.
        if in_cbd and time(7, 30) <= delivered_time.time() <= time(19):
            surcharges = [row for row in record.get('surcharges', [])
                          if row.get('name', '').startswith('CBD ERP hours') and row.get('band') == entry['band']]
            if len(surcharges) != 1:
                facts.append(('CBD surcharge', 'Applicable surcharge cell is unavailable'))
                return result
            surcharge = _nonnegative(surcharges[0]['amount'])
            result['citations'].append(dict(citation, locator=f"row:CBD ERP hours/col:{entry['band']}"))
        # [rule] fee = (standard base + CBD surcharge) × GST — decimal arithmetic, never floats.
        subtotal = base + surcharge
        gst = (subtotal * gst_percent / 100).quantize(CENT, rounding=ROUND_HALF_UP)
        delivery_fee = (subtotal + gst).quantize(CENT, rounding=ROUND_HALF_UP)
        result['delivery_fee_sgd'] = delivery_fee
        facts.extend([('CBD surcharge', _currency(surcharge)), ('GST on delivery charge', _currency(gst)),
                      ('Calculated delivery charge including GST', _currency(delivery_fee))])
        expected_cod = inputs.get('expected_cod')
        # [honest] a collected COD amount is required before any handling-charge calculation.
        if expected_cod is None or _nonnegative(expected_cod) > 0:
            facts.append(('COD handling', 'A collected amount is required to calculate the handling charge'))
        return result
    except (OSError, KeyError, TypeError, ValueError, AttributeError, InvalidOperation):
        card.update(status='failed', summary='The rate card or the required pricing evidence could not be verified.', facts=[])
        result.update(citations=[], versions={}, delivery_fee_sgd=None, expected_cod=None, cod_handling=None)
        return result
