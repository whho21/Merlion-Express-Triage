"""Search runs online (team decision 24 Nov): an index built with the API model is used by the live API.

No network and no spend: the API embedding call is replaced by a word-hashing fake.
"""
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend.api_service.evidence import EvidenceService
from backend.unstructured import llm, vector_index
from backend.unstructured.emails import parse_email_file

DIM = 256


def fake_vector(text):
    vec = [0.0] * DIM
    for word in text.lower().replace('.', ' ').split():
        vec[int(hashlib.md5(word.encode()).hexdigest(), 16) % DIM] += 1.0
    return vec


def fake_embed_texts(texts, **kwargs):
    fake_embed_texts.calls.append((list(texts), kwargs))
    return [fake_vector(t) for t in texts], {'prompt_tokens': len(texts), 'completion_tokens': 0}


@unittest.skipUnless(vector_index.HAVE_FAISS, 'faiss-cpu/numpy not installed')
class OnlineIndexTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.out = self.root / 'output'
        self.out.mkdir()
        self.service = EvidenceService(self.out, self.root)
        self.identity = {'system_version': 'v1', 'order_id': 99999}
        vector_index._CACHE.clear()
        self.addCleanup(vector_index._CACHE.clear)
        fake_embed_texts.calls = []
        # Two verified emails for the same order. Without ranking the newest comes first (the thrown one);
        # ranked for a late complaint, the late one must come first.
        records, entries = [], []
        for name, day, subject, body in [('late', '02', 'Late', 'Order V1-99999 is late, late again.'),
                                         ('thrown', '03', 'Thrown', 'Driver threw my parcel over the gate, order V1-99999.')]:
            path = self.root / 'data' / 'emails' / f'{name}.txt'
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(f'From: person@example.invalid\nTo: support@example.invalid\n'
                            f'Date: Mon, {day} Jan 2023 10:00:00 +0000\nSubject: {subject}\n\n{body}', encoding='utf-8')
            record, entry = parse_email_file(path, self.root / 'data')
            records.append(record)
            entries.append(entry)
        (self.out / 'emails.jsonl').write_text(''.join(json.dumps(r) + '\n' for r in records), encoding='utf-8')
        (self.out / 'policy_chunks.jsonl').write_text('', encoding='utf-8')
        (self.out / 'manifest.json').write_text(json.dumps({'files': entries}), encoding='utf-8')

    def online(self):
        cfg = {'api_key': 'test-key', 'base_url': 'http://unused', 'model': 'm', 'embed_model': None}
        return patch.object(llm, 'settings', return_value=cfg), patch.object(llm, 'embed_texts', side_effect=fake_embed_texts)

    def related_email_refs(self):
        result = self.service.gather(self.identity, 'late')
        card = result['evidence'][2]
        self.assertEqual(card['status'], 'found')
        by_n = {c['n']: c['ref'] for c in result['citations']}
        return [Path(by_n[n]).stem for n in card['citations']]

    def test_without_an_index_the_exact_order_is_kept(self):
        self.assertFalse(self.service.index_available())
        self.assertEqual(self.related_email_refs(), ['thrown', 'late'])

    def test_online_index_is_reported_and_ranks_the_related_emails(self):
        settings, embed = self.online()
        with settings, embed:
            embedder, model = vector_index.make_embedder(self.out, tool='embed_index')
            vector_index.build(self.out, model=model, embedder=embedder)
            self.assertEqual(model, 'text-embedding-3-small')
            self.assertTrue(self.service.index_available())
            self.assertEqual(self.related_email_refs(), ['late', 'thrown'])  # the late email first for a late complaint
        query_calls = [(texts, kw) for texts, kw in fake_embed_texts.calls if kw.get('tool') == 'embed_query']
        # Only the allowlisted category leaves the machine, never the complaint text.
        self.assertEqual([texts for texts, _ in query_calls], [['late']])
        self.assertEqual(query_calls[0][1]['max_attempts'], 1)
        spend = [json.loads(line) for line in (self.out / 'spend_log.jsonl').read_text(encoding='utf-8').splitlines()]
        self.assertEqual([row['tool'] for row in spend], ['embed_query'])

    def test_where_is_parcel_is_searched_with_the_natural_phrase(self):
        # 24 Nov check on the real online index: the bare words "where is parcel" rank item-missing emails first.
        settings, embed = self.online()
        with settings, embed:
            embedder, model = vector_index.make_embedder(self.out, tool='embed_index')
            vector_index.build(self.out, model=model, embedder=embedder)
            self.service.gather(self.identity, 'where_is_parcel')
        sent = [texts for texts, kw in fake_embed_texts.calls if kw.get('tool') == 'embed_query']
        self.assertEqual(sent, [['where is my parcel']])

    def test_online_failure_keeps_the_exact_order(self):
        settings, embed = self.online()
        with settings, embed:
            embedder, model = vector_index.make_embedder(self.out, tool='embed_index')
            vector_index.build(self.out, model=model, embedder=embedder)
        cfg = {'api_key': 'test-key', 'base_url': 'http://unused', 'model': 'm', 'embed_model': None}
        with patch.object(llm, 'settings', return_value=cfg), \
                patch.object(llm, 'embed_texts', side_effect=llm.LLMError('NETWORK', 'down')):
            self.assertEqual(self.related_email_refs(), ['thrown', 'late'])


if __name__ == '__main__':
    unittest.main()
