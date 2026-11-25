"""Guide outcomes for failed delivery, item missing and damaged/thrown parcels."""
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


class GuideProvider:
    """Serves one v1 order end to end with a configurable delivery outcome."""

    def __init__(self, number, outcome='DELIVERED', created='2026-01-14', promised='2026-01-17'):
        self.number = number
        self.outcome = outcome
        self.created = created
        self.promised = promised
        self.version = 'batch1'

    def resolve(self, text):
        return {'status': 'found', 'source_version': self.version, 'received_date': '2026-03-04',
                'candidates': [self._candidate()]}

    def revalidate(self, version, received, identity):
        return self.resolve('')

    def _candidate(self):
        return {'system_version': 'v1', 'order_id': self.number, 'created': self.created,
                'promised_date': self.promised,
                'citation': {'type': 'sql', 'source_id': 'sql:orders', 'ref': 'orders',
                             'locator': 'order:row',
                             'record_key': {'system_version': 'v1', 'order_id': self.number}}}

    def order_evidence(self, system_version, order_id):
        return {'status': 'not_found', 'zone': None, 'driver_code': None, 'citations': []}

    def delivery_history(self, system_version, order_id):
        identity = {'system_version': 'v1', 'order_id': self.number}
        return {'status': 'found',
                'delivery': {'delivered_time': '2026-01-17T11:30:00', 'outcome': self.outcome,
                             'was_late': False},
                'driver': {'driver_id': 9, 'driver_code': 'DRV009'},
                'citations': [
                    {'source_id': 'sql:deliveries', 'type': 'sql', 'ref': 'merlion_express.deliveries',
                     'locator': 'system_version/order_id/latest', 'record_key': identity},
                    {'source_id': 'sql:drivers', 'type': 'sql', 'ref': 'merlion_express.drivers',
                     'locator': 'driver_id', 'record_key': {'driver_id': 9}},
                ]}

    def rate_inputs(self, system_version, order_id):
        return {'identity': {'system_version': 'v1', 'order_id': self.number},
                'order_date': date(2026, 1, 14), 'weight_kg': Decimal('3.00'),
                'expected_cod': Decimal('0.00'), 'price_zone': 'Central', 'in_cbd': False,
                'delivered_time': datetime(2026, 1, 17, 11, 30)}


def build_evidence(tmp_path, pod_number=None, remarks=None, outcome_note=None):
    """Self-contained publication: rate card, optional POD record, guide chunks."""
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
        'notes': {'gst_pct': 9, 'gst_included': False, 'cod_handling': {'pct': 1.5, 'min': 2.0}},
    }), encoding='utf-8')

    manifest = {'files': [{'ref': rate_ref, 'sha256': rate_digest, 'status': 'ok'}]}
    pod_record = None
    if pod_number is not None:
        pod_ref = f'data/images/POD_v1_{pod_number}.jpg'
        pod_image = root / pod_ref
        pod_image.parent.mkdir(parents=True, exist_ok=True)
        pod_image.write_bytes(b'synthetic pod image')
        pod_digest = hashlib.sha256(pod_image.read_bytes()).hexdigest()
        pod_record = {'source_id': f'pod:v1:{pod_number}', 'source_system': 'v1', 'order_id': pod_number,
                      'image_ref': pod_ref, 'image_sha256': pod_digest, 'status': 'ok', 'flags': [],
                      'extraction': {'status': 'ok'},
                      'fields': {'delivered_at': {'value': '2026-01-02T10:00:00', 'confidence': 'high'},
                                 'driver_code': {'value': 'DRV001', 'confidence': 'high'},
                                 'remarks': {'value': remarks, 'confidence': 'high'} if remarks else None}}
        manifest['files'].append({'ref': pod_ref, 'sha256': pod_digest, 'status': 'ok'})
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

    def chunk(category, complaint_type, resolution):
        return {'source_id': f'policy:guide:{category}', 'text': resolution, 'heading': complaint_type,
                'email_categories': [category], 'guide_version': 'v2', 'authority': 'Client Q02',
                'fields': {'Complaint type': complaint_type, 'Resolution': resolution},
                'ref': guide_ref, 'locator': 'sheet:Resolution Guide|row:9'}

    chunks = [
        chunk('missing_item', 'Item missing',
              'Box sealed at POD: reject, refer to merchant. Box opened: investigate, goodwill voucher up to $20'),
        chunk('thrown_over_gate', 'Damaged / thrown parcel',
              'With photo: refund item value up to $150. No photo: goodwill voucher up to $30'),
        chunk('cod_wrong', 'COD overcharge',
              'Refund only the difference after the rate-card COD handling fee. Never refund the claimed figure without checking'),
        chunk('late', 'Late delivery',
              '< 2 days late: apology only. 2+ days late: refund delivery fee paid (rate card, incl. GST)'),
    ]
    (out / 'policy_chunks.jsonl').write_text('\n'.join(json.dumps(c) for c in chunks), encoding='utf-8')
    (out / 'emails.jsonl').write_text('', encoding='utf-8')
    return service, chunks, guide_ref


