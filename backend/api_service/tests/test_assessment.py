import json

from fastapi.testclient import TestClient
from backend.api_service.app import create_app
from backend.api_service.tests.test_api import Provider
from backend.api_service import answer


class Evidence:
    def gather(self, identity, category=None, start_n=1, claims=None, claim_locators=None):
        return {'evidence': [{'key': 'policy', 'title': 'Resolution Guide', 'status': 'found',
                 'summary': 'Verified.', 'facts': [], 'citations': [start_n], '_late_apology': True}],
                'citations': [{'n': start_n, 'source_id': 'policy:test', 'type': 'document',
                 'ref': 'data/guide.xlsx', 'locator': 'sheet:Resolution Guide|row:5', 'record_key': None}],
                'limitations': [], 'conflicts': [], 'source_versions': {}}


class LateProvider(Provider):
    delivered = '2026-02-03T12:00:00'
    def resolve(self, text):
        data = super().resolve(text)
        for c in data['candidates']:
            c['promised_date'] = '2026-02-02'
        return data
    def delivery_history(self, version, number):
        return {'status': 'found', 'delivery': {'delivered_time': self.delivered,
                'outcome': 'DELIVERED', 'was_late': True}, 'citations': [
                {'source_id': 'sql:deliveries', 'type': 'sql', 'ref': 'merlion_express.deliveries',
                 'locator': 'system_version/order_id/latest', 'record_key': {'system_version': version, 'order_id': number}}]}


def test_late_rule_and_selection_recovery(tmp_path):
    provider = LateProvider()
    with TestClient(create_app(provider, str(tmp_path / 's.db'), evidence_service=Evidence())) as client:
        result = client.post('/api/complaints', json={'email_text': 'late order V1-12345'}).json()
        assert result['recommendation']['action'] == 'Apology only'
        assert len(result['recommendation']['citations']) >= 3
        sid = result['session_id']
        assert client.get('/api/sessions/' + sid).json()['recommendation'] == result['recommendation']
        unrelated = client.post('/api/sessions/' + sid + '/messages', json={'message': 'What is the weather?'}).json()
        assert unrelated['follow_up_answer'] == answer.PHRASES['abstain'][0]
        decision = client.post('/api/sessions/' + sid + '/messages', json={'message': 'What is the recommendation?'}).json()
        assert decision['follow_up_answer'] == answer.PHRASES['apology'][0]
        initial = client.post('/api/complaints', json={'email_text': 'late order 12345'}).json()
        selected = client.post('/api/sessions/' + initial['session_id'] + '/messages',
                               json={'selected_candidate': {'system_version': 'v1', 'order_id': 12345}}).json()
        assert selected['recommendation']['action'] == 'Apology only'
        provider.delivered = '2026-02-04T12:00:00'
        assert client.post('/api/complaints', json={'email_text': 'late order V1-12345'}).json()['recommendation'] is None


def test_answer_disabled_without_explicit_model(monkeypatch):
    monkeypatch.delenv('CAPSTONE_ANSWER_MODEL', raising=False)
    monkeypatch.setenv('OPENAI_API_KEY', 'synthetic')
    monkeypatch.setattr(answer.urllib.request, 'urlopen', lambda *a, **kw: (_ for _ in ()).throw(AssertionError('network')))
    assert answer.select_answer('apology') == answer.PHRASES['apology'][0]


def test_answer_logs_spend_with_usage(tmp_path, monkeypatch):
    from backend.api_service import answer
    log = tmp_path / 'spend_log.jsonl'
    monkeypatch.setattr(answer, 'SPEND_LOG', log)
    monkeypatch.setenv('CAPSTONE_ANSWER_MODEL', 'gpt-4o-mini')
    monkeypatch.setenv('OPENAI_API_KEY', 'synthetic')
    class Response:
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def read(self, limit):
            return json.dumps({'choices': [{'message': {'content': 'A'}}],
                               'usage': {'prompt_tokens': 21, 'completion_tokens': 3}}).encode()
    monkeypatch.setattr(answer.urllib.request, 'urlopen', lambda *a, **kw: Response())
    assert answer.select_answer('apology') == answer.PHRASES['apology'][0]
    rows = [json.loads(line) for line in log.read_text().splitlines() if line.strip()]
    assert rows and rows[0]['tool'] == 'answer' and rows[0]['model'] == 'gpt-4o-mini'
    assert rows[0]['prompt_tokens'] == 21 and rows[0]['completion_tokens'] == 3
    assert rows[0]['est_cost_usd'] is not None


def test_answer_without_usage_logs_nothing(tmp_path, monkeypatch):
    from backend.api_service import answer
    log = tmp_path / 'spend_log.jsonl'
    monkeypatch.setattr(answer, 'SPEND_LOG', log)
    monkeypatch.setenv('CAPSTONE_ANSWER_MODEL', 'synthetic-model')
    monkeypatch.setenv('OPENAI_API_KEY', 'synthetic')
    class Response:
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def read(self, limit): return b'{"choices":[{"message":{"content":"invented advice"}}]}'
    monkeypatch.setattr(answer.urllib.request, 'urlopen', lambda *a, **kw: Response())
    assert answer.select_answer('apology') == answer.PHRASES['apology'][0]
    assert not log.exists()


