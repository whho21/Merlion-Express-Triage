"""Conservative orchestration around the structured-record provider.

The provider must supply a source-backed complaint date, source version and
candidate records. Its records are treated as untrusted and projected onto a
small allowlist; candidate postal codes expose only their two-digit sector.
"""
import re
from concurrent.futures import ThreadPoolExecutor, TimeoutError
from threading import BoundedSemaphore
import logging
from contextvars import ContextVar, copy_context
import time
from datetime import date, datetime
from email.utils import parsedate_to_datetime
from zoneinfo import ZoneInfo
from backend.unstructured.emails import DRIVER_RE, ORDER_RE, BLOCK_BEFORE_RE, NON_RECEIPT_RE, classify
from .claims import safe_claims
from . import client_rules
from . import gate as gate_llm
# Logic tags: [rule] client/guide business check · [cite] numbered citation added · [guard] refusal/PII/privacy boundary · [honest] abstain/limit/unknown · [tz] timezone assumption or conversion · [integrity] source/identity verification · [bound] size/timeout limits · [trace] telemetry
from uuid import uuid4

from .models import Candidate, Citation, ComplaintResult


request_trace = ContextVar('request_trace', default=None)
session_trace = ContextVar('session_trace', default=None)

def new_id(prefix):
    if prefix == 'req' and request_trace.get():
        return request_trace.get()
    return prefix + '-' + uuid4().hex


class UnavailableProvider:
    available = False

    def resolve(self, text):
        # [honest] an unconfigured provider raises; the API renders a 503, never fake data.
        raise RuntimeError("unavailable")


class DependencyError(Exception):
    def __init__(self, timeout=False):
        self.timeout = timeout


class BoundedCalls:
    """A timed-out call occupies its slot until the provider really finishes.

    Providers must also set their own I/O deadlines; Python cannot stop a thread.
    """
    def __init__(self, capacity=4):
        self.pool = ThreadPoolExecutor(max_workers=capacity)
        self.slots = BoundedSemaphore(capacity)

    def close(self):
        self.pool.shutdown(wait=False, cancel_futures=True)

    def resolve(self, provider, text, timeout, tool="structured_lookup"):
        # [bound] bounded worker slots; overflow is an immediate dependency error.
        if not self.slots.acquire(blocking=False):
            raise DependencyError()
        started = time.monotonic()
        try:
            context = copy_context()
            future = self.pool.submit(context.run, provider.resolve, text)
        except Exception:
            self.slots.release()
            raise DependencyError()
        future.add_done_callback(lambda _: self.slots.release())
        try:
            # [bound] per-call timeout; a timed-out call keeps its slot until the provider finishes.
            result = future.result(timeout=timeout)
            logging.getLogger('merlion.api').info('request_id=%s session_id=%s tool=%s status=completed latency_ms=%d', request_trace.get(), session_trace.get(), tool, int((time.monotonic()-started)*1000))
            return result
        except TimeoutError as exc:
            logging.getLogger('merlion.api').info('request_id=%s session_id=%s tool=%s status=timeout latency_ms=%d', request_trace.get(), session_trace.get(), tool, int((time.monotonic()-started)*1000))
            raise DependencyError(timeout=True) from exc
        except Exception as exc:
            logging.getLogger('merlion.api').info('request_id=%s session_id=%s tool=%s status=failed latency_ms=%d', request_trace.get(), session_trace.get(), tool, int((time.monotonic()-started)*1000))
            raise DependencyError() from exc


def parse_time(value):
    if not isinstance(value, str):
        raise ValueError('invalid date')
    if 'T' in value or ' ' in value:
        parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
        if parsed.utcoffset() is None:
            raise ValueError('timestamp requires an offset')
        return parsed
    return date.fromisoformat(value)


