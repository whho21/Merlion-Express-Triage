"""Complaint and persistent-session HTTP API; structured records are injectable."""
from __future__ import annotations

import logging
import copy
import os
import re
import time
from contextlib import asynccontextmanager
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from datetime import date, datetime

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from backend.unstructured.emails import NON_RECEIPT_RE, classify
from .claims import age_disagrees, claimed_order_date, display_status, safe_claims
from .corporate import ESCALATION_THRESHOLD, account_in, apply_escalation, month_of, valid_history
from .evidence import EvidenceService
from .rates import gather_rate
from .rates import CENT
from .answer import PHRASES, select_answer, describe_gps
from .client_rules import citation as client_citation
from . import gps
from . import gate as gate_llm
from .models import ComplaintRequest, ComplaintResult, MessageRequest, WeeklyResult
from .service import BoundedCalls, DependencyError, InvalidComplaintDate, UnavailableProvider, initial, new_id, order_references, refusal, request_trace, session_trace, validate_source, verified_order_fields
from .store import SessionStore
from .weekly import MySqlWeeklySource, UnavailableWeeklySource, WeeklyNotFound, WeeklyUnavailable, validate_week_start

# Logic tags: [rule] client/guide business check · [cite] numbered citation added · [guard] refusal/PII/privacy boundary · [honest] abstain/limit/unknown · [tz] timezone assumption or conversion · [integrity] source/identity verification · [bound] size/timeout limits · [trace] telemetry
log = logging.getLogger('merlion.api')
if not log.hasHandlers():
    log.addHandler(logging.StreamHandler())
log.setLevel(logging.INFO)
ID = re.compile(r'^sess-[0-9a-f]{32}$')


def why_no_resolution(result):
    """[honest] explain an abstention from the cited records, deterministically.

    A 'why' follow-up with no recommendation or referral has no decision to phrase,
    so a generic 'cannot answer' is unhelpful. State the decisive verified facts
    (delivery vs promise, POD status) instead. Facts only — no model, no invention.
    """
    parts = ['No recommendation or referral is supported by the verified records.']
    order = result.order
    delivery = next((c for c in result.evidence if c.key == 'delivery' and c.status == 'found'), None)
    if order is not None and delivery is not None:
        facts = dict(delivery.facts)
        delivered = facts.get('Recorded delivery time (timezone unverified)')
        promised = order.promised_date
        late = facts.get('Recorded late')
        if delivered and promised:
            verdict = {'Yes': 'recorded as late', 'No': 'recorded as not late'}.get(late, 'late flag unavailable')
            parts.append(f'The delivery record shows delivery on {delivered[:10]} against a promise of {promised}, {verdict}.')
    pod = next((c for c in result.evidence if c.key == 'pod'), None)
    if pod is not None and pod.status != 'found':
        parts.append(f'The POD slip is {pod.status}; see the POD card and its citations for the detail.')
    return ' '.join(parts)