def test_answer_sends_only_allowlisted_decision_and_rejects_changed_output(monkeypatch):
    monkeypatch.setenv('CAPSTONE_ANSWER_MODEL', 'synthetic-model')
    monkeypatch.setenv('OPENAI_API_KEY', 'synthetic')
    captured = []
    class Response:
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def read(self, limit): return b'{"choices":[{"message":{"content":"invented advice"}}]}'
    def call(request, timeout):
        captured.append(request.data.decode())
        return Response()
    monkeypatch.setattr(answer.urllib.request, 'urlopen', call)
    assert answer.select_answer('apology') == answer.PHRASES['apology'][0]
    assert 'apology' in captured[0]
    assert 'customer' not in captured[0]
    assert answer.select_answer('private complaint') is None
    assert len(captured) == 1


def test_trace_requires_verified_status_and_real_pod_absence(tmp_path):
    class TraceProvider(Provider):
        def resolve(self, text):
            data = super().resolve(text)
            for candidate in data['candidates']:
                candidate.update(status='DELIVERED', promised_date='2026-02-02')
            return data
        def delivery_history(self, version, number):
            return {'status': 'not_found'}
    class TraceEvidence(Evidence):
        pod_status = 'not_found'
        def gather(self, identity, category=None, start_n=1, claims=None, claim_locators=None):
            bundle = super().gather(identity, category, start_n)
            bundle['evidence'][0]['_late_apology'] = False
            bundle['evidence'].append({'key': 'pod', 'title': 'POD', 'status': self.pod_status,
                                       'summary': 'POD checked.', 'facts': [], 'citations': []})
            return bundle
    evidence = TraceEvidence()
    with TestClient(create_app(TraceProvider(), str(tmp_path / 'trace.db'), evidence_service=evidence)) as client:
        no_claim = client.post('/api/complaints', json={'email_text': 'order V1-12345'}).json()
        assert no_claim['referral'] is None
        claimed = client.post('/api/complaints', json={'email_text': 'I never received order 12345'}).json()
        selected = client.post('/api/sessions/' + claimed['session_id'] + '/messages',
                               json={'selected_candidate': {'system_version': 'v1', 'order_id': 12345}}).json()
        assert selected['referral']['citations']
        # [rule] the deciding fields are stated on the referral (issue #61).
        assert 'Q29' in selected['referral']['rationale']
        assert client.get('/api/sessions/' + claimed['session_id']).json()['referral'] == selected['referral']
        # [honest] a referral is a resolution; the pending-resolution abstention
        # must not sit behind it (issue #61).
        assert selected['abstention'] is None
        evidence.pod_status = 'failed'
        failed = client.post('/api/complaints', json={'email_text': 'I never received order V1-12345'}).json()
        assert failed['referral'] is None


def test_trace_pod_on_file_rejects_and_offers_pod_copy(tmp_path):
    # [rule] Resolution Guide 'Parcel not received': the POD records this order as
    # delivered with a signature → reject + offer the POD copy (spreadsheet TS-52).
    class TraceProvider(Provider):
        def resolve(self, text):
            data = super().resolve(text)
            for candidate in data['candidates']:
                candidate.update(status='DELIVERED', promised_date='2026-02-02')
            return data
    class TraceEvidence(Evidence):
        pod_checks = {'order': True, 'signature': True, 'delivered_at': True, 'driver': True}
        def gather(self, identity, category=None, start_n=1, claims=None, claim_locators=None):
            bundle = super().gather(identity, category, start_n)
            pod_n = start_n + 10
            bundle['evidence'][0]['_late_apology'] = False
            bundle['evidence'].append({'key': 'pod', 'title': 'POD', 'status': 'found',
                                       'summary': 'Cached POD observations are available.', 'facts': [],
                                       'citations': [pod_n], '_pod_checks': dict(self.pod_checks)})
            bundle['citations'].append({'n': pod_n, 'source_id': 'pod:v1:12345', 'type': 'image',
                                        'ref': 'data/images/proof_of_delivery/POD_v1_12345.jpg',
                                        'locator': 'field:delivered_at', 'record_key': None})
            return bundle
    with TestClient(create_app(TraceProvider(), str(tmp_path / 'trace.db'), evidence_service=TraceEvidence())) as client:
        result = client.post('/api/complaints', json={'email_text': 'I never received order V1-12345'}).json()
        recommendation = result['recommendation']
        assert recommendation['action'] == 'Reject' and recommendation['amount_sgd'] is None
        assert recommendation['approval_required'] is False and recommendation['approver'] is None
        # [cite] the offered POD copy is cited: the image ref sits in the citations.
        assert 'data/images/proof_of_delivery/POD_v1_12345.jpg' in json.dumps(result['citations'])
        # [guard] no signature identity claim: the card never exposes who signed (Q40b).
        assert 'signed by' not in recommendation['rationale'].lower()
        # [honest] a resolution was found; the pending-resolution abstention is cleared.
        assert result['abstention'] is None
    # [guard] a POD without a signature does not fire the reject branch either.
    class NoSignatureEvidence(TraceEvidence):
        pod_checks = {'order': True, 'signature': False}
    with TestClient(create_app(TraceProvider(), str(tmp_path / 'trace2.db'), evidence_service=NoSignatureEvidence())) as client:
        result = client.post('/api/complaints', json={'email_text': 'I never received order V1-12345'}).json()
        assert result['recommendation'] is None
        assert result['referral'] is None
        assert result['abstention']['reason'] == 'The available records do not establish a supported resolution.'


