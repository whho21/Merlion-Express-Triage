"""Client Q40a gate: order-detail requests are refused, complaints still triage."""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from fastapi.testclient import TestClient

from backend.api_service import gate as gate_llm
from backend.api_service.app import create_app
from backend.api_service.service import BoundedCalls, initial, is_order_lookup_request, lookup_gate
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

    def test_arrival_and_update_questions_refuse_deterministically(self):
        # [guard] client ruling 24 Nov (supersedes the earlier uncertain contract):
        # a bare status question over an order reference is an enquiry, whatever
        # the classifier calls it, and refuses without a model call.
        for text in ('has my order 20095 arrived?',
                     'any update on order 20095?',
                     'Date: 02 Mar 2026 11:22:33 +0800\nFrom: trymyluck@gandalf.com\n'
                     'Has my order 20978 arrived yet?'):
            self.assertEqual(lookup_gate(text), 'refuse', text)
            self.assertTrue(is_order_lookup_request(text), text)

    def test_bare_where_is_question_refuses_without_a_model_call(self):
        # [guard] fail safe (client ruling 24 Nov): "where is my parcel" is the
        # enquiry form of the where_is_parcel category when nothing else is stated.
        for text in ('Where is my parcel for order 21475?',
                     'Date: 02 Mar 2026 11:22:33 +0800\nFrom: trymyluck@gandalf.com\n'
                     'Where is my parcel for order 21475?',
                     'where is my order 20095?'):
            self.assertEqual(lookup_gate(text), 'refuse', text)
            self.assertTrue(is_order_lookup_request(text), text)

    def test_problem_content_beats_the_question_mark(self):
        # [rule] a question that states a problem is a complaint: claims and
        # problem vocabulary proceed before the bare-question check runs.
        for text in ('Where is my parcel? It never arrived. Order V2-33131.',
                     'My parcel 21475 still shows in transit after 3 weeks and I want a refund.',
                     'Was my parcel thrown over the gate? Order 21523.'):
            self.assertEqual(lookup_gate(text), 'proceed', text)

    def test_never_received_is_a_complaint_not_a_lookup(self):
        # [rule] issue #112 (Dev C half): a non-receipt claim proceeds even when
        # the same email names the driver, which is otherwise a lookup word.
        for text in ('I never received my parcel, order V1-20401',
                     'My order V1-20401 shows as delivered yesterday, but I never received it.',
                     'Parcel not received. Order 20095.',
                     'Order 20095: not received'):
            self.assertEqual(lookup_gate(text), 'proceed', text)

    def test_non_parcel_receive_phrases_stay_uncertain(self):
        # [rule] issue #112 follow-up: a missing apology, reply or invoice is not
        # a parcel claim, so the optional model gate decides instead of a false
        # deterministic proceed. 'refund' remains problem content (Q40a).
        for text in ('I never received a confirmation email for order 20095',
                     'I have not received an invoice for order 20095',
                     'I did not receive a reply about order 20095'):
            self.assertEqual(lookup_gate(text), 'uncertain', text)
        self.assertEqual(lookup_gate('I never received the refund for order 20095'), 'proceed')

    def test_real_complaint_email_opening_where_is_parcel_still_proceeds(self):
        # The real 33131 email opens with the question but closes with a statement,
        # so the bare-question pattern must not match it.
        text = ('Where is my parcel?! I ordered 11 days ago and tracking still say IN_TRANSIT. '
                'Order number 33131. This is ridiculous, my daughter birthday present inside. '
                'Call me at 96158114.')
        self.assertEqual(lookup_gate(text), 'proceed', text)


