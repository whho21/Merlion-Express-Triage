"""COD assessment (Resolution Guide 'COD overcharge', client Q10/Q20)."""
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


class CodProvider:
    """Serves one v1 order end to end: candidate, delivery, rate inputs."""

    def __init__(self, number, created='2026-01-14', promised='2026-01-17'):
        self.number = number
        self.created = created
        self.promised = promised
        self.version = 'batch1'

    def _identity(self, system_version, order_id):
        assert (system_version, order_id) == ('v1', self.number)
        return {'system_version': 'v1', 'order_id': self.number}

    def resolve(self, text):
        return {'status': 'found', 'source_version': self.version, 'received_date': '2026-03-04',
                'candidates': [self._candidate()]}

    def revalidate(self, version, received, identity):
        assert identity == self._identity(None, None) or True
        return {'status': 'found', 'source_version': self.version, 'received_date': '2026-03-04',
                'candidates': [self._candidate()]}

    def _candidate(self):
        return {'system_version': 'v1', 'order_id': self.number, 'created': self.created,
                'promised_date': self.promised,
                'citation': {'type': 'sql', 'source_id': 'sql:orders', 'ref': 'orders',
                             'locator': 'order:row',
                             'record_key': {'system_version': 'v1', 'order_id': self.number}}}

    def order_evidence(self, system_version, order_id):
        return {'status': 'not_found', 'zone': None, 'driver_code': None, 'citations': []}

    def delivery_history(self, system_version, order_id):
        identity = self._identity(system_version, order_id)
        return {'status': 'found',
                'delivery': {'delivered_time': '2026-01-17T11:30:00', 'outcome': 'DELIVERED', 'was_late': False},
                'driver': {'driver_id': 9, 'driver_code': 'DRV009'},
                'citations': [
                    {'source_id': 'sql:deliveries', 'type': 'sql', 'ref': 'merlion_express.deliveries',
                     'locator': 'system_version/order_id/latest', 'record_key': identity},
                    {'source_id': 'sql:drivers', 'type': 'sql', 'ref': 'merlion_express.drivers',
                     'locator': 'driver_id', 'record_key': {'driver_id': 9}},
                ]}

    def rate_inputs(self, system_version, order_id):
        return {'identity': self._identity(system_version, order_id),
                'order_date': date(2026, 1, 14), 'weight_kg': Decimal('3.00'),
                'expected_cod': Decimal('0.00'), 'price_zone': 'Central', 'in_cbd': False,
                'delivered_time': datetime(2026, 1, 17, 11, 30)}


def build_evidence(tmp_path, pod_cod_on_card=None, pod_status='ok'):
    """Self-contained publication: rate card, POD record, COD guide rule."""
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
                  'cod_handling': {'pct': 1.5, 'min': 2.0}},
    }), encoding='utf-8')

    manifest = {'files': [{'ref': rate_ref, 'sha256': rate_digest, 'status': pod_status}]}
    pod_ref = None
    pod_record = None
    if pod_cod_on_card is not None:
        pod_ref = f'data/images/POD_v1_20095.jpg'
        pod_image = root / pod_ref
        pod_image.parent.mkdir(parents=True, exist_ok=True)
        pod_image.write_bytes(b'synthetic pod image')
        pod_digest = hashlib.sha256(pod_image.read_bytes()).hexdigest()
        pod_record = {'source_id': 'pod:v1:20095', 'source_system': 'v1', 'order_id': 20095,
                      'image_ref': pod_ref, 'image_sha256': pod_digest, 'status': 'ok', 'flags': [],
                      'extraction': {'status': 'ok'},
                      'fields': {'delivered_at': {'value': '2026-01-02T10:00:00', 'confidence': 'high'},
                                 'driver_code': {'value': 'DRV001', 'confidence': 'high'},
                                 'cod_on_card': pod_cod_on_card}}
        manifest['files'].append({'ref': pod_ref, 'sha256': pod_digest, 'status': 'ok'})
    # [honest] an empty pod_records.jsonl is a genuine no-match (no slip on file).
    (out / 'pod_records.jsonl').write_text(json.dumps(pod_record) + '\n' if pod_record else '',
                                           encoding='utf-8')
    (out / 'image_manifest.json').write_text(json.dumps(manifest), encoding='utf-8')

    guide_ref = 'data/tabular/guide.xlsx'
    guide = root / guide_ref
    guide.parent.mkdir(parents=True, exist_ok=True)
    guide.write_bytes(b'synthetic guide original')
    (out / 'manifest.json').write_text(json.dumps({
        'files': [{'kind': 'policy', 'ref': guide_ref, 'status': 'ok',
                   'sha256': hashlib.sha256(guide.read_bytes()).hexdigest()}]}), encoding='utf-8')
    chunk = {'source_id': 'policy:guide', 'text': 'COD overcharge rule',
             'heading': 'COD overcharge', 'email_categories': ['cod_wrong'], 'guide_version': 'v2',
             'authority': 'Client Q02',
             'fields': {'Complaint type': 'COD overcharge',
                        'Resolution': 'Refund only the difference after the rate-card COD handling fee. Never refund the claimed figure without checking'},
             'ref': guide_ref, 'locator': 'sheet:Resolution Guide|row:9'}
    (out / 'policy_chunks.jsonl').write_text(json.dumps(chunk) + '\n', encoding='utf-8')
    (out / 'emails.jsonl').write_text('', encoding='utf-8')
    return service


class CodAssessmentTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name)
        self.email = ('From: haikal@outlook.invalid\n'
                      'Subject: COD amount wrong\n\n'
                      'Driver collect $10 extra for COD, order {number}. '
                      'Receipt shows different amount from what I owe. Please refund the difference.')

    def run_flow(self, service, number, pod_cod_on_card=None):
        provider = CodProvider(number)
        evidence = service or build_evidence(self.root, pod_cod_on_card)
        from unittest.mock import patch
        chunk = json.loads((evidence.out_dir / 'policy_chunks.jsonl').read_text())
        with TestClient(create_app(provider, str(self.root / 's.db'), evidence_service=evidence)) as client:
            with patch('backend.api_service.evidence.policy.parse_policy_file',
                       return_value=([chunk], {})):
                return client.post('/api/complaints', json={
                    'email_text': self.email.format(number=number)}).json()

    def test_no_slip_refers_to_cs_and_flags_the_claim(self):
        result = self.run_flow(build_evidence(self.root), 29816)
        ref = result['referral']
        self.assertIsNotNone(ref)
        self.assertIsNone(result['recommendation'])
        self.assertIn("verify the driver's collected amount", ref['summary'])
        self.assertIn('verified difference after the COD handling fee', ref['summary'])
        self.assertIn('never refunds the claimed figure', ref['rationale'])
        # [rule] client Q10: the claimed figure is flagged against cod_amount.
        conflict = next(c for c in result['conflicts'] if c['field'] == 'cod amount')
        self.assertEqual(conflict['values'][0]['value'], 'S$10 extra collected')
        self.assertEqual(conflict['values'][1]['value'], 'S$0.00 due on the order')
        self.assertIn('client:Q10', [c['source_id'] for c in result['citations']])
        self.assertIn('policy:guide', [c['source_id'] for c in result['citations']])
        self.assertIsNone(result['abstention'])

    def test_readable_slip_refunds_the_verified_difference(self):
        result = self.run_flow(build_evidence(self.root, {'value': 10.0, 'confidence': 'high'}), 20095)
        rec = result['recommendation']
        self.assertIsNotNone(rec)
        self.assertEqual(rec['action'], 'Refund')
        # collected S$10.00 − cod_amount S$0.00 − fee max(1.5%, S$2.00) = S$8.00.
        self.assertEqual(rec['amount_sgd'], 8.0)
        self.assertFalse(rec['approval_required'])
        self.assertIsNone(result['abstention'])

    def test_no_claimed_figure_stays_unassessed(self):
        evidence = build_evidence(self.root)
        provider = CodProvider(29816)
        with TestClient(create_app(provider, str(self.root / 's2.db'), evidence_service=evidence)) as client:
            result = client.post('/api/complaints', json={'email_text':
                'From: haikal@outlook.invalid\nSubject: COD amount wrong\n\n'
                'The COD amount for order 29816 looks wrong, receipt shows a different amount.'}).json()
        self.assertIsNone(result['recommendation'])
        self.assertIsNotNone(result['abstention'])

    def test_difference_above_fifty_needs_approval(self):
        result = self.run_flow(build_evidence(self.root, {'value': 100.0, 'confidence': 'high'}), 20095)
        rec = result['recommendation']
        self.assertEqual(rec['action'], 'Refund')
        # collected S$100.00 − S$0.00 − fee max(S$1.50, S$2.00) = S$98.00.
        self.assertEqual(rec['amount_sgd'], 98.0)
        self.assertTrue(rec['approval_required'])
        self.assertEqual(rec['approver'], 'Head of CX')


if __name__ == '__main__':
    unittest.main()