def test_lost_order_is_referred_never_priced(tmp_path):
    # [rule] client Q43-4: an order recorded LOST is referred to the client's
    # team — the guide's LOST options need declared value and a receipt, which
    # are not in the data, so no voucher/refund amount is proposed.
    class LostProvider(Provider):
        def resolve(self, text):
            data = super().resolve(text)
            for candidate in data['candidates']:
                candidate.update(status='LOST', promised_date='2026-02-02')
            return data
    with TestClient(create_app(LostProvider(), str(tmp_path / 'lost.db'), evidence_service=Evidence())) as client:
        result = client.post('/api/complaints', json={'email_text': 'I never received order 12345'}).json()
        selected = client.post('/api/sessions/' + result['session_id'] + '/messages',
                               json={'selected_candidate': {'system_version': 'v1', 'order_id': 12345}}).json()
        referral = selected['referral']
        assert referral is not None and selected['recommendation'] is None
        assert 'LOST' in referral['summary']
        # [cite] the confirmed client answer is the authority for the referral.
        assert 'client:Q43' in [c['source_id'] for c in selected['citations']]
        # [honest] a resolution was found; the pending-resolution abstention is cleared.
        assert selected['abstention'] is None


def test_why_follow_up_explains_abstention_from_records(tmp_path):
    # [honest] a 'why' question with no recommendation must explain the abstention
    # from the cited records (delivery vs promise), not a generic 'cannot answer'.
    class EarlyProvider(Provider):
        def resolve(self, text):
            data = super().resolve(text)
            for c in data['candidates']:
                c['promised_date'] = '2026-02-03'
            return data
        def delivery_history(self, version, number):
            return {'status': 'found', 'delivery': {'delivered_time': '2026-02-02T12:00:00',
                    'outcome': 'DELIVERED', 'was_late': False}, 'citations': [
                    {'source_id': 'sql:deliveries', 'type': 'sql', 'ref': 'merlion_express.deliveries',
                     'locator': 'system_version/order_id/latest',
                     'record_key': {'system_version': version, 'order_id': number}}]}
    with TestClient(create_app(EarlyProvider(), str(tmp_path / 's.db'), evidence_service=Evidence())) as client:
        result = client.post('/api/complaints', json={'email_text': 'late order V1-12345'}).json()
        sid = result['session_id']
        client.post('/api/sessions/' + sid + '/messages',
                    json={'selected_candidate': {'system_version': 'v1', 'order_id': 12345}})
        why = client.post('/api/sessions/' + sid + '/messages', json={'message': 'Why this recommendation?'}).json()
        assert why['recommendation'] is None and why['referral'] is None
        answer = why['follow_up_answer']
        assert 'No recommendation' in answer
        assert '2026-02-02' in answer and '2026-02-03' in answer and 'not late' in answer


def test_late_refund_needs_verified_rate_and_approval(tmp_path, monkeypatch):
    from decimal import Decimal
    import backend.api_service.app as app_module
    class ChargeProvider(LateProvider):
        delivered = '2026-02-04T12:00:00'
        def rate_inputs(self, version, number): return {}
    def rate(provider, service, identity):
        return {'card': {'key': 'rate', 'title': 'Rate', 'status': 'found', 'summary': 'Verified.', 'facts': [], 'citations': []},
                'citations': [{'source_id': 'rate:test', 'type': 'image', 'ref': 'data/card.jpg', 'locator': 'row:test', 'record_key': None}],
                'versions': {}, 'delivery_fee_sgd': Decimal('50.01')}
    monkeypatch.setattr(app_module, 'gather_rate', rate)
    with TestClient(create_app(ChargeProvider(), str(tmp_path / 'refund.db'), evidence_service=Evidence())) as client:
        result = client.post('/api/complaints', json={'email_text': 'late order V1-12345'}).json()
        recommendation = result['recommendation']
        assert recommendation['action'] == 'Refund' and recommendation['amount_sgd'] == 50.01
        assert recommendation['approval_required'] and recommendation['approver'] == 'Head of CX'
        assert 'verify payment' in recommendation['summary']
        ids = {c['source_id'] for c in result['citations'] if c['n'] in recommendation['citations']}
        assert {'client:Q14', 'client:Q16', 'rate:test'} <= ids