def create_app(provider=None, db_path=None, timeout=5, evidence_service=None, weekly_source=None):
    if not 0 < timeout <= 15:
        raise ValueError("timeout must be between 0 and 15 seconds")
    provider = provider or UnavailableProvider()
    store = SessionStore(db_path or os.environ.get('CAPSTONE_SESSION_DB', str(Path('output') / 'api' / 'sessions.sqlite3')))
    calls = BoundedCalls()
    @asynccontextmanager
    async def lifespan(app):
        try:
            yield
        finally:
            calls.close()
    app = FastAPI(title='Merlion Express API', version='0.2.0', lifespan=lifespan)
    app.state.provider, app.state.store = provider, store
    evidence_service = evidence_service or EvidenceService()
    weekly_source = weekly_source or UnavailableWeeklySource()
    frontend_port = int(os.environ.get('CAPSTONE_FRONTEND_PORT', '5173'))
    app.add_middleware(CORSMiddleware, allow_origins=[f'http://127.0.0.1:{frontend_port}', f'http://localhost:{frontend_port}'], allow_methods=['GET', 'POST'], allow_headers=['Content-Type'])

    @app.middleware('http')
    async def telemetry(request: Request, call_next):
        started = time.monotonic()
        request_trace.set(new_id('req'))
        path_session = request.url.path.split('/')[3] if request.url.path.startswith('/api/sessions/') else ''
        session_trace.set(path_session if ID.fullmatch(path_session) else None)
        request.state.trace = {'session_id': session_trace.get()}
        response = await call_next(request)
        # [trace] correlated request telemetry; queries, email text and answers are never logged.
        log.info('request_id=%s session_id=%s method=%s route=%s status=%s latency_ms=%d', request_trace.get(), request.state.trace['session_id'], request.method, getattr(request.scope.get('route'), 'path', 'unmatched'), response.status_code, int((time.monotonic()-started)*1000))
        return response

    # [honest] HTTP errors carry safe messages only; never raw exceptions.
    def error(status, code, message, retryable=False):
        return JSONResponse(status_code=status, content={'request_id': new_id('req'), 'error': {'code': code, 'message': message, 'retryable': retryable}})

    @app.exception_handler(RequestValidationError)
    async def invalid(request, exc):
        return error(422, 'VALIDATION_ERROR', 'The request is invalid.')

    @app.exception_handler(InvalidComplaintDate)
    async def invalid_complaint_date(request, exc):
        return error(422, 'VALIDATION_ERROR', 'Provide one valid email Date header with a numeric timezone and a non-future date.')

    @app.exception_handler(DependencyError)
    async def dependency(request, exc):
        if exc.timeout:
            return error(504, 'DEPENDENCY_TIMEOUT', 'Delivery records could not be checked in time. Please retry.', True)
        return error(503, 'DEPENDENCY_UNAVAILABLE', 'Delivery records could not be checked. Please retry.', True)

    @app.exception_handler(Exception)
    # [guard] unexpected failures return a safe 500; no stack or internals.
    async def unexpected(request, exc):
        return error(500, 'INTERNAL_ERROR', 'The request could not be completed.', True)

    def load(session_id):
        if not ID.fullmatch(session_id):
            return None
        return store.get(session_id)

    def enrich_order(state):
        """Attach cited operational facts only after the order identity is verified."""
        order = state['result']['order']
        if not order or not hasattr(provider, 'order_evidence'):
            return
        identity = {'system_version': order['system_version'], 'order_id': order['order_id']}

        class OrderEvidenceCall:
            def resolve(self, _):
                return provider.order_evidence(identity['system_version'], identity['order_id'])

        try:
            evidence = calls.resolve(OrderEvidenceCall(), '', timeout, tool='order_evidence')
            if not isinstance(evidence, dict) or evidence.get('status') != 'found':
                return
            sources = evidence.get('citations')
            if not isinstance(sources, list):
                return
            # Accept only the provider's known SQL lineage for this identity;
            # the driver citation must correspond to the delivery's driver id.
            # [integrity] every accepted source must carry the expected ref/locator/
            # record_key: provider output is untrusted until it matches this allowlist.
            expected = {
                'sql:orders': ('merlion_express.orders', 'system_version/order_id', identity),
                'sql:deliveries': ('merlion_express.deliveries', 'system_version/order_id/latest', identity),
                'sql:drivers': ('merlion_express.drivers', 'driver_id', {'driver_id': evidence.get('driver_id')}),
            }
            valid = {}
            for source in sources:
                if not isinstance(source, dict) or source.get('source_id') not in expected:
                    continue
                ref, locator, key = expected[source['source_id']]
                if (source.get('type') == 'sql' and source.get('ref') == ref
                        and source.get('locator') == locator and source.get('record_key') == key):
                    valid[source['source_id']] = source
            zone = evidence.get('zone')
            driver = evidence.get('driver_code')
            # [rule] client Q03/Q26: only the five reviewed ops zones publish, and the
            # zone fact cites the orders row it was resolved from (client Q26: agent
            # zones get a 'from case log' marker upstream; SQL zones cite SQL here).
            if isinstance(zone, str) and zone in {'Central', 'East', 'North', 'North-East', 'West'} and 'sql:orders' in valid:
                order['zone'] = zone
            # [integrity] the driver code publishes only when it matches the delivery's
            # stable driver_id lineage (never a name match).
            if (isinstance(driver, str) and re.fullmatch(r'DRV[0-9]+', driver)
                    and type(evidence.get('driver_id')) is int and evidence['driver_id'] > 0
                    and {'sql:deliveries', 'sql:drivers'} <= valid.keys()):
                order['driver_code'] = driver
            needed = set()
            if order['zone']:
                needed.add('sql:orders')
            if order['driver_code']:
                needed.update(('sql:deliveries', 'sql:drivers'))
            citations = state['result']['citations']
            # [cite] only the sources a published fact needs join the numbered list,
            # so every Order-card fact keeps a working citation.
            for source_id in ('sql:orders', 'sql:deliveries', 'sql:drivers'):
                if source_id not in needed:
                    continue
                source = valid[source_id]
                existing = next((c for c in citations if c['source_id'] == source_id and c.get('record_key') == source['record_key']), None)
                if existing is None:
                    existing = dict(source, n=len(citations) + 1)
                    citations.append(existing)
                if existing['n'] not in order['citations']:
                    order['citations'].append(existing['n'])
        except DependencyError:
            # [honest] an unavailable optional lookup leaves the verified order usable.
            state['result']['limitations'].append('Order zone and driver could not be checked.')

    def add_delivery(state, identity):
        result = state['result']
        card = {'key': 'delivery', 'title': 'Delivery record', 'status': 'failed',
                'summary': 'Delivery records could not be checked.', 'facts': [], 'citations': []}
        driver_code = delivered_time = None

        def source_for(sources, source_id, ref, locator, record_key):
            if not isinstance(sources, list):
                return None
            expected = {'source_id': source_id, 'type': 'sql', 'ref': ref,
                        'locator': locator, 'record_key': record_key}
            return next((s for s in sources if isinstance(s, dict)
                         and all(s.get(key) == value for key, value in expected.items())), None)

        class DeliveryCall:
            def resolve(self, _):
                return provider.delivery_history(identity['system_version'], identity['order_id'])

        try:
            data = calls.resolve(DeliveryCall(), '', timeout, tool='delivery_history')
        except DependencyError:
            data = None
        if isinstance(data, dict) and data.get('status') == 'not_found':
            # [honest] no delivery record is its own evidence card state, not a failure.
            card.update(status='not_found', summary='No delivery record was found for this order.')
        elif isinstance(data, dict) and data.get('status') == 'found':
            sources, delivery = data.get('citations'), data.get('delivery')
            source = source_for(sources, 'sql:deliveries', 'merlion_express.deliveries',
                                'system_version/order_id/latest', identity)
            if source and isinstance(delivery, dict):
                citations = result['citations']
                existing = next((c for c in citations if all(c.get(k) == source.get(k)
                                for k in ('source_id', 'type', 'ref', 'locator', 'record_key'))), None)
                if existing is None:
                    existing = dict(source, n=len(citations) + 1)
                    citations.append(existing)
                facts = []
                # [tz] the delivery timestamp is published with its caveat: SGT wall
                # time, unverified against the GPS clock (client Q05).
                value = delivery.get('delivered_time')
                if isinstance(value, str) and re.fullmatch(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}', value):
                    try:
                        datetime.fromisoformat(value)
                    except ValueError:
                        pass
                    else:
                        facts.append(('Recorded delivery time (timezone unverified)', value))
                        delivered_time = value
                # [rule] client Q04: one record per order, latest attempt only; the
                # outcome vocabulary is the export's own.
                value = delivery.get('outcome')
                if isinstance(value, str) and value.upper() in {'DELIVERED', 'FAILED', 'ATTEMPTED', 'FAILED_ATTEMPT', 'RETURNED'}:
                    facts.append(('Recorded outcome', value.upper()))
                value = delivery.get('was_late')
                if type(value) is bool:
                    facts.append(('Recorded late', 'Yes' if value else 'No'))
                card.update(status='found', summary='Latest recorded delivery event; the export does not establish a complete attempt history.', facts=facts, citations=[existing['n']])
                # [integrity] the delivery card's driver publishes only when the code
                # matches the verified order's driver (stable id lineage, never names).
                driver = data.get('driver')
                if isinstance(driver, dict):
                    driver_id, code = driver.get('driver_id'), driver.get('driver_code')
                    valid_id = type(driver_id) is int and driver_id > 0
                    valid_code = isinstance(code, str) and re.fullmatch(r'DRV[0-9]+', code)
                    driver_source = source_for(sources, 'sql:drivers', 'merlion_express.drivers',
                                               'driver_id', {'driver_id': driver_id})
                    if valid_id and valid_code and driver_source and result['order'].get('driver_code') == code:
                        driver_code = code
        result['evidence'].append(card)

        class GpsCall:
            def resolve(self, _):
                # [rule] client Q05: GPS is checked only for the verified order's
                # driver and delivery time; the lookup itself reports the no-driver
                # branch honestly (gps.py).
                return gps.lookup(driver_code, delivered_time)
        try:
            outcome = calls.resolve(GpsCall(), '', timeout, tool='gps')
        except DependencyError:
            outcome = {'status': 'failed', 'summary': 'GPS could not be checked in time or is unavailable.', 'citations': []}
        gps_card = {'key': 'gps', 'title': 'GPS', 'status': outcome['status'], 'summary': outcome['summary'], 'facts': outcome.get('facts', []), 'citations': []}
        if outcome.get('gps'):
            # Chart data: each ping's distance from the closest recorded ping (gps.closest_ping).
            gps_card.update({k: outcome[k] for k in ('gps', 'deliveredAt', 'deliveredIndex', 'reference', 'note') if k in outcome})
            # The model words a template around computed slots; the honest caveat stays.
            gps_card['summary'] = describe_gps(outcome['slots']) + ' ' + outcome['summary']
        for source in outcome['citations']:
            entry = dict(source, n=len(result['citations']) + 1)
            result['citations'].append(entry)
            gps_card['citations'].append(entry['n'])
        if outcome.get('version'):
            state.setdefault('source_versions', {})[outcome['ref']] = outcome['version']
        result['evidence'].append(gps_card)

    def add_evidence(state, identity):
        result = copy.deepcopy(state['result'])
        rate_fee = None
        rate_refs = []
        pod_checks = None
        ph_delivery = None
        email_claims = state.get('email_claims') or {}
        # [rule] evidence + conflicts are gathered at question time from A's verified cached artifacts.
        class EvidenceCall:
            def resolve(self, _):
                # A's block/cash warnings (issue #46): claims vs POD card vs order record.
                return evidence_service.gather(identity, category=state['category'], start_n=len(result['citations']) + 1,
                                               claims=email_claims.get('claims'),
                                               claim_locators=email_claims.get('locators'))
        try:
            bundle = calls.resolve(EvidenceCall(), '', timeout, tool='evidence')
            late_apology = any(card.pop('_late_apology', False) for card in bundle['evidence'])
            pod_cod, pod_remark = None, None
            for card in bundle['evidence']:
                checks = card.pop('_pod_checks', None)
                if checks is not None:
                    pod_checks = checks
                cod = card.pop('_cod_on_card', None)
                if cod is not None:
                    pod_cod = cod
                remark = card.pop('_pod_remark', None)
                if remark is not None:
                    pod_remark = remark
            result['evidence'] = bundle['evidence']
            result['citations'].extend(bundle['citations'])
            result['conflicts'] = bundle['conflicts']
            result['limitations'].extend(bundle['limitations'])
            state['source_versions'] = bundle['source_versions']
            state['result'] = ComplaintResult.model_validate(result).model_dump()
        except Exception:
            late_apology = False
            state['result']['limitations'].append('Cached evidence could not be checked; no resolution can be recommended.')
        add_delivery(state, identity)
        rate = None
        if hasattr(provider, 'rate_inputs'):
            class RateCall:
                def resolve(self, _):
                    return gather_rate(provider, evidence_service, identity)
            try:
                rate = calls.resolve(RateCall(), '', timeout, tool='rate')
                card = rate['card']
                for source in rate['citations']:
                    # [cite] rate-card sources join the numbered citation list.
                    entry = dict(source, n=len(state['result']['citations']) + 1)
                    state['result']['citations'].append(entry)
                    card['citations'].append(entry['n'])
                state['result']['evidence'].append(card)
                state.setdefault('source_versions', {}).update(rate['versions'])
                rate_fee, rate_refs = rate['delivery_fee_sgd'], card['citations']
                # [rule] guide 'Public holiday non-delivery': internal PH-gate signal
                # popped before persistence (mirrors _pod_checks/_cod_on_card).
                ph_delivery = rate.pop('_ph_delivery', None)
            except (DependencyError, KeyError, TypeError, ValueError):
                state['result']['limitations'].append('Rate inputs could not be verified.')
        assess_public_holiday(state, ph_delivery, rate_refs)
        assess_late(state, late_apology, rate_fee, rate_refs)
        assess_trace(state, pod_checks)
        assess_wrong_address(state, pod_checks)
        assess_cod(state, rate, pod_cod)
        assess_failed_delivery(state)
        assess_missing_item(state, pod_remark)
        assess_damaged(state, pod_remark)
        assess_claim_conflicts(state)

    # [cite] client Q&A rule citation — survives only when the pinned answer matches (client_rules).
    def add_client_citation(result, row):
        source = client_citation(row)
        if not source:
            return None
        entry = dict(source, n=len(result['citations']) + 1)
        result['citations'].append(entry)
        return entry['n']

    def assess_public_holiday(state, ph_delivery, rate_refs):
        """Resolution Guide 'Public holiday non-delivery' + rate-card footnote.

        The delivery landed on a Singapore public holiday, where the rate card
        offers no standard delivery (PH delivery is Express at 2x), so the
        late-delivery claim is rejected and the next working day is offered.
        Runs before assess_late so no standard fee refund is ever computed for
        a PH delivery — the apology-only and 2+ day refund branches are both
        preempted (client case log CS-2601-0131 handles it the same way).
        """
        result = state['result']
        if not ph_delivery or not rate_refs or result.get('recommendation') or result.get('referral') or result.get('conflicts'):
            return
        if state.get('category') != 'late':
            return
        guide = next((c for c in result['evidence'] if c['key'] == 'policy' and c['status'] == 'found'), None)
        delivery = next((c for c in result['evidence'] if c['key'] == 'delivery' and c['status'] == 'found'), None)
        order = result.get('order')
        if not guide or not guide['citations'] or not delivery or not order or not delivery['citations'] or not order['citations']:
            return
        facts = dict(delivery['facts'])
        if facts.get('Recorded outcome') != 'DELIVERED':
            return
        try:
            delivered = datetime.fromisoformat(facts['Recorded delivery time (timezone unverified)']).date()
        except (TypeError, ValueError, KeyError):
            return
        # [integrity] the rate gate and the delivery record must agree on the date.
        if ph_delivery.get('date') != delivered.isoformat():
            return
        # [cite] the rule's authority is the rate card (guide: "no standard delivery
        # on PH (rate card)") and the MOM calendar, both inside rate_refs.
        result['recommendation'] = {'action': 'Reject', 'amount_sgd': None,
            'summary': 'Reject the late-delivery claim: the delivery date is a Singapore public holiday, when the rate card offers no standard delivery. Offer the customer the next working day.',
            'rationale': "The recorded delivery date falls on a public holiday and the rate card excludes standard delivery on public holidays (Express PH rate = 2x standard), so the standard late-delivery refund does not apply and no refund amount is computed.",
            'approval_required': False, 'approver': None,
            'citations': list(dict.fromkeys(delivery['citations'] + order['citations'] + rate_refs))}
        # [honest] a resolution was found, so the pending-resolution abstention
        # must not stay behind it (issue #61).
        result['abstention'] = None

    def assess_late(state, guide_verified, rate_fee, rate_refs):
        """Only recommend the guide's apology where both dates and late flag agree."""
        result = state['result']
        if not guide_verified or state.get('category') != 'late' or result.get('conflicts'):
            return
        guide = next((c for c in result['evidence'] if c['key'] == 'policy' and c['status'] == 'found'), None)
        delivery = next((c for c in result['evidence'] if c['key'] == 'delivery' and c['status'] == 'found'), None)
        order = result.get('order')
        if not guide or not delivery or not order or not guide['citations'] or not delivery['citations'] or not order['citations']:
            return
        facts = dict(delivery['facts'])
        if facts.get('Recorded late') != 'Yes' or facts.get('Recorded outcome') != 'DELIVERED':
            return
        try:
            promised = datetime.fromisoformat(order['promised_date']).date()
            delivered = datetime.fromisoformat(facts['Recorded delivery time (timezone unverified)']).date()
        except (TypeError, ValueError, KeyError):
            return
        days = (delivered - promised).days
        if days < 0:
            return
        # [rule] Resolution Guide: 2+ days late → refund delivery fee paid (rate card + GST).
        if days >= 2:
            if rate_fee is None or not rate_refs:
                return
            # [cite] client-answered rules are the approval authority.
            q14, q16 = add_client_citation(result, 'Q14'), add_client_citation(result, 'Q16')
            if q14 is None or q16 is None:
                return
            # [rule] client Q16: refunds above S$50 need Head of CX approval.
            requires_approval = rate_fee > 50
            result['recommendation'] = {'action': 'Refund', 'amount_sgd': float(rate_fee),
                'summary': 'Calculated delivery fee refund; verify payment before acting.',
                'rationale': 'The recorded delivery is at least two calendar days late; the amount uses the verified rate card and applicable GST.',
                'approval_required': requires_approval, 'approver': 'Head of CX' if requires_approval else None,
                'citations': list(dict.fromkeys(guide['citations'] + delivery['citations'] + order['citations'] + rate_refs + [q14, q16]))}
            if requires_approval:
                result['limitations'].append('Head of CX approval is required for a refund above S$50.')
            result['abstention'] = None
            return
        # [rule] Resolution Guide: <2 days late → apology only.
        result['recommendation'] = {'action': 'Apology only', 'amount_sgd': None,
            'summary': 'Apologise for the late delivery.',
            'rationale': 'The recorded late delivery is less than two calendar days after the promised date.',
            'approval_required': False, 'approver': None,
            'citations': list(dict.fromkeys(guide['citations'] + delivery['citations'] + order['citations']))}
        result['abstention'] = None

    def assess_trace(state, pod_checks):
        result = state['result']
        order = result.get('order')
        if not order or result.get('recommendation') or result.get('conflicts'):
            return
        candidate = next((c for c in result['candidates'] if c['system_version'] == order['system_version'] and c['order_id'] == order['order_id']), None)
        delivery = next((c for c in result['evidence'] if c['key'] == 'delivery'), None)
        pod = next((c for c in result['evidence'] if c['key'] == 'pod'), None)
        if not candidate or not order['citations']:
            return
        status = candidate.get('status')
        rule = None
        # [rule] client Q43-4 (confirmed): an order recorded LOST is referred, never
        # priced — the guide's LOST options (voucher up to $50 or refund of declared
        # value with proof of purchase) need data that is not in the export.
        if status == 'LOST':
            guide = next((c for c in result['evidence'] if c['key'] == 'policy' and c['status'] == 'found'), None)
            if guide and guide['citations']:
                source = add_client_citation(result, 'Q43')
                if source:
                    citation_list = list(dict.fromkeys(guide['citations'] + order['citations'] + [source]))
                    result['referral'] = {
                        'summary': 'Refer to customer service: the order is recorded LOST.',
                        'rationale': "Client Q43: the guide's LOST options (goodwill voucher up to $50, or refund of declared value with proof of purchase) need the declared value and a receipt, which are not in the data, so your team decides the outcome.",
                        'citations': citation_list}
                    # [honest] a resolution was found, so the pending-resolution
                    # abstention must not stay behind it (issue #61).
                    result['abstention'] = None
            return
        # [rule] client Q17: still in transit past the promised date → CS trace.
        if status == 'IN_TRANSIT' and delivery and delivery['status'] == 'not_found':
            try:
                if datetime.fromisoformat(state['received_date']).date() > datetime.fromisoformat(order['promised_date']).date():
                    rule = 'Q17'
            except (ValueError, TypeError):
                pass
        # [rule] client Q18/Q29: delivered but never arrived with no POD → trace straight away.
        elif status == 'DELIVERED' and state.get('nonreceipt_claim') and pod and pod['status'] == 'not_found':
            rule = 'Q29'
        # [rule] Resolution Guide 'Parcel not received': the POD records this order as
        # delivered with a signature → reject the claim and offer the POD copy.
        # [guard] deciding signals are internal booleans only; the POD card never
        # exposes the signature or recipient name, and the rationale must not claim it.
        elif status == 'DELIVERED' and state.get('nonreceipt_claim') and pod and pod['status'] in ('found', 'partial'):
            checks = pod_checks or {}
            guide = next((c for c in result['evidence'] if c['key'] == 'policy' and c['status'] == 'found'), None)
            if checks.get('order') is True and checks.get('signature') is True and guide and guide['citations']:
                result['recommendation'] = {
                    'action': 'Reject', 'amount_sgd': None,
                    'summary': 'Reject the not-received claim: the POD on file records this order as delivered with a signature. Offer the customer a copy of the POD.',
                    'rationale': "The POD image matches the order record and shows delivery with a signature, so the Resolution Guide's parcel-not-received rule is reject, at agent level.",
                    'approval_required': False, 'approver': None,
                    'citations': list(dict.fromkeys(guide['citations'] + pod['citations'] + order['citations']))}
                # [honest] a resolution was found, so the pending-resolution
                # abstention must not stay behind it (issue #61).
                result['abstention'] = None
        if rule:
            source = add_client_citation(result, rule)
            if source:
                # [rule] the deciding fields are stated, so agents can check the
                # referral against the record (issue #61).
                if rule == 'Q17':
                    rationale = (f'Client rule Q17: the {order["system_version"].upper()} order is still '
                                 f'IN_TRANSIT past its promised date ({order["promised_date"]}) and no delivery '
                                 'record exists.')
                else:
                    rationale = ('Client rule Q29: the record shows the order DELIVERED, the customer says it '
                                 'never arrived, and no proof of delivery is on file.')
                result['referral'] = {'summary': 'Refer to customer service for a trace.', 'rationale': rationale,
                                      'citations': list(dict.fromkeys(order['citations'] + [source]))}
                # [honest] a resolution was found, so the pending-resolution
                # abstention must not stay behind it (issue #61).
                result['abstention'] = None

    def assess_wrong_address(state, pod_checks):
        """Resolution Guide 'Wrong address': POD matches order → reject (issue #46).

        The block/cash warnings still show next to this recommendation; the
        client's instruction is to follow our records and tell the agent what
        the customer claims. A logged client decision that disagrees with the
        rule is shown beside it, not hidden.
        """
        result = state['result']
        if result.get('recommendation') or result.get('referral'):
            return
        if state.get('category') != 'wrong_address':
            return
        order = result.get('order')
        guide = next((c for c in result['evidence'] if c['key'] == 'policy' and c['status'] == 'found'), None)
        pod = next((c for c in result['evidence'] if c['key'] == 'pod' and c['status'] in ('found', 'partial')), None)
        if not order or not guide or not pod or not (order['citations'] and guide['citations'] and pod['citations']):
            return
        matches = pod_checks or {}
        # [rule] Resolution Guide 'Wrong address': recommend only when the POD matches the order.
        if matches.get('order') is not True or matches.get('block') is not True:
            return  # POD and order disagree: the block warning asks the agent to check by eye.
        result['recommendation'] = {'action': 'Reject', 'amount_sgd': None,
            'summary': 'Reject the wrong-address claim: the POD photo and the order record agree on the delivery address.',
            'rationale': "The POD delivery address matches the order record; the Resolution Guide's rule for a matching POD is reject, at agent level.",
            'approval_required': False, 'approver': None,
            'citations': list(dict.fromkeys(guide['citations'] + pod['citations'] + order['citations']))}
        result['abstention'] = None
        if not hasattr(provider, 'case_resolution'):
            return

        class CaseCall:
            def resolve(self, _):
                return provider.case_resolution(order['order_id'])

        try:
            history = calls.resolve(CaseCall(), '', timeout, tool='case_resolution')
        except DependencyError:
            return
        if not isinstance(history, dict) or history.get('status') != 'found' or not history.get('cases'):
            return
        # [cite] the client's logged handling is shown beside the rule, never silently preferred.
        case = history['cases'][0]
        cite = dict(case['citation'], n=len(result['citations']) + 1)
        result['citations'].append(cite)
        result['conflicts'].append({'field': 'resolution',
            'values': [{'value': 'Reject (the POD matches the order)', 'source': 'Resolution Guide',
                        'citation': guide['citations'][0]},
                       {'value': case['resolution'], 'source': f"Client case log {case['case_no']}",
                        'citation': cite['n']}],
            'note': "The guide's rule and the client's logged handling disagree. Show both and let the agent decide; confirm with the client which to follow."})

    def assess_cod(state, rate, pod_cod):
        """[rule] Resolution Guide 'COD overcharge': check the collected amount against
        the order's cod_amount plus the rate-card handling fee; refund only the verified
        difference, never the claimed figure (client Q10/Q20)."""
        result = state['result']
        if state.get('category') != 'cod_wrong' or result.get('recommendation') or result.get('referral'):
            return
        order = result.get('order')
        guide = next((c for c in result['evidence'] if c['key'] == 'policy' and c['status'] == 'found'), None)
        rate = rate if isinstance(rate, dict) else None
        expected_cod = (rate or {}).get('expected_cod')
        handling = (rate or {}).get('cod_handling') or {}
        email_claims = state.get('email_claims') or {}
        claims, locators = email_claims.get('claims') or {}, email_claims.get('locators') or {}
        claimed = claims.get('amount_extra')
        if not order or not guide or not guide['citations'] or not order['citations']:
            return
        if expected_cod is None or not handling.get('pct'):
            # [honest] the rule needs the order's cod_amount and the card's handling
            # fee; without them the claim stays unassessed, never auto-refunded.
            result['limitations'].append('COD check needs the verified cod_amount and rate-card handling fee; not assessed.')
            return
        if not isinstance(claimed, (int, float)):
            # [honest] no claimed collected figure to check against.
            return
        due = Decimal(str(expected_cod))
        pct, fee_min = Decimal(str(handling['pct'])), Decimal(str(handling.get('min', '0')))
        orders_cite = next((c['n'] for c in result['citations']
                            if c.get('source_id') == 'sql:orders'
                            and (c.get('record_key') or {}).get('order_id') == order['order_id']), None)
        claim_cite_n = len(result['citations']) + 1
        # [cite] the customer's claimed figure is itself cited, so the flag shows both sides.
        result['citations'].append({'n': claim_cite_n, 'source_id': 'complaint:email', 'type': 'document',
                                    'ref': 'complaint email (this request)',
                                    'locator': locators.get('amount_extra') or 'body',
                                    'record_key': None, 'label': "Customer's claim"})
        q10 = add_client_citation(result, 'Q10')
        if orders_cite:
            # [rule] client Q10: collected vs cod_amount mismatches are flagged so CS
            # can check whether the customer was over- or under-charged.
            result['conflicts'].append({'field': 'cod amount',
                'values': [{'value': f'S${claimed:g} extra collected', 'source': 'Customer says',
                            'citation': claim_cite_n},
                           {'value': f'S${due:.2f} due on the order', 'source': 'Our records (SQL orders)',
                            'citation': orders_cite}],
                'note': 'The collected amount is what the driver should have collected (client Q10); CS to check the difference.'})
        citations = list(dict.fromkeys(guide['citations'] + [claim_cite_n]
                                       + ([orders_cite] if orders_cite else []) + ([q10] if q10 else [])))
        if pod_cod and isinstance(pod_cod.get('amount'), (int, float)):
            # [rule] client Q20: a readable slip is the record — the collected amount
            # is verified, so the guide's difference is computable.
            collected = Decimal(str(pod_cod['amount']))
            fee = max(collected * pct / 100, fee_min).quantize(CENT, rounding=ROUND_HALF_UP)
            difference = (collected - due - fee).quantize(CENT, rounding=ROUND_HALF_UP)
            if difference > 0:
                over_50 = difference > 50
                result['recommendation'] = {'action': 'Refund', 'amount_sgd': float(difference),
                    'summary': 'Verified COD overcharge: refund the collected amount less the order cod_amount and the COD handling fee.',
                    'rationale': 'The readable slip verifies the collected amount; the guide refunds the difference after the handling fee and never the claimed figure unverified.',
                    'approval_required': over_50, 'approver': 'Head of CX' if over_50 else None,
                    'citations': citations}
                if over_50:
                    result['limitations'].append('Head of CX approval is required for a refund above S$50.')
                result['abstention'] = None
            # [honest] a slip that shows no overcharge beyond the fee stays an
            # unresolved flag (the conflict above), not a silent rejection.
            return
        # [rule] client Q04/Q10: no slip is on file for post-February orders, so the
        # collected amount is unverifiable — refer to CS to verify it; never the
        # claimed figure. Same referral shape as the Q17/Q29 trace paths.
        result['referral'] = {'summary': "Refer to CS: verify the driver's collected amount, then refund only the verified difference after the COD handling fee.",
            'rationale': (f'The guide checks the collected amount against the S${due:.2f} due on the order plus the '
                          f'handling fee ({pct:g}% of collected, minimum S${fee_min:g}), and never refunds the claimed '
                          'figure unverified. No slip is on file for this order, so the collected amount must be verified first.'),
            'citations': citations}
        result['abstention'] = None

    def assess_failed_delivery(state):
        """[rule] Resolution Guide 'Failed delivery': re-deliver. The export keeps only
        the latest attempt (client Q04), so the attempt count is unavailable and the
        S$3.00 re-attempt fee (3rd attempt onwards) is left for CS to confirm."""
        result = state['result']
        if result.get('recommendation') or result.get('referral'):
            return
        order = result.get('order')
        delivery = next((c for c in result['evidence'] if c['key'] == 'delivery' and c['status'] == 'found'), None)
        if not order or not delivery or not delivery['citations']:
            return
        outcome = dict(delivery.get('facts') or {}).get('Recorded outcome')
        if outcome not in {'FAILED', 'FAILED_ATTEMPT', 'ATTEMPTED'}:
            return
        result['recommendation'] = {'action': 'Re-deliver', 'amount_sgd': None,
            'summary': 'Re-deliver the parcel. The export shows only the latest attempt, so CS confirms whether the S$3.00 re-attempt fee (3rd attempt onwards, rate card) applies.',
            'rationale': "Resolution Guide 'Failed delivery': re-deliver. The delivery record shows a failed attempt; earlier attempts are not kept in the export (client Q04), so the attempt count cannot be checked here.",
            'approval_required': False, 'approver': None,
            'citations': list(dict.fromkeys(delivery['citations'] + order['citations']))}
        result['abstention'] = None

    def assess_missing_item(state, pod_remark):
        """[rule] Resolution Guide 'Item missing': check the POD remark — box sealed
        at POD → reject and refer to the merchant; box opened → investigate, goodwill
        voucher up to S$20 (client Q20: a readable slip remark is the record)."""
        result = state['result']
        if state.get('category') != 'missing_item' or result.get('recommendation') or result.get('referral'):
            return
        order = result.get('order')
        guide = next((c for c in result['evidence'] if c['key'] == 'policy' and c['status'] == 'found'), None)
        if not order or not guide or not guide['citations'] or not order['citations']:
            return
        claim_cite_n = len(result['citations']) + 1
        result['citations'].append({'n': claim_cite_n, 'source_id': 'complaint:email', 'type': 'document',
                                    'ref': 'complaint email (this request)', 'locator': 'body',
                                    'record_key': None, 'label': "Customer's claim"})
        citations = list(dict.fromkeys(guide['citations'] + [claim_cite_n] + order['citations']))
        # [cite] client Q43 confirms the split (sealed rejects, opened investigates,
        # incomplete data refers) — cited beside the guide rule when pinned.
        q43 = add_client_citation(result, 'Q43')
        if q43:
            citations.append(q43)
        if pod_remark is None:
            # [honest] client Q04: no readable slip for post-February orders — the
            # sealed/opened check cannot run, so the guide's decision is referred.
            result['referral'] = {'summary': 'Refer to CS: the guide decides this claim by the POD remark (box sealed or opened), but no readable slip is on file for this order.',
                'rationale': 'Client Q04: post-February orders have no scan on file, so the sealed/opened check must be made by CS (the customer may be asked for their own photos).',
                'citations': citations}
            result['abstention'] = None
            return
        if pod_remark.get('sealed'):
            result['recommendation'] = {'action': 'Reject', 'amount_sgd': None,
                'summary': 'The POD slip shows the box sealed: reject the missing-item claim and refer the customer to the merchant.',
                'rationale': "Resolution Guide 'Item missing': box sealed at POD → reject, refer to merchant (client Q20: the readable slip remark is the record).",
                'approval_required': False, 'approver': None, 'citations': citations}
        elif pod_remark.get('opened'):
            result['recommendation'] = {'action': 'Compensate', 'amount_sgd': None,
                'summary': 'The POD slip shows the box opened: investigate, then offer a goodwill voucher up to S$20 per the guide. The assistant does not set the voucher amount.',
                'rationale': "Resolution Guide 'Item missing': box opened → investigate, goodwill voucher up to S$20 (client Q20: the readable slip remark is the record).",
                'approval_required': False, 'approver': None, 'citations': citations}
        else:
            result['referral'] = {'summary': 'Refer to CS: the slip remark does not state whether the box was sealed or opened; the guide needs that check.',
                'rationale': 'The readable slip remark supports neither branch of the Item missing rule, so CS decides.',
                'citations': citations}
        result['abstention'] = None

    def assess_damaged(state, pod_remark):
        """[rule] Resolution Guide 'Damaged / thrown parcel': check POD remarks and the
        customer photo. Photos are never in the data (client Q11), so a slip-noted
        damage takes the no-photo branch: goodwill voucher up to S$30."""
        result = state['result']
        if state.get('category') != 'thrown_over_gate' or result.get('recommendation') or result.get('referral'):
            return
        order = result.get('order')
        guide = next((c for c in result['evidence'] if c['key'] == 'policy' and c['status'] == 'found'), None)
        if not order or not guide or not guide['citations'] or not order['citations']:
            return
        claim_cite_n = len(result['citations']) + 1
        result['citations'].append({'n': claim_cite_n, 'source_id': 'complaint:email', 'type': 'document',
                                    'ref': 'complaint email (this request)', 'locator': 'body',
                                    'record_key': None, 'label': "Customer's claim"})
        citations = list(dict.fromkeys(guide['citations'] + [claim_cite_n] + order['citations']))
        # [cite] client Q43 confirms the split (no-photo damage voucher; no slip or
        # no photo → refer) — cited beside the guide rule when pinned.
        q43 = add_client_citation(result, 'Q43')
        if q43:
            citations.append(q43)
        if pod_remark is None:
            # [honest] client Q04/Q11: no readable slip and no customer photo in the
            # data — the damage check cannot run; CS asks the customer (Q11).
            result['referral'] = {'summary': 'Refer to CS: the guide checks the POD remarks and any customer photo, but no readable slip is on file for this order.',
                'rationale': 'Client Q04: post-February orders have no scan; client Q11: customer photos are requested by CS, so the damage check must be made there.',
                'citations': citations}
            result['abstention'] = None
            return
        if pod_remark.get('damage'):
            result['recommendation'] = {'action': 'Compensate', 'amount_sgd': None,
                'summary': 'The POD slip notes damage: offer a goodwill voucher up to S$30 per the guide (no customer photo is on file). The assistant does not set the voucher amount.',
                'rationale': "Resolution Guide 'Damaged / thrown parcel': no customer photo → goodwill voucher up to S$30 (client Q20: the readable slip remark is the record; client Q11: photos are collected by CS).",
                'approval_required': False, 'approver': None, 'citations': citations}
            result['abstention'] = None
            return
        # [rule] issue #46: the slip contradicts the claim — shown, never resolved silently.
        result['conflicts'].append({'field': 'parcel condition',
            'values': [{'value': 'Damaged / thrown', 'source': 'Customer says', 'citation': claim_cite_n},
                       {'value': 'No damage noted on the slip', 'source': 'Our records (POD slip)', 'citation': guide['citations'][0]}],
            'note': "The readable slip does not note damage; per the guide the check needs a customer photo, which CS requests (client Q11)."})
        result['referral'] = {'summary': 'Refer to CS: the slip does not note damage, but the customer claims it; CS requests the customer\'s photo and decides.',
            'rationale': 'The guide checks POD remarks and the customer photo; with the slip clean and no photo on file, CS decides (client Q11/Q20).',
            'citations': citations}
        result['abstention'] = None

    def assess_claim_conflicts(state):
        """The customer's status and order-age claims vs the verified records (issue #46 comment 2)."""
        email_claims = state.get('email_claims') or {}
        claims, locators = email_claims.get('claims') or {}, email_claims.get('locators') or {}
        result = state['result']
        order = result.get('order')
        if not order or not claims:
            return
        email_date = state.get('effective_date') or state.get('received_date')
        try:
            base = date.fromisoformat(str(email_date)[:10])
        except (TypeError, ValueError):
            return
        candidate = next((c for c in result['candidates'] if c['system_version'] == order['system_version']
                          and c['order_id'] == order['order_id']), None)
        delivery = next((c for c in result['evidence'] if c['key'] == 'delivery' and c['status'] == 'found'), None)

        def claim_cite(locator):
            # [cite] the customer's claim itself becomes a citation, so conflicts
            # show both sides with checkable sources (issue #46).
            return {'n': len(result['citations']) + 1, 'source_id': 'complaint:email',
                    'type': 'document', 'ref': 'complaint email (this request)',
                    'locator': locator or 'body', 'record_key': None, 'label': "Customer's claim"}

        claimed_status = claims.get('status_claimed')
        if claimed_status and delivery and delivery['citations']:
            facts = dict(delivery['facts'])
            outcome = facts.get('Recorded outcome')
            delivered_at = facts.get('Recorded delivery time (timezone unverified)')
            # [rule] issue #46: claim-vs-record conflict is shown, never resolved silently.
            if outcome == 'DELIVERED' and str(claimed_status).upper() == 'IN_TRANSIT':
                when = (delivered_at or '')[:10]
                cite = claim_cite(locators.get('status_claimed'))
                result['citations'].append(cite)
                result['conflicts'].append({'field': 'delivery status',
                    'values': [{'value': display_status(claimed_status), 'source': 'Customer says the parcel is',
                                'citation': cite['n']},
                               {'value': f'{display_status(outcome)}' + (f' on {when}' if when else ''),
                                'source': 'Our records (SQL delivery)', 'citation': delivery['citations'][0]}],
                    'note': 'The customer says the parcel is still in transit; our records show it was delivered.'})

        days_ago = claims.get('days_ago')
        created = candidate.get('created') if candidate else None
        # [rule] issue #46: stated order age vs the order record's date.
        if age_disagrees(created, base, days_ago) and order['citations'] and candidate:
            claimed = claimed_order_date(days_ago, base)
            cite = claim_cite(locators.get('days_ago'))
            result['citations'].append(cite)
            result['conflicts'].append({'field': 'order date',
                'values': [{'value': f'about {days_ago} days before the email (around {claimed.isoformat()})',
                            'source': 'Customer says when they ordered', 'citation': cite['n']},
                           {'value': str(created)[:10], 'source': 'Order record',
                            'citation': order['citations'][0]}],
                'note': "The customer's stated order age does not match the order record's date."})

    def assess_corporate(state):
        """Verified 3+ complaints per month on a business account → Head of CX."""
        # [rule] client Q16: corporate accounts are only known when the customer
        # quotes a MERL-C-* number; complaints counted by calendar month.
        if state.get('category') == 'compliment':
            return
        result = state['result']
        if not result.get('order') and not result.get('candidates'):
            # Nothing triageable yet (paste error, no order given); wait for the order.
            return
        account, month = state.get('corporate_account'), state.get('complaint_month')
        if not account or not month or not hasattr(provider, 'corporate_history'):
            return
        if any(card.get('key') == 'corporate' for card in result['evidence']):
            return

        class HistoryCall:
            def resolve(self, _):
                return provider.corporate_history(account, month)

        try:
            history = calls.resolve(HistoryCall(), '', timeout, tool='corporate_history')
        except DependencyError:
            # [honest] an unavailable history check never infers an escalation.
            result['limitations'].append('Corporate complaint history could not be checked; no escalation was inferred.')
            return
        if not valid_history(history):
            # [integrity] a malformed history payload is treated as unavailable, not zero.
            return
        logged = history['count']
        # [rule] client Q16: "three complaints in a month" — the complaint being
        # triaged is itself one of that month's complaints (it joins the log when
        # handled), so the verified count is the logged history plus this one.
        total = logged + 1
        citation_n, rule_n = None, None
        if logged and history.get('citation'):
            entry = dict(history['citation'], n=len(result['citations']) + 1)
            result['citations'].append(entry)
            citation_n = entry['n']
            # [cite] client Q16 authority for the escalation.
            rule_n = add_client_citation(result, 'Q16')
        card = {'key': 'corporate', 'title': 'Corporate account',
                'status': 'found' if logged else 'not_found',
                # [honest] a "third time this month" claim without logged history is
                # unverified, shown as such rather than accepted or rejected.
                'summary': (f'{logged} logged complaint(s) for {account} in {month}; '
                            f'including this complaint: {total}.' if logged else
                            f'No logged complaints for {account} in {month}; including this complaint: {total}. '
                            'A "third time this month" claim stays unverified.'),
                'facts': [('Account', account), ('Month', month),
                          ('Logged complaints', str(logged)), ('Including this complaint', str(total))],
                'citations': [n for n in (citation_n, rule_n) if n]}
        result['evidence'].append(card)
        if total >= ESCALATION_THRESHOLD and rule_n:
            apply_escalation(result, account, month, total, rule_n,
                             basis=f'{logged} logged + this complaint ({total})')

    @app.get('/api/health')
    def health():
        limitations = []
        if not getattr(provider, 'available', False):
            limitations.append('Structured lookup requires a configured provider.')
        if not getattr(weekly_source, 'available', False):
            limitations.append('Weekly reporting requires the reviewed aggregate source.')
        # A stand-in evidence service (as in tests) may have no index check: report False.
        index_available = getattr(evidence_service, 'index_available', lambda: False)
        return {
            'request_id': new_id('req'), 'service': 'merlion-express-api', 'status': 'degraded',
            'features': {
                'triage': bool(getattr(provider, 'available', False)),
                'weekly': bool(getattr(weekly_source, 'available', False)),
                'sessions': True,
                # [honest] optional-feature flag; a configuration signal, not a live probe.
                'semantic_retrieval': bool(index_available()),
            },
            'limitations': limitations,
        }

    @app.post('/api/complaints', response_model=ComplaintResult)
    def complaint(body: ComplaintRequest, request: Request):
        if body.session_id is not None:
            if load(body.session_id) is None:
                return error(404, 'SESSION_NOT_FOUND', 'Session not found.')
            return error(409, 'SESSION_CONFLICT', 'Use the session messages endpoint to continue this complaint.')
        sid = new_id('sess')
        request.state.trace['session_id'] = sid
        session_trace.set(sid)
        # [trace] out_dir lets the optional LLM intent gate record telemetry + spend (catalog §6.1).
        state = initial(body.email_text, provider, timeout, calls, sid, body.email_date,
                        out_dir=getattr(evidence_service, 'out_dir', None))
        # [rule] customer non-receipt claim drives the client Q29 trace path.
        # [rule] issue #112: the claim needs a parcel object (NON_RECEIPT_RE), so
        # a missing invoice or reply does not trigger a trace.
        state['nonreceipt_claim'] = bool(
            re.search(r"\b(?:never arrived|never came|has not arrived|hasn't arrived)\b",
                      body.email_text, re.I)
            or NON_RECEIPT_RE.search(body.email_text))
        state['category'] = classify('', body.email_text)
        if state['category'] == 'unclassified':
            # [rule] ambiguous text only: the keyword rules stay authoritative for
            # clear complaints, and refusals / information requests never reach this
            # point. The model may pick one allowlisted category; fail open keeps
            # 'unclassified' so an unavailable model never invents a category.
            class CategoryCall:
                def resolve(self, _):
                    return gate_llm.classify_category(body.email_text,
                                                      out_dir=getattr(evidence_service, 'out_dir', None))
            try:
                # [trace] the bounded pool logs this call (tool=classification) with status and latency.
                llm_category = calls.resolve(CategoryCall(), '', timeout, tool='classification')
            except DependencyError:
                llm_category = None  # [honest] fail open: an unavailable classifier keeps 'unclassified'
            if llm_category:
                state['category'] = llm_category
                # [honest] a model-inferred category is disclosed, not silently trusted.
                state['result']['limitations'].append(
                    'Category was inferred by the answer model because the keyword rules did not match; verify it against the complaint.')
        state['result']['complaint']['category'] = state['category']
        account = account_in(body.email_text)
        if account:
            # Business identifiers are structured, not free text; keep only them.
            state['corporate_account'] = account
            state['complaint_month'] = month_of(state.get('effective_date') or state.get('received_date') or '')
        # [guard] only structured claim values + locators are stored; the email text never is.
        claims, locators = safe_claims(body.email_text)
        if claims:
            state['email_claims'] = {'claims': claims, 'locators': locators}
        if state['result']['order']:
            enrich_order(state)
            order = state['result']['order']
            add_evidence(state, {'system_version': order['system_version'], 'order_id': order['order_id']})
        assess_corporate(state)
        store.create(state['result']['session_id'], state)
        return state['result']

    @app.get('/api/sessions/{session_id}', response_model=ComplaintResult)
    def recover(session_id: str):
        state = load(session_id)
        if state is None:
            return error(404, 'SESSION_NOT_FOUND', 'Session not found.')
        # [integrity] pre-migration sessions predate the email-date cutoff and cannot
        # be safely re-verified; they restart, never silently recover.
        if state.get('date_cutoff_version') != 1:
            return error(409, 'SESSION_RESTART_REQUIRED', 'This older session cannot be safely verified. Start a new complaint.')
        result = dict(state['result'], request_id=new_id('req'), recovered=True, messages=state['messages'])
        return result

    # [guard] only an image the saved session actually cites can be opened, only
    # from inside data/, and only with an image media type (issue #61 item 10:
    # POD and rate-card photos must be openable from the UI).
    IMAGE_MIME = {'.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.png': 'image/png', '.webp': 'image/webp'}
    image_root = Path(getattr(evidence_service, 'root', Path(__file__).resolve().parents[2]))

    @app.get('/api/images/{image_ref:path}')
    def image_file(image_ref: str, session_id: str = ''):
        from pathlib import PurePosixPath
        state = load(session_id)
        if state is None:
            return error(404, 'NOT_FOUND', 'The cited image is not available.')
        cited = any(isinstance(citation, dict) and citation.get('type') == 'image' and citation.get('ref') == image_ref
                    for citation in (state['result'].get('citations') or []))
        logical = PurePosixPath(image_ref)
        # [guard] path traversal, absolute paths, backslashes and non-image suffixes
        # all fold into the same 404: no signal about what exists on disk.
        if (not cited or '\\' in image_ref or logical.is_absolute() or not logical.parts
                or logical.parts[0] != 'data' or '..' in logical.parts
                or logical.suffix.lower() not in IMAGE_MIME):
            return error(404, 'NOT_FOUND', 'The cited image is not available.')
        # [integrity] resolve symlinks before the containment check; [bound] 25 MB cap.
        path = (image_root / logical).resolve()
        if not path.is_relative_to((image_root / 'data').resolve()) or not path.is_file() \
                or path.stat().st_size > 25_000_000:
            return error(404, 'NOT_FOUND', 'The cited image is not available.')
        return FileResponse(path, media_type=IMAGE_MIME[logical.suffix.lower()])

    @app.post('/api/sessions/{session_id}/messages', response_model=ComplaintResult)
    def message(session_id: str, body: MessageRequest):
        state = load(session_id)
        if state is None:
            return error(404, 'SESSION_NOT_FOUND', 'Session not found.')
        if state.get('date_cutoff_version') != 1:
            return error(409, 'SESSION_RESTART_REQUIRED', 'This older session cannot be safely verified. Start a new complaint.')
        result = ComplaintResult.model_validate(state['result'])
        result.request_id = new_id('req')
        if body.message and refusal(body.message):
            result.status = 'refused'
            result.guardrail = {'code': 'PROHIBITED_REQUEST', 'pii_masked': []}
            result.abstention = {'reason': 'This request cannot be processed.'}
            result.recommendation = None
            result.referral = None
            result.follow_up_answer = None
            result.clarification = None
            result.request_id = new_id('req')
            state['result'] = ComplaintResult.model_validate(result.model_dump(warnings=False)).model_dump()
            state['messages'].extend([{'role': 'user', 'text': '[Refused request withheld]'}, {'role': 'assistant', 'text': 'The request was refused.'}])
            if not store.update(session_id, state):
                return error(409, 'SESSION_CONFLICT', 'The session changed. Please retry.')
            return state['result']
        if state.get('source_version') is None and not body.selected_candidate and body.message:
            if order_references(body.message):
                updated = initial(body.message, provider, timeout, calls, session_id, state.get('effective_date'),
                                  out_dir=getattr(evidence_service, 'out_dir', None))
                updated['nonreceipt_claim'] = state.get('nonreceipt_claim', False)
                updated['category'] = state['category']
                updated['result']['complaint']['category'] = state['category']
                updated['corporate_account'] = state.get('corporate_account')
                updated['complaint_month'] = state.get('complaint_month')
                updated['email_claims'] = state.get('email_claims')
                if updated['result']['order']:
                    enrich_order(updated)
                    order = updated['result']['order']
                    add_evidence(updated, {'system_version': order['system_version'], 'order_id': order['order_id']})
                assess_corporate(updated)
                updated['messages'] = state['messages'] + [{'role':'user', 'text':'[Order reference provided]'}, {'role':'assistant', 'text':'Order candidates checked; see the result.'}]
                updated['_stored'] = state['_stored']
                if not store.update(session_id, updated):
                    return error(409, 'SESSION_CONFLICT', 'The session changed. Please retry.')
                return updated['result']
        if body.selected_candidate:
            selected = body.selected_candidate
            if result.order and (result.order.system_version != selected.system_version or result.order.order_id != selected.order_id):
                return error(409, 'SESSION_CONFLICT', 'Start a new complaint to change the selected order.')
            needs_evidence = result.order is None
            offered = next((c for c in result.candidates if c.system_version == selected.system_version and c.order_id == selected.order_id), None)
            if offered is None:
                return error(422, 'VALIDATION_ERROR', 'The selected candidate is not eligible for this session.')
            # Revalidate the saved identity and snapshot, then use the freshly read
            # verified order fields; public candidate cards do not carry those fields.
            class Revalidator:
                def resolve(self, _):
                    return provider.revalidate(state['source_version'], state['received_date'], selected.model_dump())
            raw = calls.resolve(Revalidator(), '', timeout)
            batch, received, candidates, _ = validate_source(raw, state.get('effective_date'))
            if state.get('effective_date') and raw.get('received_date') != state['received_date']:
                return error(409, 'SOURCE_CHANGED', 'The saved evidence can no longer be verified. Start a new complaint.')
            candidates = [c for c in candidates if c.system_version in state.get('order_references', {}).get(str(c.order_id), [])]
            verified = next((c for c in candidates if c.system_version == selected.system_version and c.order_id == selected.order_id and c.created == offered.created), None)
            # Compare the public hints on first selection; old sessions may not have saved them.
            hints_changed = verified is not None and needs_evidence and any(
                getattr(offered, field) != getattr(verified, field)
                for field in ('zone', 'postal_code')
                if state.get('candidate_hints_complete') or getattr(offered, field) is not None
            )
            # [integrity] selection must still match the saved source snapshot and displayed hints.
            if batch != state['source_version'] or received != state['received_date'] or verified is None or hints_changed:
                return error(409, 'SOURCE_CHANGED', 'The saved evidence can no longer be verified. Start a new complaint.')
            # Revalidated customer details remain separate from operational evidence.
            customer, postal = verified_order_fields(raw, verified)
            previous_order = result.order
            result.order = {
                'system_version': selected.system_version,
                'order_id': selected.order_id,
                'customer': customer,
                'postal_code': postal,
                # A repeat selection revalidates identity but retains the saved
                # operational snapshot and its citation references.
                'zone': previous_order.zone if previous_order else None,
                'driver_code': previous_order.driver_code if previous_order else None,
                'created': verified.created,
                'promised_date': verified.promised_date,
                'citations': previous_order.citations if previous_order else offered.citations,
            }
            result.status = 'partial'
            result.clarification = None
            if needs_evidence:
                # [cite] Sources keep only the selected order's SQL lineage; the
                # other candidate's row is no longer cited once it is dropped
                # (issue #61). Renumbering stays safe here because this runs
                # before any delivery, POD or rate citations are appended.
                keep = set(offered.citations)
                renumber, pruned = {}, []
                for citation in result.citations:
                    if citation.n in keep:
                        renumber[citation.n] = len(pruned) + 1
                        citation.n = len(pruned) + 1
                        pruned.append(citation)
                result.citations = pruned
                result.order['citations'] = [renumber[n] for n in offered.citations]
                for candidate in result.candidates:
                    # [cite] every stored reference follows the renumbered list.
                    candidate.citations = ([renumber[n] for n in candidate.citations if n in renumber]
                                           if candidate.system_version == selected.system_version
                                           and candidate.order_id == selected.order_id else [])
            if result.recommendation is None and result.referral is None:
                result.abstention = {'reason': 'The available records do not establish a supported resolution.'}
        if body.message:
            # [honest] unrecognised questions abstain instead of guessing.
            result.follow_up_answer = 'The question cannot be answered from the saved verified evidence.'
            if not body.selected_candidate:
                for key, words in [('pod', r'\b(pod|proof of delivery|signature)\b'), ('policy', r'\b(policy|guide|rule)\b'), ('gps', r'\b(gps|location|tracking)\b'), ('rate', r'\b(rate|charge|pricing|price)\b'), ('delivery', r'\b(delivery record|delivery event)\b'), ('emails', r'\b(email|emails|correspondence)\b')]:
                    if re.search(words, body.message, re.I):
                        card = next((item for item in result.evidence if item.key == key), None)
                        if card:
                            # [rule] answers come only from already-cited evidence cards.
                            result.follow_up_answer = card.summary
                        break
                else:
                    decision_question = re.search(
                        r'\b(?:resolution|recommend(?:ation|ed)?|refund|apolog(?:y|ise|ize)|trace|refer|next|why|approval|should)\b',
                        body.message, re.I,
                    )
                    if decision_question:
                        if result.recommendation is None and result.referral is None:
                            # [honest] nothing to phrase: explain the abstention from the
                            # cited records rather than a generic 'cannot answer'.
                            result.follow_up_answer = why_no_resolution(result)
                        else:
                            action = result.recommendation.action if result.recommendation else None
                            outcome = ('apology' if action == 'Apology only' else 'refund' if action == 'Refund'
                                       else 'trace' if result.referral else 'abstain')

                            class AnswerCall:
                                def resolve(self, _):
                                    return select_answer(outcome)

                            try:
                                result.follow_up_answer = calls.resolve(AnswerCall(), '', timeout, tool='answer')
                            except DependencyError:
                                # [guard] the model only selects reviewed phrasing; decisions stay in code.
                                result.follow_up_answer = PHRASES[outcome][0]
            if body.selected_candidate:
                result.clarification = {'question': 'Does your question concern the selected order?', 'hint': 'The message was not interpreted because free text may contain conflicting instructions.'}
        result.recovered, result.messages = False, None
        state['result'] = ComplaintResult.model_validate(result.model_dump(warnings=False)).model_dump()
        if body.selected_candidate and needs_evidence:
            enrich_order(state)
            add_evidence(state, body.selected_candidate.model_dump())
            assess_corporate(state)
        state['messages'].extend([{'role': 'user', 'text': '[Follow-up withheld]'}, {'role': 'assistant', 'text': 'Follow-up processed; see the saved result.'}])
        # [integrity] compare-and-swap update; a concurrent turn is a 409, not a lost write.
        if not store.update(session_id, state):
            return error(409, 'SESSION_CONFLICT', 'The session changed. Please retry.')
        return state['result']

    @app.get('/api/weekly/weeks')
    def weekly_weeks():
        try:
            return {'weeks': weekly_source.weeks(), 'timezone': 'Asia/Singapore',
                    'synthetic': bool(getattr(weekly_source, 'synthetic', False))}
        except WeeklyUnavailable:
            # [honest] unavailable weekly inputs stay an explicit 503; metrics stay null, never zeros.
            return error(503, 'DEPENDENCY_UNAVAILABLE', 'Weekly reporting is unavailable. Please retry.', retryable=True)

    @app.get('/api/weekly', response_model=WeeklyResult)
    def weekly(week_start: str):
        try:
            week_start = validate_week_start(week_start)
        except ValueError:
            return error(422, 'VALIDATION_ERROR', 'week_start must be a Monday as YYYY-MM-DD.')
        try:
            return weekly_source.result(week_start)
        except WeeklyUnavailable as exc:
            return error(503, 'DEPENDENCY_UNAVAILABLE', f'{exc} Weekly metrics stay null rather than invented zeros.', retryable=True)
        except WeeklyNotFound:
            return error(404, 'NO_DATA', 'No published coverage for this week.')

    return app


def create_live_app():
    """Enable each live data source after its independent read-only check."""
    from .sql_provider import MySqlProvider, SqlProviderError, readiness_issue

    provider = MySqlProvider()
    try:
        provider.check_ready()
    except SqlProviderError as exc:
        # Do not expose credentials or database errors in logs or health output.
        log.warning('Live database readiness: %s', readiness_issue(exc))
        provider = UnavailableProvider()
    weekly_source = MySqlWeeklySource()
    try:
        weekly_source.check_ready()
    except WeeklyUnavailable:
        log.warning('Live weekly reporting readiness: reporting inputs unavailable.')
        weekly_source = UnavailableWeeklySource(failed=True)
    return create_app(provider=provider, weekly_source=weekly_source)


app = create_app()