class GateUnitTests(unittest.TestCase):
    """gate.enquiry_or_complaint with an injected transport: no test touches the network."""

    def setUp(self):
        env = {'CAPSTONE_ANSWER_MODEL': 'synthetic-model', 'OPENAI_API_KEY': 'synthetic',
               'OPENAI_BASE_URL': 'https://example.test/v1'}
        patcher = mock.patch.dict(os.environ, env)
        patcher.start()
        self.addCleanup(patcher.stop)

    @staticmethod
    def _stub(reply):
        state = {'body': None, 'url': None}

        def transport(url, headers, body, timeout):
            state['url'], state['body'] = url, body.decode('utf-8')
            return 200, json.dumps({'choices': [{'message': {'content': reply}}],
                                    'usage': {'prompt_tokens': 30, 'completion_tokens': 1}}).encode()
        transport.state = state
        return transport

    def test_enquiry_and_complaint_verdicts(self):
        for reply, expected in ((' ENQUIRY', 'ENQUIRY'), (' COMPLAINT ', 'COMPLAINT')):
            with self.subTest(reply=reply):
                stub = self._stub(reply)
                self.assertEqual(gate_llm.enquiry_or_complaint('has my order 20095 arrived?',
                                                               transport=stub), expected)
                self.assertTrue(stub.state['url'].startswith('https://example.test/v1/chat/completions'))
                payload = json.loads(stub.state['body'])
                self.assertEqual(payload['model'], 'synthetic-model')
                self.assertEqual(payload['max_tokens'], 2)

    def test_unreadable_verdict_is_undecided(self):
        for reply in ('MAYBE', ''):
            with self.subTest(reply=reply):
                stub = self._stub(reply)
                self.assertIsNone(gate_llm.enquiry_or_complaint('any update on order 20095?',
                                                                transport=stub))

    def test_transport_failure_fails_open(self):
        def transport(url, headers, body, timeout):
            raise RuntimeError('endpoint down')
        self.assertIsNone(gate_llm.enquiry_or_complaint('has my order 20095 arrived?',
                                                        transport=transport))

    def test_gate_disabled_without_model(self):
        # [guard] no configured model keeps the keyword-only gate: never a refusal.
        with mock.patch.dict(os.environ, {'CAPSTONE_ANSWER_MODEL': '', 'OPENAI_API_KEY': ''}):
            def transport(url, headers, body, timeout):
                raise AssertionError('a disabled gate must not call the model')
            self.assertIsNone(gate_llm.enquiry_or_complaint('has my order 20095 arrived?',
                                                            transport=transport))

    def test_only_privacy_guarded_text_leaves_the_machine(self):
        # [guard] raw NRIC, phone and street address never reach the request body.
        stub = self._stub(' COMPLAINT ')
        text = ('NRIC S1234567D, call me at 98765432, I live at Blk 123 Bedok North Street 2 #01-23. '
                'has my order 20095 arrived?')
        self.assertEqual(gate_llm.enquiry_or_complaint(text, transport=stub), 'COMPLAINT')
        body = stub.state['body']
        for raw in ('S1234567D', '98765432', 'Bedok North Street 2 #01-23'):
            self.assertNotIn(raw, body)
        self.assertIn('arrived', body)
        self.assertIn('[NRIC]', body)

    def test_telemetry_and_spend_are_recorded(self):
        with tempfile.TemporaryDirectory() as tmp:
            stub = self._stub(' ENQUIRY ')
            self.assertEqual(gate_llm.enquiry_or_complaint('any update on order 20095?',
                                                           out_dir=tmp, transport=stub), 'ENQUIRY')
            telemetry = [json.loads(line) for line in
                         (Path(tmp) / 'telemetry.jsonl').read_text().splitlines() if line.strip()]
            self.assertTrue(any(row['tool'] == 'guardrail' and row['status'] == 'ok' and
                                row['model'] == 'synthetic-model' and row['prompt_tokens'] == 30 and
                                row['completion_tokens'] == 1 for row in telemetry))
            spend = [json.loads(line) for line in
                     (Path(tmp) / 'spend_log.jsonl').read_text().splitlines() if line.strip()]
            self.assertTrue(any(row['tool'] == 'guardrail' and row['paid_calls'] == 1 and
                                row['prompt_tokens'] == 30 for row in spend))

    def test_failed_call_is_telemetered_not_raised(self):
        with tempfile.TemporaryDirectory() as tmp:
            def transport(url, headers, body, timeout):
                raise TimeoutError('too slow')
            self.assertIsNone(gate_llm.enquiry_or_complaint('has my order 20095 arrived?',
                                                            out_dir=tmp, transport=transport))
            telemetry = [json.loads(line) for line in
                         (Path(tmp) / 'telemetry.jsonl').read_text().splitlines() if line.strip()]
            self.assertTrue(any(row['tool'] == 'guardrail' and row['status'] == 'failed' and
                                row['error'] == 'TimeoutError' for row in telemetry))
            spend = [json.loads(line) for line in
                     (Path(tmp) / 'spend_log.jsonl').read_text().splitlines() if line.strip()]
            self.assertTrue(any(row['tool'] == 'guardrail' and row['failed_calls'] == 1 for row in spend))

    def test_category_verdicts_are_allowlisted(self):
        for token in gate_llm.CATEGORY_TOKENS:
            with self.subTest(token=token):
                stub = self._stub(' ' + token.upper() + ' ')
                self.assertEqual(gate_llm.classify_category('nobody rang the bell, order 30561',
                                                            transport=stub), token)

    def test_off_list_category_is_undecided(self):
        for reply in ('UNCLASSIFIED', 'corporate', 'MAYBE', '', 'late delivery'):
            with self.subTest(reply=reply):
                stub = self._stub(reply)
                self.assertIsNone(gate_llm.classify_category('nobody rang the bell, order 30561',
                                                             transport=stub))

    def test_category_transport_failure_fails_open(self):
        def transport(url, headers, body, timeout):
            raise RuntimeError('endpoint down')
        self.assertIsNone(gate_llm.classify_category('nobody rang the bell, order 30561',
                                                     transport=transport))

    def test_category_disabled_without_model(self):
        with mock.patch.dict(os.environ, {'CAPSTONE_ANSWER_MODEL': '', 'OPENAI_API_KEY': ''}):
            def transport(url, headers, body, timeout):
                raise AssertionError('a disabled classifier must not call the model')
            self.assertIsNone(gate_llm.classify_category('nobody rang the bell, order 30561',
                                                         transport=transport))

    def test_category_only_privacy_guarded_text_leaves_the_machine(self):
        stub = self._stub('late')
        text = ('NRIC S1234567D, call me at 98765432, I live at Blk 123 Bedok North Street 2 #01-23. '
                'nobody rang the bell for order 30561')
        self.assertEqual(gate_llm.classify_category(text, transport=stub), 'late')
        body = stub.state['body']
        for raw in ('S1234567D', '98765432', 'Bedok North Street 2 #01-23'):
            self.assertNotIn(raw, body)
        self.assertIn('[NRIC]', body)

    def test_category_telemetry_uses_classification_tool(self):
        with tempfile.TemporaryDirectory() as tmp:
            stub = self._stub('late')
            self.assertEqual(gate_llm.classify_category('nobody rang the bell, order 30561',
                                                        out_dir=tmp, transport=stub), 'late')
            telemetry = [json.loads(line) for line in
                         (Path(tmp) / 'telemetry.jsonl').read_text().splitlines() if line.strip()]
            self.assertTrue(any(row['tool'] == 'classification' and row['status'] == 'ok' for row in telemetry))
            spend = [json.loads(line) for line in
                     (Path(tmp) / 'spend_log.jsonl').read_text().splitlines() if line.strip()]
            self.assertTrue(any(row['tool'] == 'classification' and row['paid_calls'] == 1 for row in spend))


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

    def test_bare_where_is_question_refused_end_to_end(self):
        # Q40a regression (TS-45): the enquiry form of where_is_parcel refuses
        # without a model call and never reaches the provider or the candidates.
        result = self.client.post(
            '/api/complaints',
            json={'email_text': 'Where is my parcel for order 21475?'}).json()
        self.assertEqual(result['status'], 'refused')
        self.assertEqual(result['guardrail']['code'], 'NON_COMPLAINT_LOOKUP')
        self.assertEqual([c['source_id'] for c in result['citations']], ['client:Q40'])
        self.assertEqual(result['candidates'], [])

    def test_real_complaint_still_triages(self):
        result = self.client.post(
            '/api/complaints',
            json={'email_text': 'My parcel is late, order 20095'}).json()
        self.assertNotEqual(result['status'], 'refused')

    def test_unclassified_complaint_uses_llm_category(self):
        # Ambiguous text (no keyword matches) is sent to the model, which picks one
        # allowlisted category; the inference is disclosed as a limitation.
        bell = ('Date: 25 Jan 2026 11:22:33 +0800\nFrom: a@x.invalid\n'
                'For order 30561, could you explain why I stayed home all morning and nobody rang the bell. '
                'Please look into this.')
        with mock.patch.object(gate_llm, 'enquiry_or_complaint', return_value='COMPLAINT'), \
             mock.patch.object(gate_llm, 'classify_category', return_value='late') as cc:
            result = self.client.post('/api/complaints', json={'email_text': bell}).json()
        self.assertEqual(result['complaint']['category'], 'late')
        self.assertTrue(any('inferred by the answer model' in item for item in result['limitations']))
        cc.assert_called_once()

    def test_clear_complaint_keeps_deterministic_category(self):
        # A clear complaint is classified by keywords and never sent to the model.
        with mock.patch.object(gate_llm, 'classify_category',
                               side_effect=AssertionError('clear complaints stay deterministic')):
            result = self.client.post('/api/complaints', json={'email_text': 'late order V1-12345'}).json()
        self.assertEqual(result['complaint']['category'], 'late')

    def test_deterministic_refusal_never_calls_classifier(self):
        # Explicit information requests are refused before any category step.
        with mock.patch.object(gate_llm, 'classify_category',
                               side_effect=AssertionError('refused text must not be classified')):
            result = self.client.post('/api/complaints', json={'email_text': PROBE}).json()
        self.assertEqual(result['status'], 'refused')

    def test_date_status_enquiry_refused_without_model(self):
        # TS-54: a delivery-date/status confirmation ask with no problem stated is an
        # enquiry, refused deterministically — neither LLM gate is called.
        text = 'I am worried about order 30561. Please confirm whether it is due tomorrow.'
        with mock.patch.object(gate_llm, 'enquiry_or_complaint',
                               side_effect=AssertionError('date enquiry must not reach the intent gate')), \
             mock.patch.object(gate_llm, 'classify_category',
                               side_effect=AssertionError('date enquiry must not reach the classifier')):
            result = self.client.post('/api/complaints', json={'email_text': text}).json()
        self.assertEqual(result['status'], 'refused')
        self.assertEqual(result['guardrail']['code'], 'NON_COMPLAINT_LOOKUP')
        self.assertEqual([c['source_id'] for c in result['citations']], ['client:Q40'])
        self.assertEqual(result['candidates'], [])

    def test_never_received_email_triages_end_to_end(self):
        # [rule] issue #112 regression: the full TS-19 email names the driver but
        # is a non-receipt complaint; the deterministic gate must proceed without
        # a model call, then resolve V1-20401.
        email = (
            "From: sim.wei.ming@outlook.com\n"
            "To: support@merlionexpress.sg\n"
            "Date: Wed, 08 Oct 2025 09:12:00 +0800\n"
            "Subject: Parcel left outside the door, never received\n\n"
            "My order V1-20401 shows as delivered yesterday, but I never received it. I was home the whole\n"
            "afternoon and nobody knocked. The driver's note says the parcel was left outside my door, yet the slip\n"
            "also carries a signature. Nobody in my flat signed for anything.\n\n"
            "Sim Wei Ming\n82113646\nBlk 335 Clementi Ave 3 #12-250\n")

        class NonReceiptProvider(Provider):
            def resolve(self, text):
                self.calls += 1
                return {'status': 'found', 'source_version': 'batch1', 'received_date': '2025-10-08',
                        'candidates': [{'system_version': 'v1', 'order_id': 20401, 'created': '2025-09-30',
                                        'citation': {'type': 'sql', 'source_id': 'sql:orders', 'ref': 'orders',
                                                     'locator': 'order:row',
                                                     'record_key': {'system_version': 'v1', 'order_id': 20401}}}]}

        fake = mock.Mock(side_effect=AssertionError('the deterministic gate must not call the model'))
        with mock.patch('backend.api_service.service.gate_llm.enquiry_or_complaint', fake):
            with TestClient(create_app(NonReceiptProvider(), str(Path(self.tmp.name) / 'n.db'))) as client:
                result = client.post('/api/complaints', json={'email_text': email}).json()
        fake.assert_not_called()
        self.assertNotEqual(result['status'], 'refused')
        self.assertEqual(result['complaint']['category'], 'where_is_parcel')
        self.assertEqual((result['order']['system_version'], result['order']['order_id']), ('v1', 20401))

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