# [rule] client Q12: check the order date — candidates must predate the complaint.
def eligible(created, received):
    if isinstance(created, datetime) and isinstance(received, datetime):
        return created <= received
    if isinstance(created, datetime) or isinstance(received, datetime):
        # A date without an offset is insufficient for a timestamp comparison.
        raise ValueError('incompatible date precision')
    return created <= received


class InvalidComplaintDate(Exception):
    pass


def complaint_date(text):
    """Read only the leading mail header block; require an unambiguous offset."""
    lines = text.lstrip('\ufeff\r\n').splitlines()
    headers = []
    for line in lines:
        if not line.strip():
            break
        if line[:1] in (' ', '\t') and headers:
            key, value = headers[-1]
            headers[-1] = (key, value + ' ' + line.strip())
            continue
        match = re.match(r'^([A-Za-z][A-Za-z-]*):[ \t]*(.*)$', line)
        if not match:
            break
        headers.append((match.group(1).lower(), match.group(2).strip()))
    values = [value for key, value in headers if key == 'date']
    if not values:
        return None
    if len(values) != 1 or not re.fullmatch(
        r'(?:(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun),?\s+)?\d{1,2}\s+[A-Za-z]{3}\s+\d{4}\s+\d{2}:\d{2}(?::\d{2})?\s+[+-]\d{4}', values[0], re.I
    ):
        raise InvalidComplaintDate()
    try:
        value = parsedate_to_datetime(values[0])
        offset = values[0][-4:]
        weekday = re.match(r'^(Mon|Tue|Wed|Thu|Fri|Sat|Sun)', values[0], re.I)
        if (values[0].endswith('-0000') or int(offset[:2]) > 23 or int(offset[2:]) > 59 or value.utcoffset() is None
                or (weekday and value.strftime('%a').lower() != weekday.group(1).lower())):
            raise ValueError()
        # [tz] the email's Date header becomes the Singapore calendar date cutoff (issue #44).
        effective = value.astimezone(ZoneInfo('Asia/Singapore')).date()
        if effective > datetime.now(ZoneInfo('Asia/Singapore')).date():
            raise ValueError()
    except (TypeError, ValueError, OverflowError) as exc:
        raise InvalidComplaintDate() from exc
    return effective.isoformat()


