"""Issue #49: two emails pasted in one box are never mixed into one complaint."""
import re

from fastapi.testclient import TestClient

from backend.api_service.app import create_app
from backend.api_service.service import multiple_emails
from backend.api_service.tests.test_api import Provider

EMAIL_069 = ("From: loh.zhi.hao@gmail.com\nTo: support@merlionexpress.sg\n"
             "Date: Sun, 21 Jun 2026 13:59:00 +0800\nSubject: Where is my parcel?!\n\n"
             "I ordered 7 days ago and tracking still say IN_TRANSIT. Order number 30561. "
             "This is ridiculous, my daughter birthday present inside. Call me at 96323710.\n")

EMAIL_009 = ("From: koh.ralph@example.com\nTo: support@merlionexpress.sg\n"
             "Date: Wed, 24 Jun 2026 14:52:00 +0800\nSubject: Late again — third time\n\n"
             "This is the 3rd late delivery this month for my shop (we are corporate account MERL-C-0042). "
             "Orders 25620 and others. If this continues we will switch to your competitor.\n")

# The real paste: the second email starts right after "and also order 23217" on the same line.
MIXED = EMAIL_069.rstrip('\n') + ' and also order 23217 ' + EMAIL_009


class EchoProvider(Provider):
    """Returns v1/v2 candidates for every 5-digit number, so any order can be triaged."""

    def resolve(self, text):
        self.calls += 1
        numbers = list(dict.fromkeys(re.findall(r'\b(\d{5})\b', text)))
        candidates = [{'system_version': version, 'order_id': int(number), 'created': '2026-01-01',
                       'citation': {'type': 'sql', 'source_id': 'sql:orders', 'ref': 'orders', 'locator': 'order:row',
                                    'record_key': {'system_version': version, 'order_id': int(number)}}}
                      for number in numbers for version in ('v1', 'v2')]
        return {'status': 'found' if candidates else 'not_found', 'source_version': self.version,
                'received_date': '2026-06-01', 'candidates': candidates}


def test_multiple_emails_detector():
    assert multiple_emails(EMAIL_069) is None
    assert multiple_emails('no headers at all') is None
    question = multiple_emails(MIXED)
    assert question == 'This box holds 2 emails from 2 senders (21 Jun and 24 Jun). Please triage one email at a time.'


def test_mixed_paste_stops_before_any_lookup(tmp_path):
    provider = Provider()
    with TestClient(create_app(provider, str(tmp_path / 's.db'))) as client:
        result = client.post('/api/complaints', json={'email_text': MIXED}).json()
        assert result['status'] == 'ambiguous'
        assert result['clarification']['question'] == ('This box holds 2 emails from 2 senders '
                                                       '(21 Jun and 24 Jun). Please triage one email at a time.')
        assert result['candidates'] == [] and result['order'] is None
        assert result['citations'] == [] and result['conflicts'] == []
        # No customer details and no corporate evidence card on a paste error.
        assert 'MERL-C' not in result['evidence'].__str__()
        # No structured lookup ran at all.
        assert provider.calls == 0


def test_each_email_alone_is_untouched(tmp_path):
    provider = EchoProvider()
    with TestClient(create_app(provider, str(tmp_path / 's.db'))) as client:
        for text in (EMAIL_069, EMAIL_009):
            result = client.post('/api/complaints', json={'email_text': text}).json()
            assert result['status'] == 'ambiguous'
            assert result['clarification']['question'] == 'Which order is relevant?'
            assert len(result['candidates']) == 2
            assert provider.calls >= 1


def test_reply_with_one_email_retriages_fresh(tmp_path):
    provider = EchoProvider()
    with TestClient(create_app(provider, str(tmp_path / 's.db'))) as client:
        mixed = client.post('/api/complaints', json={'email_text': MIXED}).json()
        assert provider.calls == 0
        # The agent then pastes one real email into the reply box; its own date applies.
        single = client.post('/api/sessions/' + mixed['session_id'] + '/messages',
                             json={'message': EMAIL_069.replace('From: loh.zhi.hao@gmail.com\n', '')}).json()
        assert single['status'] == 'ambiguous'
        assert [c['system_version'] for c in single['candidates']] == ['v1', 'v2']
        assert provider.calls >= 1


def test_two_orders_in_one_email_are_named(tmp_path):
    text = ('Date: Sun, 21 Jun 2026 13:59:00 +0800\nSubject: Two orders\n\n'
            'Problems with orders 12345 and 88888.\n')
    with TestClient(create_app(Provider(), str(tmp_path / 's.db'))) as client:
        result = client.post('/api/complaints', json={'email_text': text}).json()
        assert result['clarification']['question'] == 'This email names 2 orders: 12345, 88888. Which order is relevant?'
        assert len(result['candidates']) == 3


def test_shared_number_keeps_the_plain_question(tmp_path):
    with TestClient(create_app(Provider(), str(tmp_path / 's.db'))) as client:
        result = client.post('/api/complaints', json={'email_text': 'order 12345'}).json()
        assert result['clarification']['question'] == 'Which order is relevant?'
        assert len(result['candidates']) == 2
