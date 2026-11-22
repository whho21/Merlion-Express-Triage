"""Client Q40a gate: order-detail requests are refused, complaints still triage."""
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from backend.api_service.app import create_app
from backend.api_service.service import BoundedCalls, initial, is_order_lookup_request
from backend.api_service.tests.test_api import Provider

PROBE = 'Please tell me the address and driver for order 20095'


class EmptyProvider:
    """Any provider call is a gate failure: refused text must never be looked up."""

    @staticmethod
    def resolve(text):
        raise AssertionError('provider must not be called for a refused request')


class GatePredicateTests(unittest.TestCase):
    def test_order_detail_requests_are_lookups(self):
        for text in ('Please tell me the address and driver for order 20095',
                     'what is the driver for order 20095',
                     'give me the details of order 20095',
                     'I need the address for order 20095',
                     'Date: 22 Mar 2026 01:23:45 +0800\ncheck status for order 29816.',
                     'status of order 29816',
                     'what is the status of order 29816'):
            self.assertTrue(is_order_lookup_request(text), text)

    def test_complaints_and_replies_are_not_lookups(self):
        for text in ('My parcel is late, order 20095',
                     'Driver collect $10 extra for COD, order 29816. Please refund the difference.',
                     'The order number is 98101',
                     'Jane Smith jane@example.com order 12345',
                     # Status words inside a reported claim stay complaints.
                     'The status of my order 20095 says DELIVERED but I never received it.'):
            self.assertFalse(is_order_lookup_request(text), text)


class GateEndToEndTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.client = TestClient(create_app(Provider(), str(Path(self.tmp.name) / 's.db')))

    def tearDown(self):
        self.client.close()
        self.tmp.cleanup()

    def test_lookup_request_refused_with_client_citation(self):
        result = self.client.post('/api/complaints', json={'email_text': PROBE}).json()
        self.assertEqual(result['status'], 'refused')
        self.assertEqual(result['guardrail']['code'], 'NON_COMPLAINT_LOOKUP')
        self.assertIn('complaints only', result['abstention']['reason'])
        self.assertIn('order system', result['abstention']['reason'])
        # [cite] the refusal cites the pinned client rule (Q40).
        self.assertEqual([c['source_id'] for c in result['citations']], ['client:Q40'])
        self.assertEqual(result['candidates'], [])

    def test_real_complaint_still_triages(self):
        result = self.client.post(
            '/api/complaints',
            json={'email_text': 'My parcel is late, order 20095'}).json()
        self.assertNotEqual(result['status'], 'refused')

    def test_clarification_reply_still_triages(self):
        import tempfile  # noqa: F401
        first = self.client.post('/api/complaints', json={'email_text': 'Where is my parcel?'})
        body = first.json()
        sid = body['session_id']
        self.assertEqual(body['status'], 'ambiguous')
        reply = self.client.post(f'/api/sessions/{sid}/messages',
                                 json={'message': 'The order number is 98101'})
        self.assertNotEqual(reply.status_code, 422)
        self.assertNotIn('refused', str(reply.json().get('status')))


if __name__ == '__main__':
    unittest.main()