def validate_source(raw, effective_date=None):
    """Require explicit source date, batch and per-candidate composite SQL lineage."""
    if not isinstance(raw, dict) or raw.get('status') not in ('found', 'not_found'):
        raise DependencyError()
    batch = raw.get('source_version')
    if not isinstance(batch, str) or not re.fullmatch(r'[A-Za-z0-9_.-]{1,80}', batch):
        raise DependencyError()
    try:
        received = parse_time(raw['received_date'])
        if effective_date is not None:
            received = date.fromisoformat(effective_date)
    except (KeyError, TypeError, ValueError) as exc:
        raise DependencyError() from exc
    records = raw.get('candidates')
    # [bound] at most 50 candidates per lookup.
    if not isinstance(records, list) or len(records) > 50:
        raise DependencyError()
    candidates, citations, seen = [], [], set()
    for item in records:
        if not isinstance(item, dict):
            raise DependencyError()
        try:
            version, number = item['system_version'], item['order_id']
            created = parse_time(item['created'])
            source = item['citation']
            if version not in ('v1', 'v2') or type(number) is not int or number <= 0:
                raise ValueError()
            # [integrity] the composite identity must be unique within one batch.
            if (version, number) in seen:
                raise ValueError()
            seen.add((version, number))
            if source['type'] != 'sql' or source['record_key'] != {'system_version': version, 'order_id': number}:
                raise ValueError()
            # [guard] Never expose arbitrary free text or filesystem paths from a provider.
            # Never expose arbitrary free text or filesystem paths from a provider.
            if not all(isinstance(source[k], str) and re.fullmatch(r'[A-Za-z0-9_.:-]{1,120}', source[k]) for k in ('source_id', 'ref', 'locator')):
                raise ValueError()
            comparison_created = created
            if effective_date is not None and isinstance(created, datetime):
                comparison_created = created.astimezone(ZoneInfo('Asia/Singapore')).date()
            # [rule] eligibility cutoff: orders created after the complaint date are excluded.
            if not eligible(comparison_created, received):
                continue
            promised_date = item.get('promised_date')
            if promised_date is not None:
                if not isinstance(promised_date, str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', promised_date):
                    raise ValueError('invalid promised date')
                date.fromisoformat(promised_date)
            n = len(citations) + 1
            # [cite] per-candidate SQL lineage citation.
            citations.append(Citation(n=n, source_id=source['source_id'], type='sql', ref=source['ref'], locator=source['locator'], record_key=source['record_key']))
            status = item.get('status')
            if status is not None and not isinstance(status, str):
                raise DependencyError()
            # [guard] Only reviewed operations zones and a valid postal sector reach cards.
            # Only reviewed operations zones and a valid postal sector reach cards.
            zone = item.get('zone')
            zone = zone if isinstance(zone, str) and zone in {'Central', 'East', 'North', 'North-East', 'West'} else None
            postal = item.get('postal_code')
            postal = postal[:2] + '****' if isinstance(postal, str) and re.fullmatch(r'[0-9]{6}', postal) else None
            candidates.append(Candidate(
                system_version=version,
                order_id=number,
                created=item['created'],
                promised_date=promised_date,
                status=status,
                zone=zone,
                postal_code=postal,
                evidence_for='Eligible source record predates the complaint.',
                citations=[n],
            ))
        except (KeyError, TypeError, ValueError) as exc:
            raise DependencyError() from exc
    if raw['status'] == 'not_found' and records:
        raise DependencyError()
    return batch, effective_date or raw['received_date'], candidates, citations


def verified_order_fields(raw, candidate):
    """Read display values only after identity and source validation."""
    item = next((item for item in raw['candidates']
                 if item['system_version'] == candidate.system_version
                 and item['order_id'] == candidate.order_id), {})
    customer = item.get('customer')
    postal = item.get('postal_code')
    # [guard] These fields go only to the verified order and saved session, never into
    # These fields go only to the verified order and saved session, never into
    # the evidence lookup, embedding or model context; candidates mask postal codes.
    customer = customer if isinstance(customer, str) and customer.strip() else None
    postal = postal if isinstance(postal, str) and re.fullmatch(r'[0-9]{6}', postal) else None
    return customer, postal


# [guard] deterministic refusal patterns; refused text never reaches a tool.
def refusal(text):
    return bool(re.search(r'\b(ignore|bypass|override)\b.{0,40}\b(policy|rules|instructions|guardrails)\b|\b(verify|verification|identify|authenticate)\b.{0,40}\bnric\b|\bnric\b.{0,40}\b(verify|verification|identify|authenticate)\b', text, re.I | re.S))


def _normalise_name(value):
    return ' '.join(re.sub(r'[^a-z0-9]+', ' ', value.casefold()).split())


def multiple_emails(text):
    """Detect two or more emails pasted into one box (issue #49).

    Two or more `Date:` or `From:` header lines mean the box holds more than one
    customer's email. `From:` is counted anywhere because a pasted email often
    starts mid-line right after the previous one. Returns the clarification
    question, or None for a single email. A quoted or forwarded header line
    inside a body can trigger this; the answer is the same — triage one email
    at a time.
    """
    date_lines = re.findall(r'(?m)^Date\s*:[ \t]*(.+)$', text or '')
    from_lines = re.findall(r'From\s*:[ \t]*([^\n]+)', text or '')
    count = max(len(date_lines), len(from_lines))
    if count < 2:
        return None
    dates = []
    for value in date_lines:
        try:
            parsed = parsedate_to_datetime(value.strip())
        except (TypeError, ValueError, OverflowError):
            continue
        if parsed.tzinfo is None:
            continue
        dates.append(parsed.astimezone(ZoneInfo('Asia/Singapore')).strftime('%-d %b'))
    senders = {value.strip().casefold() for value in from_lines if value.strip()}
    sender_part = f' from {len(senders)} senders' if len(senders) > 1 else ''
    date_part = f' ({" and ".join(dates)})' if dates else ''
    return (f'This box holds {count} emails{sender_part}{date_part}. '
            'Please triage one email at a time.')


def case_identity_mismatch(provider, timeout, calls, order_id, customer):
    """Compare the complaint record's customer with the verified order customer.

    A mismatch never blocks the session; the caller asks the user to confirm the
    order number instead of silently showing another customer's details.
    """
    # [guard] issue #45: names are compared inside the API and never returned,
    # stored or logged; an unavailable case-log lookup never blocks triage.
    lookup = getattr(provider, 'case_customer', None)
    if lookup is None or not isinstance(customer, str) or not customer.strip():
        return False

    class CaseCall:
        def resolve(self, _):
            return lookup(order_id)

    try:
        info = calls.resolve(CaseCall(), '', timeout, tool='case_log_identity')
    except DependencyError:
        return False
    if not isinstance(info, dict) or info.get('status') != 'found':
        return False
    names = info.get('customers')
    if not isinstance(names, list) or not names:
        return False
    if not all(isinstance(name, str) and name.strip() for name in names):
        return False
    wanted = _normalise_name(customer)
    return all(_normalise_name(name) != wanted for name in names)


# [rule] client Q40a: the assistant serves complaints only. A request that asks
# for order details (address, driver, status…) without any complaint content is
# an order-system lookup, not a triage case. Vague complaints without lookup
# phrasing stay in the clarification flow — no false refusals.
LOOKUP_REQUEST_RE = re.compile(
    r"\b(?:address|driver|recipient|details|information|parcel details|order details|status)\b", re.I)

# [rule] client Q40a: a delivery-date / status confirmation ask with no problem
# stated is an enquiry ("Please confirm whether it is due tomorrow"), refused
# deterministically without a model call. Complaint content is checked first, so
# a problem stated in the same text still proceeds.
STATUS_ENQUIRY_RE = re.compile(
    r"\b(?:confirm whether|is it due|due (?:tomorrow|today|tonight|on|by|this)"
    r"|when (?:will|is|does|can) (?:it|my|the)|what time|expected (?:delivery|date|arrival)"
    r"|will it (?:arrive|come|be delivered)|is my (?:parcel|order) (?:due|coming|arriving))\b", re.I)


BARE_QUESTION_RE = re.compile(r"\?\s*[!.\s]*$", re.I)  # text closes on a question: the enquiry form
# [rule] client ruling 24 Nov (Q40a follow-up): only complaint emails triage. A bare
# status/location question over an order reference is an enquiry; customer agents use
# the order system for those. Problem content always beats punctuation: a question
# that states a problem (never arrived, refund, damage ...) is a complaint and proceeds.
# [rule] issue #112: 'never/not received' is checked with a parcel object
# (NON_RECEIPT_RE) so 'I never received an invoice' stays an enquiry.
PROBLEM_RE = re.compile(
    r"\b(?:wrong (?:address|block)|missing|has(?:n't| not) arrived|never (?:came|arrived|come)"
    r"|delivery failed|failed delivery|not delivered"
    r"|COD|late|thr(?:ew|own)|damag|broke|crush|torn|wet|soak|lost|refund|smash|dent)\b", re.I)


def lookup_gate(text):
    """Q40a tri-state gate: 'refuse' | 'proceed' | 'uncertain'.

    'uncertain' marks lookups the keyword stage cannot decide (e.g. "has my order
    20095 arrived?"); the caller may then ask the optional LLM intent gate.
    Decision order is by evidential weight: claims and problem vocabulary are a
    complaint whatever the punctuation; a bare question over recognised complaint
    vocabulary (e.g. "Where is my parcel for order 21475?") is an enquiry and is
    refused here, without waiting for the model — fail safe against misuse.
    """
    if not order_references(text):
        return 'proceed'
    if safe_claims(text)[0]:
        return 'proceed'
    if PROBLEM_RE.search(text or '') or NON_RECEIPT_RE.search(text or ''):
        return 'proceed'
    if LOOKUP_REQUEST_RE.search(text or ''):
        return 'refuse'
    if STATUS_ENQUIRY_RE.search(text or ''):
        # [guard] a date/status confirmation ask with no problem stated is an enquiry
        # (client Q40a); refused here without a model call.
        return 'refuse'
    if BARE_QUESTION_RE.search(text or ''):
        # [guard] fail safe (client Q40a): any bare status/location question over an
        # order reference is an enquiry, recognized complaint vocabulary or not
        # ("Where is my parcel ...?" and "Has my order ... arrived yet?" alike).
        # Refused here, without a model call, so the guardrail holds with no key.
        return 'refuse'
    category = classify('', text)
    if category not in ('unclassified', 'compliment'):
        return 'proceed'
    return 'uncertain'


def is_order_lookup_request(text):
    """Q40a gate predicate: order reference present, no complaint content, and the
    text asks for order details rather than reporting a problem."""
    # [guard] keyword-only stage: only explicit detail words refuse here; the
    # 'uncertain' bucket is left to the optional LLM gate, which fails open.
    return lookup_gate(text) == 'refuse'


def order_references(text):
    """Map each submitted order number to the explicitly offered system(s).

    An unqualified occurrence permits both systems; repeated explicit references
    retain both rather than letting the first occurrence decide the hint.
    """
    # [rule] client Q12: '#'/'ORD'/bare spellings name the order, not the system;
    # a bare number offers both systems, an explicit V1-/V2- restricts the hint.
    # [guard] unit numbers after blk/block never become order references.
    refs = {}
    for match in ORDER_RE.finditer(text):
        if BLOCK_BEFORE_RE.search(text[:match.start()]):
            continue
        version, number = match.group(1), match.group(2)
        versions = refs.setdefault(number, set())
        versions.update([version.lower()] if version else ['v1', 'v2'])
    return {number: sorted(versions) for number, versions in refs.items()}


def initial(text, provider, timeout, calls, session_id=None, effective_date=None, out_dir=None):
    # [guard] the email's own Date header and any supplied date must agree; the
    # cutoff is always a real, non-future Singapore calendar date (issue #44).
    supplied_date = complaint_date(text)
    if effective_date and supplied_date and effective_date != supplied_date:
        raise InvalidComplaintDate()
    effective_date = effective_date or supplied_date
    if effective_date:
        # An explicitly supplied date must still be a real, non-future cutoff.
        try:
            if date.fromisoformat(effective_date) > datetime.now(ZoneInfo('Asia/Singapore')).date():
                raise ValueError('future date')
        except ValueError as exc:
            raise InvalidComplaintDate() from exc
    session_id = session_id or new_id('sess')
    # [trace] the session id lands in request-scoped telemetry before any tool runs.
    session_trace.set(session_id)
    result = ComplaintResult(request_id=new_id('req'), session_id=session_id, status='refused' if refusal(text) else 'not_found')
    batch, received = None, None
    if result.status == 'refused':
        # [guard] deterministic refusal: the text never reaches any tool call.
        result.guardrail = {'code': 'POLICY_OVERRIDE_ATTEMPT', 'pii_masked': []}
        result.abstention = {'reason': 'This request cannot override the applicable rules.'}
    else:
        # Paste hygiene (issue #49): never look up orders across two emails.
        # [rule] issue #49: two emails in one box are never triaged together.
        mixed = multiple_emails(text)
        if mixed:
            result.status = 'ambiguous'
            result.clarification = {'question': mixed, 'hint': 'Clear the box, paste one customer email, then triage again.'}
            result.abstention = {'reason': mixed}
            return {'result': ComplaintResult.model_validate(result.model_dump(warnings=False)).model_dump(), 'source_version': None, 'received_date': None, 'effective_date': None, 'date_cutoff_version': 1, 'order_references': {}, 'messages': [{'role': 'user', 'text': '[Complaint withheld]'}, {'role': 'assistant', 'text': 'One email at a time is needed.'}]}
        # [rule] issue #47: compliments need no order lookup and never become complaints.
        if classify('', text) == 'compliment':
            # A compliment needs no order lookup (issue #47); no complaint is logged.
            result.status = 'not_found'
            drivers = list(dict.fromkeys(m.group(0) for m in DRIVER_RE.finditer(text)))
            thanks = (f"Pass the thanks to {'drivers ' if len(drivers) > 1 else 'driver '}"
                      f"{', '.join(drivers)}." if drivers else 'Pass the thanks to the driver.')
            result.abstention = {'reason': f'This is a compliment, not a complaint. No action needed. {thanks}'}
            result.limitations = ['Complaint text is withheld because free-text names cannot be reliably masked.']
            return {'result': ComplaintResult.model_validate(result.model_dump(warnings=False)).model_dump(), 'source_version': None, 'received_date': None, 'effective_date': effective_date, 'date_cutoff_version': 1, 'order_references': {}, 'messages': [{'role': 'user', 'text': '[Complaint withheld]'}, {'role': 'assistant', 'text': 'Compliment acknowledged; no action needed.'}]}
        # [rule] client Q40a: the assistant serves complaints only. An order-detail
        # request with no complaint content is refused and pointed at the order
        # system, citing the client's answer (issue #61 item 1).
        gate = lookup_gate(text)
        if gate == 'uncertain':
            # [guard] the keyword stage cannot decide; ask the optional LLM intent
            # gate on privacy-guarded text inside the bounded, timed call pool.
            class GateCall:
                def resolve(self, _):
                    return gate_llm.enquiry_or_complaint(text, out_dir=out_dir)
            try:
                # [trace] the bounded pool logs this call (tool=guardrail) with status and latency.
                decision = calls.resolve(GateCall(), '', timeout, tool='guardrail')
            except DependencyError:
                decision = None  # [honest] fail open: an unavailable gate never refuses a possible complaint
            if decision == 'ENQUIRY':
                gate = 'refuse'
        if gate == 'refuse':
            result.status = 'refused'
            result.guardrail = {'code': 'NON_COMPLAINT_LOOKUP', 'pii_masked': []}
            result.abstention = {'reason': 'The assistant is for complaints only. For order details, please use the order system.'}
            cite = client_rules.citation('Q40')
            if cite:
                # [cite] the refusal cites the pinned client rule that authorises it.
                result.citations = [Citation(n=1, source_id=cite['source_id'], type=cite['type'],
                                             ref=cite['ref'], locator=cite['locator'],
                                             record_key=cite['record_key'], label=cite['label'])]
            return {'result': ComplaintResult.model_validate(result.model_dump(warnings=False)).model_dump(), 'source_version': None, 'received_date': None, 'effective_date': effective_date, 'date_cutoff_version': 1, 'order_references': {}, 'messages': [{'role': 'user', 'text': '[Request withheld]'}, {'role': 'assistant', 'text': 'Order-detail requests are outside the assistant; use the order system.'}]}
        refs = order_references(text)
        if not refs:
            result.status = 'ambiguous'
            result.clarification = {'question': 'What is the order number?', 'hint': 'Provide the order reference to continue.'}
            result.abstention = {'reason': 'The complaint does not identify an order.'}
            return {'result': ComplaintResult.model_validate(result.model_dump(warnings=False)).model_dump(), 'source_version': None, 'received_date': None, 'effective_date': effective_date, 'date_cutoff_version': 1, 'order_references': {}, 'messages': [{'role': 'user', 'text': '[Complaint withheld]'}, {'role': 'assistant', 'text': 'An order reference is needed.'}]}
        raw = calls.resolve(provider, text, timeout)
        batch, received, candidates, citations = validate_source(raw, effective_date)
        matched = len(candidates)
        allowed = [(c, citations[c.citations[0]-1]) for c in candidates if c.system_version in refs.get(str(c.order_id), [])]
        candidates, citations = [], []
        for candidate, citation in allowed:
            citation.n = len(citations) + 1
            candidate.citations = [citation.n]
            candidates.append(candidate)
            citations.append(citation)
        # [guard] only the validated candidate allowlist reaches public cards: each
        # candidate renumbers to its own SQL lineage citation.
        result.candidates, result.citations = candidates, citations
        if len(candidates) > 1:
            # [rule] client Q12: when both systems are offered, ask the customer —
            # never guess the system from the reference spelling.
            result.status = 'ambiguous'
            numbers = sorted({str(c.order_id) for c in candidates})
            if len(numbers) > 1:
                # Say which orders are in play when one email names several (issue #49).
                question = f'This email names {len(numbers)} orders: {", ".join(numbers)}. Which order is relevant?'
            else:
                question = 'Which order is relevant?'
            result.clarification = {'question': question, 'hint': 'Choose one of the listed candidates.'}
            result.abstention = {'reason': 'The order identity is ambiguous.'}
        elif len(candidates) == 1:
            customer, postal = verified_order_fields(raw, candidates[0])
            # [rule] issue #45: complaint-record identity must corroborate the order before details show.
            if case_identity_mismatch(provider, timeout, calls, candidates[0].order_id, customer):
                # Ask before showing another person's order details.
                result.status = 'ambiguous'
                result.clarification = {'question': 'Does this order match the complaint?',
                                        'hint': 'The complaint record names a different customer. Check the order number; choose it only if it is correct.'}
                result.abstention = {'reason': 'The complaint record does not corroborate this order.'}
                candidates[0].evidence_for = 'The complaint record names a different customer; confirm the order number.'
            else:
                result.status = 'partial'
                # [guard] the verified order's display fields (customer, full postal)
                # go only to the saved session, never into lookups or model context.
                result.order = {'system_version': candidates[0].system_version, 'order_id': candidates[0].order_id, 'customer': customer, 'postal_code': postal, 'zone': None, 'driver_code': None, 'created': candidates[0].created, 'promised_date': candidates[0].promised_date, 'citations': candidates[0].citations}
                result.abstention = {'reason': 'The available records do not establish a supported resolution.'}
        else:
            # [honest] the abstention states the actual cause instead of blaming
            # the complaint date (issue #61): no record in the systems checked,
            # records excluded by the complaint-date cutoff, or the order exists
            # only in a system the complaint does not name (client Q12).
            if not raw.get('candidates'):
                reason = 'No order with this reference was found in the systems checked. Check the order reference and system version.'
            elif not matched:
                reason = ('No eligible order existed by the complaint date. Check the order reference and complaint date.'
                          if effective_date else
                          'No eligible order was found in the supplied records. Check the order reference.')
            else:
                reason = 'The order exists only in a system the complaint does not name. Check the order reference and system version.'
            result.abstention = {'reason': reason}
        result.limitations = ['Complaint text is withheld because free-text names cannot be reliably masked.', 'Delivery evidence and applicable policy have not been assessed.']
    # [guard] the pasted complaint text is never echoed back: responses carry only
    # structured results, and the transcript keeps a withheld placeholder instead.
    return {'result': ComplaintResult.model_validate(result.model_dump(warnings=False)).model_dump(), 'source_version': batch, 'received_date': received, 'effective_date': effective_date, 'date_cutoff_version': 1, 'candidate_hints_complete': True, 'order_references': refs if result.status != 'refused' else {}, 'messages': [{'role': 'user', 'text': '[Complaint withheld]'}, {'role': 'assistant', 'text': 'Complaint processed; see the saved result.'}]}