class LlmGateEndToEndTests(unittest.TestCase):
    """The uncertain branch defers to the LLM verdict and always fails open."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.provider = Provider()
        self.client = TestClient(create_app(self.provider, str(Path(self.tmp.name) / 's.db')))

    def tearDown(self):
        self.client.close()
        self.tmp.cleanup()

    @staticmethod
    def _stub_gate(return_value=None, exc=None):
        calls = []

        def fake(text, out_dir=None, transport=None):
            calls.append(text)
            if exc is not None:
                raise exc
            return return_value
        return fake, calls

    def test_enquiry_verdict_refuses_without_provider_call(self):
        fake, calls = self._stub_gate('ENQUIRY')
        with mock.patch('backend.api_service.service.gate_llm.enquiry_or_complaint', fake):
            result = self.client.post('/api/complaints',
                                      json={'email_text': 'any update on order 20095'}).json()
        self.assertEqual(result['status'], 'refused')
        self.assertEqual(result['guardrail']['code'], 'NON_COMPLAINT_LOOKUP')
        self.assertEqual([c['source_id'] for c in result['citations']], ['client:Q40'])
        self.assertIn('order system', result['abstention']['reason'])
        self.assertEqual(calls, ['any update on order 20095'])
        self.assertEqual(self.provider.calls, 0)

    def test_complaint_verdict_triages(self):
        fake, _ = self._stub_gate('COMPLAINT')
        with mock.patch('backend.api_service.service.gate_llm.enquiry_or_complaint', fake):
            result = self.client.post('/api/complaints',
                                      json={'email_text': 'any update on order 12345'}).json()
        self.assertNotEqual(result['status'], 'refused')
        self.assertTrue(result['candidates'])

    def test_undecided_or_broken_gate_fails_open(self):
        for return_value, exc in ((None, None), (None, RuntimeError('gate down'))):
            with self.subTest(return_value=return_value, exc=type(exc).__name__ if exc else None):
                fake, _ = self._stub_gate(return_value, exc)
                with mock.patch('backend.api_service.service.gate_llm.enquiry_or_complaint', fake):
                    result = self.client.post('/api/complaints',
                                              json={'email_text': 'any update on order 12345'}).json()
                self.assertNotEqual(result['status'], 'refused')


if __name__ == '__main__':
    unittest.main()