EMAILS = {
    'failed': 'From: a@x.invalid\nSubject: delivery\n\nDelivery failed, nobody came. Order {number}.',
    'missing_sealed': 'From: a@x.invalid\nSubject: item\n\nItem missing from parcel, order {number}. I paid for it.',
    'missing_opened': 'From: a@x.invalid\nSubject: item\n\nItem missing, the box was opened. Order {number}.',
    'damaged': 'From: a@x.invalid\nSubject: damaged\n\nParcel thrown over the gate, damaged. Order {number}.',
}


class GuideOutcomeTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name)

    def run_flow(self, key, number, outcome='DELIVERED', pod_number=None, remarks=None):
        service, chunks, guide_ref = build_evidence(self.root, pod_number=pod_number, remarks=remarks)
        provider = GuideProvider(number, outcome=outcome)
        chunk_for = next(c for c in chunks if c['email_categories'][0] == {
            'failed': 'cod_wrong', 'missing_sealed': 'missing_item', 'missing_opened': 'missing_item',
            'damaged': 'thrown_over_gate'}[key])
        from unittest.mock import patch
        with TestClient(create_app(provider, str(self.root / 's.db'), evidence_service=service)) as client:
            with patch('backend.api_service.evidence.policy.parse_policy_file',
                       return_value=([chunk_for], {})):
                return client.post('/api/complaints', json={
                    'email_text': EMAILS[key].format(number=number)}).json()

    def test_failed_delivery_recommends_redeliver_with_attempt_caveat(self):
        result = self.run_flow('failed', 29816, outcome='FAILED_ATTEMPT')
        rec = result['recommendation']
        self.assertIsNotNone(rec)
        self.assertEqual(rec['action'], 'Re-deliver')
        self.assertIn('S$3.00 re-attempt fee', rec['summary'])
        self.assertIn('attempt count cannot be checked', rec['rationale'])
        self.assertIsNone(result['abstention'])

    def test_item_missing_sealed_is_rejected(self):
        result = self.run_flow('missing_sealed', 20095, pod_number=20095,
                               remarks='Box left sealed at the door')
        rec = result['recommendation']
        self.assertEqual(rec['action'], 'Reject')
        self.assertIn('box sealed', rec['summary'])
        self.assertIn('merchant', rec['summary'])
        # [cite] client Q43 confirms the sealed-reject split.
        self.assertIn('client:Q43', [c['source_id'] for c in result['citations']])
        self.assertIsNone(result['abstention'])

    def test_item_missing_opened_recommends_capped_voucher(self):
        result = self.run_flow('missing_opened', 20095, pod_number=20095,
                               remarks='Box opened, contents visible')
        rec = result['recommendation']
        self.assertEqual(rec['action'], 'Compensate')
        self.assertIsNone(rec['amount_sgd'])
        self.assertIn('up to S$20', rec['summary'])
        self.assertIn('does not set the voucher amount', rec['summary'])
        # [cite] the client's Q43 addition: opened slip → investigate, voucher ≤ $20.
        self.assertIn('client:Q43', [c['source_id'] for c in result['citations']])

    def test_item_missing_without_slip_is_referred(self):
        result = self.run_flow('missing_sealed', 29816)
        ref = result['referral']
        self.assertIsNotNone(ref)
        self.assertIsNone(result['recommendation'])
        self.assertIn('POD remark', ref['summary'])
        self.assertIn('no readable slip', ref['summary'])

    def test_damaged_with_slip_note_recommends_capped_voucher(self):
        result = self.run_flow('damaged', 20095, pod_number=20095,
                               remarks='Parcel damaged, left with the concierge')
        rec = result['recommendation']
        self.assertEqual(rec['action'], 'Compensate')
        self.assertIn('up to S$30', rec['summary'])
        # [cite] client Q43 confirms the no-slip-photo split.
        self.assertIn('client:Q43', [c['source_id'] for c in result['citations']])
        self.assertIsNone(result['abstention'])

    def test_damaged_without_slip_is_referred(self):
        result = self.run_flow('damaged', 29816)
        ref = result['referral']
        self.assertIsNotNone(ref)
        self.assertIn('no readable slip', ref['summary'])

    def test_damaged_slip_clean_shows_conflict_and_refers(self):
        result = self.run_flow('damaged', 20095, pod_number=20095,
                               remarks='Delivered in good condition')
        conflict = next(c for c in result['conflicts'] if c['field'] == 'parcel condition')
        self.assertEqual(conflict['values'][0]['value'], 'Damaged / thrown')
        self.assertIn('No damage noted', conflict['values'][1]['value'])
        ref = result['referral']
        self.assertIsNotNone(ref)
        self.assertIn('CS requests the customer', ref['summary'])


if __name__ == '__main__':
    unittest.main()
