import hashlib
import json
from datetime import date, datetime
from decimal import Decimal

from backend.api_service.evidence import EvidenceService
from backend.api_service.rates import gather_rate
from backend.unstructured.ratecard import lookup_rate

IDENTITY = {'system_version': 'v2', 'order_id': 99999}


class RateProvider:
    def __init__(self, delivered_time):
        self.delivered_time = delivered_time

    def rate_inputs(self, system_version, order_id):
        assert {'system_version': system_version, 'order_id': order_id} == IDENTITY
        return {
            'identity': IDENTITY,
            'order_date': date(2026, 4, 17),
            'weight_kg': Decimal('3.00'),
            'expected_cod': Decimal('12.00'),
            'price_zone': 'Central',
            'in_cbd': True,
            'delivered_time': self.delivered_time,
        }


def published_rate(tmp_path):
    ref = 'data/rate.jpg'
    image = tmp_path / ref
    image.parent.mkdir()
    image.write_bytes(b'synthetic rate image')
    digest = hashlib.sha256(image.read_bytes()).hexdigest()
    service = EvidenceService(source_root=tmp_path)
    service.out_dir.mkdir(parents=True)
    record = {
        'source_id': 'ratecard:2026-04-01', 'status': 'ok', 'currency': 'SGD',
        'image_ref': ref, 'image_sha256': digest, 'effective_from': '2026-04-01',
        'rows': [{'zone': 'Central', 'band': '<=3kg', 'min_kg': 0, 'max_kg': 3,
                  'price': 4.8, 'locator': 'row:Central/col:<=3kg'}],
        'surcharges': [{'name': 'CBD ERP hours (0730-1900)', 'band': '<=3kg', 'amount': 1.5}],
        'notes': {'gst_pct': 9, 'gst_included': False},
    }
    (service.out_dir / 'rate_cards.jsonl').write_text(json.dumps(record))
    (service.out_dir / 'image_manifest.json').write_text(json.dumps({
        'files': [{'ref': ref, 'sha256': digest, 'status': 'found'}],
    }))
    return service, image, record


def test_rate_cites_components_and_does_not_use_expected_cod_as_cash_paid(tmp_path):
    service, image, _ = published_rate(tmp_path)
    result = gather_rate(RateProvider(datetime(2026, 4, 17, 10)), service, IDENTITY)
    assert result['delivery_fee_sgd'] == Decimal('6.87')
    assert ('CBD surcharge', 'S$1.50') in result['card']['facts']
    assert ('COD handling', 'A collected amount is required to calculate the handling charge') in result['card']['facts']
    assert any(source['source_id'] == 'calendar:mom-sg' for source in result['citations'])
    image.write_bytes(b'changed source')
    failed = gather_rate(RateProvider(datetime(2026, 4, 17, 10)), service, IDENTITY)
    assert failed['card']['status'] == 'failed'
    assert failed['delivery_fee_sgd'] is None and not failed['citations']


def test_observed_public_holiday_and_uncovered_year_withhold_total(tmp_path):
    service, _, _ = published_rate(tmp_path)
    on_holiday = gather_rate(RateProvider(datetime(2026, 6, 1, 10)), service, IDENTITY)
    assert on_holiday['delivery_fee_sgd'] is None
    assert ('Public holiday check', 'No standard delivery under the rate card') in on_holiday['card']['facts']
    later = gather_rate(RateProvider(datetime(2027, 4, 17, 10)), service, IDENTITY)
    assert later['delivery_fee_sgd'] is None
    assert ('Public holiday check', 'Calendar does not cover this year') in later['card']['facts']


def test_authorised_retrospective_card_still_respects_expiry(tmp_path):
    _, _, record = published_rate(tmp_path)
    record['effective_to'] = '2026-06-30'
    before = lookup_rate([record], zone='Central', weight_kg=3, on_date='2026-03-31')
    after = lookup_rate([record], zone='Central', weight_kg=3, on_date='2026-07-01')
    assert before['data']['applied_retrospectively']
    assert after['status'] == 'not_found'


def test_rate_sql_uses_composite_identity_and_returns_only_derived_address_fields():
    from unittest.mock import Mock

    from backend.api_service.sql_provider import MySqlProvider

    connection = Mock()
    cursor = connection.cursor.return_value
    cursor.fetchall.return_value = [
        (date(2026, 4, 17), Decimal('3.00'), Decimal('0'), '1 Example Street, Sentosa',
         datetime(2026, 4, 18, 10)),
    ]
    provider = MySqlProvider(connection_factory=lambda: connection)
    inputs = provider.rate_inputs('v2', 99999)
    assert cursor.execute.call_args.args[1] == ('v2', 99999)
    assert inputs['identity'] == IDENTITY
    assert inputs['price_zone'] == 'Sentosa / Jurong Island'
    assert inputs['in_cbd'] is False
    assert 'Example Street' not in str(inputs)
    cursor.fetchall.return_value *= 2
    assert provider.rate_inputs('v2', 99999) is None
