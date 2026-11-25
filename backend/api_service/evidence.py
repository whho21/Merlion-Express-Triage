"""Read cached A evidence without ingestion, model calls or unmasked free text."""
from __future__ import annotations

import hashlib
import json
import logging
import re
import time
from datetime import datetime
from pathlib import Path, PurePosixPath

from backend.unstructured import conflicts, emails, llm, pod, policy, search, vector_index
from .service import request_trace, session_trace

# Logic tags: [rule] client/guide business check · [cite] numbered citation added · [guard] refusal/PII/privacy boundary · [honest] abstain/limit/unknown · [tz] timezone assumption or conversion · [integrity] source/identity verification · [bound] size/timeout limits · [trace] telemetry
ROOT = Path(__file__).resolve().parents[2]
CATEGORIES = {'late', 'wrong_address', 'missing_item', 'where_is_parcel',
              'cod_wrong', 'thrown_over_gate', 'corporate', 'compliment'}
log = logging.getLogger('merlion.api')


class EvidenceService:
    """Project safe facts and retain logical locators plus source fingerprints.

    Missing artifacts and failed extraction are failed dependencies. An existing,
    valid published file with no matching record is a genuine not-found outcome.
    Free-text receiver names, remarks and policy snippets are deliberately withheld.
    """

    def __init__(self, out_dir=None, source_root=None):
        self.root = Path(source_root or ROOT).resolve()
        self.out_dir = Path(out_dir or self.root / 'output' / 'unstructured')

    def index_available(self):
        """True when the search index loads and can be queried: a local index, or a paid-model index with a key set."""
        try:
            index = vector_index.load(self.out_dir)
        except (OSError, ValueError, TypeError, KeyError, vector_index.VectorUnavailable):
            return False
        if vector_index.is_local(index.meta.get('embed_model', '')):
            return True
        # [honest] a paid-model index cannot be queried without the key, so it is not reported as available.
        return bool(llm.settings(vector_index.REPO_ROOT)['api_key'])

    @staticmethod
    # [bound] artifact size caps (8 MB default, 25 MB for original sources).
    def _bytes(path, limit=8_000_000):
        with path.open('rb') as stream:
            raw = stream.read(limit + 1)
        if len(raw) > limit:
            raise ValueError('artifact size')
        return raw

    def _json(self, name):
        return json.loads(self._bytes(self.out_dir / name))

    def _manifest(self, name):
        manifest = self._json(name)
        if (not isinstance(manifest, dict) or not isinstance(manifest.get('files'), list)
                or any(not isinstance(entry, dict) for entry in manifest['files'])):
            raise ValueError('manifest')
        return manifest

    def _records(self, name):
        records = [json.loads(line) for line in self._bytes(self.out_dir / name).splitlines() if line.strip()]
        # [bound] record-list bounds keep published artifacts reviewable.
        if len(records) > 1000 or any(not isinstance(record, dict) for record in records):
            raise ValueError('artifact records')
        return records

    def _fingerprints(self):
        versions = {}
        for name in ('pod_records.jsonl', 'image_manifest.json', 'policy_chunks.jsonl', 'emails.jsonl', 'manifest.json'):
            try:
                versions[name] = hashlib.sha256(self._bytes(self.out_dir / name)).hexdigest()
            except (OSError, ValueError):
                versions[name] = 'unavailable'
        return versions

    def _verify_source(self, ref, manifest, versions):
        """Resolve repo-relative evidence only inside data/, including symlink checks."""
        if not isinstance(ref, str) or '\\' in ref:
            raise ValueError('source ref')
        logical = PurePosixPath(ref)
        if logical.is_absolute() or not logical.parts or logical.parts[0] != 'data' or '..' in logical.parts:
            raise ValueError('source ref')
        path = (self.root / logical).resolve()
        if not path.is_relative_to((self.root / 'data').resolve()):
            raise ValueError('source root')
        entries = [entry for entry in manifest.get('files', []) if entry.get('ref') == ref]
        if len(entries) != 1 or entries[0].get('status') == 'failed':
            raise ValueError('source manifest')
        # [integrity] the cited source must hash-match the published manifest.
        digest = hashlib.sha256(self._bytes(path, limit=25_000_000)).hexdigest()
        if digest != entries[0].get('sha256'):
            raise ValueError('source changed')
        versions[ref] = digest

    @staticmethod
    def _card(key, status, summary, facts=None, citations=None):
        return {'key': key, 'title': {'pod': 'Proof of delivery (POD)', 'policy': 'Resolution Guide', 'emails': 'Related emails'}[key],
                'status': status, 'summary': summary, 'facts': facts or [], 'citations': citations or []}

    def _policy(self, category, number, versions):
        if category not in CATEGORIES:
            return self._card('policy', 'not_found', 'No verified policy category has been selected.'), []
        manifest = self._manifest('manifest.json')
        self._records('policy_chunks.jsonl')  # Bound and validate artifacts before A reads them.
        # [rule] Exact category path avoids the reviewed category-plus-unrelated-query bug.
        result = search.search_policy(category=category, out_dir=self.out_dir)
        if result['status'] == 'failed':
            return self._card('policy', 'failed', 'Resolution Guide evidence is unavailable.'), []
        if result['status'] == 'not_found':
            return self._card('policy', 'not_found', 'The Resolution Guide has no rule for this category.'), []
        hits = result.get('data')
        if not isinstance(hits, list) or not hits:
            raise ValueError('policy result')
        citations = []
        for hit in hits:
            citation = hit['citation']
            self._verify_source(citation['ref'], manifest, versions)
            if not re.fullmatch(r'sheet:Resolution Guide\|row:[1-9][0-9]*', citation['locator']):
                raise ValueError('guide locator')
            if not re.fullmatch(r'policy:[A-Za-z0-9_.:-]+', citation['source_id']):
                raise ValueError('guide source')
            original, _ = policy.parse_policy_file(self.root / citation['ref'], self.root / 'data')
            verified = [chunk for chunk in original if chunk.get('source_id') == citation['source_id']
                        and chunk.get('locator') == citation['locator']
                        and chunk.get('fields') == hit.get('fields')
                        and category in chunk.get('email_categories', [])]
            # [integrity] the cited guide row must match the published chunk exactly.
            if len(verified) != 1:
                raise ValueError('guide content')
            citations.append({'n': number + len(citations), 'source_id': citation['source_id'],
                              'type': 'document', 'ref': citation['ref'], 'locator': citation['locator'],
                              'record_key': None, 'label': 'Resolution Guide rule'})
        card = self._card('policy', 'found',
                          'A cited Resolution Guide rule is available.',
                          citations=[entry['n'] for entry in citations])
        # Internal allowlisted signal only; never expose raw guide text.
        # [rule] allowlisted signal: the guide's 2+ days refund rule (checked in code).
        card['_late_apology'] = (category == 'late' and len(hits) == 1 and
            hits[0].get('fields', {}).get('Resolution') == '< 2 days late: apology only. 2+ days late: refund delivery fee paid (rate card, incl. GST)' and
            hits[0].get('fields', {}).get('Check first') == 'Delivered date vs promised date' and
            hits[0].get('fields', {}).get('Limit / approval') == 'Agent')
        return card, citations

    def _pod(self, identity, number, versions):
        records = self._records('pod_records.jsonl')
        manifest = self._manifest('image_manifest.json')
        matching = [record for record in records if record.get('source_system') == identity['system_version']
                    and record.get('order_id') == identity['order_id']]
        if len(matching) > 1:
            raise ValueError('duplicate identity')
        # Keep A's lookup and identity rules; do not reuse another system's card.
        result = pod.find_pod(records, identity['system_version'], identity['order_id'])
        if result['status'] == 'not_found':
            return self._card('pod', 'not_found', 'No POD on file for this order in the supplied dataset.'), [], None
        record = result['data']
        if record.get('status') == 'failed' or record.get('extraction', {}).get('status') == 'failed':
            return self._card('pod', 'failed', 'POD extraction failed; no usable observation is available.'), [], None
        self._verify_source(record['image_ref'], manifest, versions)
        if (record['source_id'] != f"pod:{identity['system_version']}:{identity['order_id']}"
                or record.get('image_sha256') != versions[record['image_ref']]):
            raise ValueError('pod source')
        fields = record.get('fields', {})
        facts, citations = [], []
        for field, label in [('delivered_at', 'Observed delivery time'), ('driver_code', 'Observed driver')]:
            observation = fields.get(field, {})
            value = observation.get('value')
            # [guard] only high/medium-confidence observations are cited.
            if observation.get('confidence') not in ('high', 'medium') or not isinstance(value, str):
                continue
            if field == 'delivered_at':
                datetime.fromisoformat(value)
                if not re.fullmatch(r'[0-9TZ:+. -]+', value):
                    raise ValueError('delivery time')
            elif not re.fullmatch(r'DRV[0-9]{3}', value):
                raise ValueError('driver code')
            citation_number = number + len(citations)
            citations.append({'n': citation_number, 'source_id': record['source_id'], 'type': 'image',
                              'ref': record['image_ref'], 'locator': f'field:{field}',
                              'record_key': identity, 'label': label})
            facts.append([label, value])
        # [honest] extraction flags surface as partial, never silently clean.
        status = 'partial' if result['status'] == 'partial' or record.get('flags') or not facts else 'found'
        summary = 'Cached POD observations are available; they do not establish recipient identity.'
        if record.get('flags'):
            summary += ' Extraction uncertainty or conflicting observations require review.'
        card = self._card('pod', status, summary, facts, [entry['n'] for entry in citations])
        cod_on_card = record.get('fields', {}).get('cod_on_card') or {}
        if isinstance(cod_on_card.get('value'), (int, float)) and cod_on_card.get('confidence') in ('high', 'medium'):
            # [rule] client Q20: a readable slip amount is the collected record. This
            # internal signal is popped before persistence and feeds the COD rule.
            card['_cod_on_card'] = {'amount': float(cod_on_card['value']), 'confidence': cod_on_card['confidence']}
        remarks = record.get('fields', {}).get('remarks') or {}
        if isinstance(remarks.get('value'), str) and remarks.get('confidence') in ('high', 'medium'):
            # [rule] client Q20: a readable slip remark is the record; the guide's
            # sealed/opened and damage checks read it. Internal signal, popped before
            # persistence — the free-text remark itself stays withheld (privacy).
            text = remarks['value'].lower()
            card['_pod_remark'] = {'sealed': bool(re.search(r'\bseal', text)),
                                   'opened': bool(re.search(r'\bopen', text)),
                                   'damage': bool(re.search(r'damag|broke|crush|torn|wet|soak', text))}
        # Internal allowlist signal only (like _late_apology); app.py pops it before persistence.
        # [rule] internal POD-vs-order signal drives the Wrong-address rule (issue #46)
        # and the parcel-not-received reject (guide: POD shows delivered → reject).
        # [guard] 'signature' is a presence boolean only — the signature image and the
        # recipient name stay in this record and never surface on any card (Q40b).
        signature = record.get('fields', {}).get('signature') or {}
        checks = {key: bool(value) for key, value in (record.get('validation') or {}).get('matches_sql', {}).items()
                  if key in ('order', 'block', 'postal_code', 'delivered_at', 'driver')}
        checks['signature'] = signature.get('value') == 'present' and signature.get('confidence') in ('high', 'medium')
        card['_pod_checks'] = checks
        return card, citations, record

    def _emails(self, identity, number, versions, category=None):
        # [guard] A number-only lookup cannot distinguish reused v1/v2 IDs. Require a
        # A number-only lookup cannot distinguish reused v1/v2 IDs. Require a
        # single, explicitly system-qualified order in the original source.
        records = self._records('emails.jsonl')
        manifest = self._manifest('manifest.json')
        result = search.search_emails(order_number=str(identity['order_id']), top_k=5,
                                      mode='keyword', out_dir=self.out_dir)
        if result['status'] == 'failed':
            return self._card('emails', 'failed', 'Related emails are unavailable.'), []
        citations = []
        for hit in result.get('data') or []:
            source = hit.get('citation', {})
            matches = [r for r in records if r.get('source_id') == source.get('source_id')
                       and r.get('ref') == source.get('ref')]
            if len(matches) != 1:
                raise ValueError('email identity')
            record = matches[0]
            if record.get('system_hint') != identity['system_version'] or record.get('order_numbers') != [str(identity['order_id'])]:
                continue
            ref = source.get('ref')
            self._verify_source(ref, manifest, versions)
            original, _ = emails.parse_email_file(self.root / ref, self.root / 'data')
            if (original.get('status') == 'failed' or original.get('source_id') != record['source_id']
                    or original.get('system_hint') != identity['system_version']
                    or original.get('order_numbers') != [str(identity['order_id'])]):
                raise ValueError('email source identity')
            locator = source.get('locator')
            match = re.fullmatch(r'body:char:([0-9]+)-([0-9]+)', locator or '')
            if not match:
                raise ValueError('email locator')
            start, end = map(int, match.groups())
            if not 0 <= start <= end <= len(original['body']) or original['body'][start:end] != hit.get('text'):
                raise ValueError('email source changed')
            citations.append({'n': number + len(citations), 'source_id': record['source_id'],
                              'type': 'document', 'ref': ref, 'locator': locator,
                              'record_key': identity, 'label': 'Related email'})
        if not citations:
            return self._card('emails', 'not_found', 'No explicitly system-qualified related email was verified.'), []
        # Rank only already-verified citations, using an allowlisted category (never
        # the email text) and the index, online or local. An absent/stale index or
        # a failed online call leaves the exact order intact.
        # [rule] semantic re-ranking applies only to verified citations when an index exists.
        if category in CATEGORIES:
            try:
                index = vector_index.load(self.out_dir)
                ranked = search.search_emails(query=search.category_query(category),
                    order_number=str(identity['order_id']), top_k=5, mode='vector',
                    out_dir=self.out_dir, embedder=vector_index.query_embedder(index, self.out_dir))
                positions = {hit['citation']['source_id']: i for i, hit in enumerate(ranked.get('data') or [])}
                citations.sort(key=lambda item: positions.get(item['source_id'], len(positions)))
                for offset, citation in enumerate(citations):
                    citation['n'] = number + offset
            except Exception:  # noqa: BLE001
                # [honest] ranking is optional: any failure (index, network, paid model) keeps the
                # exact order and never costs the complaint its verified evidence.
                pass
        return self._card('emails', 'found', 'Related emails were verified for this order; their text is withheld.',
                          citations=[c['n'] for c in citations]), citations

    def gather(self, identity, category=None, start_n=1, claims=None, claim_locators=None):
        if (identity.get('system_version') not in ('v1', 'v2') or
                type(identity.get('order_id')) is not int or identity['order_id'] <= 0):
            raise ValueError('identity')
        identity = {key: identity[key] for key in ('system_version', 'order_id')}
        bundle = {'evidence': [], 'citations': [], 'limitations': [], 'conflicts': [], 'source_versions': {}}
        before = self._fingerprints()
        pod_record = None
        for key, call in [('pod', lambda n: self._pod(identity, n, bundle['source_versions'])),
                          ('policy', lambda n: self._policy(category, n, bundle['source_versions'])),
                          ('emails', lambda n: self._emails(identity, n, bundle['source_versions'], category))]:
            started = time.monotonic()
            try:
                outcome = call(start_n + len(bundle['citations']))
                card, citations = outcome[0], outcome[1]
                if key == 'pod':
                    pod_record = outcome[2]
            except (OSError, ValueError, TypeError, KeyError, AttributeError):
                card, citations = self._card(key, 'failed', 'The cached source could not be verified.'), []
            bundle['evidence'].append(card)
            bundle['citations'].extend(citations)
            log.info('request_id=%s session_id=%s tool=%s status=%s latency_ms=%d',
                     request_trace.get(), session_trace.get(), key, card['status'],
                     int((time.monotonic()-started)*1000))
        # [rule] A's warnings (issue #46): the customer's claims vs the POD card vs the order record.
        # A's warnings (issue #46): the customer's claims vs the POD card vs the order record.
        if pod_record and claims:
            found = conflicts.find_conflicts(pod_record, claims, claim_locators=claim_locators, identity=identity)
            items, cites = conflicts.number_conflicts(found, start_n=start_n + len(bundle['citations']))
            bundle['conflicts'].extend(items)
            bundle['citations'].extend(cites)
        changed = before != self._fingerprints()
        for ref, digest in bundle['source_versions'].items():
            try:
                changed |= hashlib.sha256(self._bytes(self.root / ref, limit=25_000_000)).hexdigest() != digest
            except (OSError, ValueError):
                changed = True
        bundle['source_versions'].update(before)
        # [integrity] sources changed mid-request → fail the cards rather than mix versions.
        if changed:
            bundle['evidence'] = [self._card(key, 'failed', 'Sources changed during the request; retry after publication.')
                                  for key in ('pod', 'policy', 'emails')]
            bundle['citations'] = []
        bundle['limitations'].append('A complete charge breakdown requires verified parcel weight and applicable surcharge, GST and COD inputs.')
        bundle['limitations'].append('Evidence is a saved source snapshot; session recovery does not refresh it.')
        return bundle
