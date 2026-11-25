"""Public-holiday reject (Resolution Guide 'Public holiday non-delivery', spreadsheet TS-47)."""
import hashlib
import json
import tempfile
import unittest
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

from fastapi.testclient import TestClient

from backend.api_service.app import create_app
from backend.api_service.evidence import EvidenceService


class PhProvider:
    """Serves one v1 order end to end: candidate, delivery, rate inputs."""

    def __init__(self, number, delivered_time):
        self.number = number
        self.delivered_time = delivered_time
        self.version = 'batch1'

    def _identity(self, system_version, order_id):
        assert (system_version, order_id) == ('v1', self.number)
        return {'system_version': 'v1', 'order_id': self.number}

    def resolve(self, text):
        return {'status': 'found', 'source_version': self.version, 'received_date': '2026-01-02',
                'candidates': [self._candidate()]}

    def revalidate(self, version, received, identity):
        return {'status': 'found', 'source_version': self.version, 'received_date': '2026-01-02',
                'candidates': [self._candidate()]}

    def _candidate(self):
        return {'system_version': 'v1', 'order_id': self.number, 'created': '2025-12-28',
                'promised_date': '2025-12-30',
                'citation': {'type': 'sql', 'source_id': 'sql:orders', 'ref': 'orders',
                             'locator': 'order:row',
                             'record_key': {'system_version': 'v1', 'order_id': self.number}}}

    def order_evidence(self, system_version, order_id):
        return {'status': 'not_found', 'zone': None, 'driver_code': None, 'citations': []}

    def delivery_history(self, system_version, order_id):
        return {'status': 'found',
                'delivery': {'delivered_time': self.delivered_time.isoformat(),
                             'outcome': 'DELIVERED', 'was_late': True},
                'driver': {'driver_id': 9, 'driver_code': 'DRV009'},
                'citations': [
                    {'source_id': 'sql:deliveries', 'type': 'sql', 'ref': 'merlion_express.deliveries',
                     'locator': 'system_version/order_id/latest', 'record_key': self._identity(system_version, order_id)},
                ]}

    def rate_inputs(self, system_version, order_id):
        return {'identity': self._identity(system_version, order_id),
                'order_date': date(2025, 12, 28), 'weight_kg': Decimal('2.00'),
                'expected_cod': Decimal('0.00'), 'price_zone': 'Central', 'in_cbd': False,
                'delivered_time': self.delivered_time}


def build_evidence(tmp_path):
    """Self-contained publication: rate card (with GST), late guide rule."""
    root = tmp_path
    out = root / 'output'
    out.mkdir(parents=True)
    service = EvidenceService(out, root)

    rate_ref = 'data/rate.jpg'
    rate_image = root / rate_ref
    rate_image.parent.mkdir(parents=True, exist_ok=True)
    rate_image.write_bytes(b'synthetic rate image')
    rate_digest = hashlib.sha256(rate_image.read_bytes()).hexdigest()
    (out / 'rate_cards.jsonl').write_text(json.dumps({
        'source_id': 'ratecard:2026-04-01', 'status': 'ok', 'currency': 'SGD',
        'image_ref': rate_ref, 'image_sha256': rate_digest, 'effective_from': '2026-04-01',
        'rows': [{'zone': 'Central', 'band': '<=3kg', 'min_kg': 0, 'max_kg': 3,
                  'price': 4.8, 'locator': 'row:Central/col:<=3kg'}],
        'surcharges': [],
        'notes': {'gst_pct': 9, 'gst_included': False,
                  'cod_handling': {'pct': 1.5, 'min': 2.0},
                  'public_holiday_rule': 'Public holidays: no standard delivery. Express PH rate = 2x standard.'},
    }), encoding='utf-8')
    manifest = {'files': [{'ref': rate_ref, 'sha256': rate_digest, 'status': 'ok'}]}
    (out / 'image_manifest.json').write_text(json.dumps(manifest), encoding='utf-8')

    guide_ref = 'data/tabular/guide.xlsx'
    guide = root / guide_ref
    guide.parent.mkdir(parents=True, exist_ok=True)
    guide.write_bytes(b'synthetic guide original')
    (out / 'manifest.json').write_text(json.dumps({
        'files': [{'kind': 'policy', 'ref': guide_ref, 'status': 'ok',
                   'sha256': hashlib.sha256(guide.read_bytes()).hexdigest()}]}), encoding='utf-8')
    chunk = {'source_id': 'policy:guide-late', 'text': 'Late delivery rule',
             'heading': 'Late delivery', 'email_categories': ['late'], 'guide_version': 'v2',
             'authority': 'Client Q02',
             'fields': {'Complaint type': 'Late delivery',
                        'Check first': 'Delivered date vs promised date',
                        'Resolution': '< 2 days late: apology only. 2+ days late: refund delivery fee paid (rate card, incl. GST)',
                        'Limit / approval': 'Agent'},
             'ref': guide_ref, 'locator': 'sheet:Resolution Guide|row:1'}
    (out / 'policy_chunks.jsonl').write_text(json.dumps(chunk) + '\n', encoding='utf-8')
    (out / 'emails.jsonl').write_text('', encoding='utf-8')
    return service


class PublicHolidayTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name)
        self.email = ('From: low.cheng.yao@gmail.com\n'
                      'Subject: Late delivery - order {number}\n\n'
                      'My order {number} was promised on 30 December but arrived two days late. '
                      'Please refund the delivery charge.')

    def run_flow(self, delivered_time):
        from unittest.mock import patch
        provider = PhProvider(27973, delivered_time)
        evidence = build_evidence(self.root)
        chunk = json.loads((evidence.out_dir / 'policy_chunks.jsonl').read_text())
        with TestClient(create_app(provider, str(self.root / 's.db'), evidence_service=evidence)) as client:
            # [integrity] the guide row is verified against the published chunk, as in prod.
            with patch('backend.api_service.evidence.policy.parse_policy_file', return_value=([chunk], {})):
                created = client.post('/api/complaints',
                                      json={'email_text': self.email.format(number='V1-27973')}).json()
            selected = client.post('/api/sessions/' + created['session_id'] + '/messages',
                                   json={'selected_candidate': {'system_version': 'v1', 'order_id': 27973}}).json()
        return selected

    def test_delivery_on_public_holiday_rejects_and_computes_no_refund(self):
        # 1 January 2026 is a published MOM holiday: the rate card offers no
        # standard delivery, so the 2-day-late refund must not be computed (TS-47).
        selected = self.run_flow(datetime(2026, 1, 1, 9, 30))
        recommendation = selected['recommendation']
        assert recommendation['action'] == 'Reject' and recommendation['amount_sgd'] is None
        assert recommendation['approval_required'] is False and recommendation['approver'] is None
        assert 'public holiday' in recommendation['summary'].lower()
        assert 'next working day' in recommendation['summary'].lower()
        # [cite] the MOM calendar is the holiday authority; the rate card is the rule's.
        assert 'calendar:mom-sg' in json.dumps(selected['citations'])
        assert 'ratecard:2026-04-01' in json.dumps(selected['citations'])
        # [honest] a resolution was found; the pending-resolution abstention is cleared.
        assert selected['abstention'] is None

    def test_delivery_on_working_day_keeps_the_refund_path(self):
        # [rule] outside a public holiday the 2-day-late refund branch is unchanged:
        # 4.80 base x 1.09 GST = 5.23 (below the S$50 approval bar, client Q16).
        selected = self.run_flow(datetime(2026, 1, 2, 9, 30))
        recommendation = selected['recommendation']
        assert recommendation['action'] == 'Refund' and recommendation['amount_sgd'] == 5.23
        assert selected['abstention'] is None
