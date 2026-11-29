"""Optional LLM gates for ambiguous text only.

Deterministic handling stays deterministic: clear complaints, explicit
information requests and policy overrides are decided by keyword rules and
never sent to a model. Only the ambiguous residue reaches the LLM:
`enquiry_or_complaint` decides enquiry vs complaint for the lookup gate's
'uncertain' bucket, and `classify_category` picks one allowlisted category
for text the keyword classifier leaves 'unclassified'. Both fail open.
"""
import json
import os
import re
import time
import urllib.error
import urllib.request
from pathlib import Path

from backend.unstructured.extract_images import record_spend
from backend.unstructured.llm import estimate_cost, log_telemetry, read_dotenv, settings
from backend.unstructured.masking import privacy_guard

# Logic tags: [rule] client/guide business check · [cite] numbered citation added · [guard] refusal/PII/privacy boundary · [honest] abstain/limit/unknown · [tz] timezone assumption or conversion · [integrity] source/identity verification · [bound] size/timeout limits · [trace] telemetry

# [bound] the gate sends at most 4000 guarded characters, accepts one 3 s attempt and a
# 4 KB reply; anything larger is discarded rather than parsed.
SYSTEM_PROMPT = ('You gate a complaint-triage assistant that only handles customer complaint emails '
                 'about deliveries. Decide whether the text reports a delivery problem or asks for '
                 'order, driver or status information. Reply with exactly one word: COMPLAINT or ENQUIRY. '
                 'A question that only asks where a parcel is, or about its status, with no problem '
                 'stated, is an ENQUIRY.')
MAX_PROMPT_CHARS = 4000
MAX_BODY_BYTES = 4096
CALL_TIMEOUT_S = 3.0

# [guard] the category verdict is one allowlisted token; the model never invents a
# category, and anything outside the list (or 'UNCLASSIFIED') leaves the keyword
# verdict in force. 'compliment' is excluded: it is handled deterministically.
CATEGORY_TOKENS = ('late', 'where_is_parcel', 'thrown_over_gate', 'wrong_address',
                   'cod_wrong', 'missing_item')
CATEGORY_PROMPT = (
    'You classify customer complaint emails about deliveries for a triage assistant. '
    'Keyword rules could not place this text, so choose the single best category. '
    'Reply with exactly one token from this list:\n'
    'late - delivery arrived after the promised date\n'
    'where_is_parcel - parcel not received, lost, or delivery failed\n'
    'thrown_over_gate - parcel damaged, thrown, crushed, torn or broken\n'
    'wrong_address - delivered to the wrong address or block\n'
    'cod_wrong - wrong cash-on-delivery amount collected\n'
    'missing_item - an item is missing from the parcel\n'
    'If none fits, reply UNCLASSIFIED.')


def _transport(url, headers, body, timeout):
    """POST one chat completion with the standard library and return (status, body bytes)."""
    request = urllib.request.Request(url, data=body, headers=headers, method='POST')
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, response.read(MAX_BODY_BYTES + 1)
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read(MAX_BODY_BYTES + 1)


def _record(out_dir, model, ok, usage, started, error, tool='guardrail'):
    """Best-effort telemetry and spend for one gate call; never raises."""
    # [trace] counts, latency and cost only — never the prompt, the guarded text or the verdict.
    if not out_dir:
        return
    try:
        out = Path(out_dir)
        out.mkdir(parents=True, exist_ok=True)
        prompt_tokens = int((usage or {}).get('prompt_tokens') or 0)
        completion_tokens = int((usage or {}).get('completion_tokens') or 0)
        log_telemetry(out / 'telemetry.jsonl', tool=tool, status='ok' if ok else 'failed',
                      model=model, latency_ms=int((time.monotonic() - started) * 1000),
                      prompt_tokens=prompt_tokens, completion_tokens=completion_tokens,
                      cost_usd=estimate_cost(model, prompt_tokens, completion_tokens),
                      error=type(error).__name__ if error is not None else None)
        # [trace] the spend log is read by weekly reporting; keys match its pinned schema.
        record_spend(out, model, {'paid_call': 1 if ok else 0, 'failed_call': 0 if ok else 1,
                                  'cache_hit': 0, 'prompt_tokens': prompt_tokens,
                                  'completion_tokens': completion_tokens}, tool=tool)
    except Exception:
        pass  # [honest] observability must never break triage


def _ask(system_prompt, text, max_tokens, out_dir, transport, tool):
    """One bounded, privacy-guarded chat call; returns the stripped reply or None.

    Shared by both gates. A missing key/model, a transport failure or an oversized
    reply all yield None (fail open). Telemetry/spend are recorded under `tool`.
    """
    root = Path(__file__).resolve().parents[2]
    model = os.environ.get('CAPSTONE_ANSWER_MODEL', read_dotenv(root / '.env').get('CAPSTONE_ANSWER_MODEL', ''))
    config = settings(root)
    key, base = config['api_key'], config['base_url']
    if not key or not re.fullmatch(r'[A-Za-z0-9._-]{1,80}', model):
        return None  # [guard] gate disabled: the keyword-only gate stays in force, nothing is sent
    # [guard] privacy_guard(text) is the only thing that leaves the machine.
    guarded, _ = privacy_guard(text or '')
    payload_body = json.dumps({'model': model, 'temperature': 0, 'max_tokens': max_tokens,
                               'messages': [{'role': 'system', 'content': system_prompt},
                                            {'role': 'user', 'content': guarded[:MAX_PROMPT_CHARS]}]}).encode('utf-8')
    url = base.rstrip('/') + '/chat/completions'
    headers = {'Authorization': 'Bearer ' + key, 'Content-Type': 'application/json'}
    transport = transport or _transport
    started = time.monotonic()
    ok, error, usage = False, None, {}
    try:
        status, body = transport(url, headers, payload_body, CALL_TIMEOUT_S)
        # [bound] one 3 s attempt, and an oversized reply is discarded, never parsed.
        if status != 200 or len(body) > MAX_BODY_BYTES:
            raise RuntimeError(f'gate endpoint returned HTTP {status}')
        payload = json.loads(body)
        ok = True
        usage = payload.get('usage') or {}
        return payload['choices'][0]['message']['content'].strip()
    except Exception as exc:
        error = exc
        return None  # fail open: an unavailable gate never refuses a possible complaint
    finally:
        _record(out_dir, model, ok, usage, started, error, tool=tool)


def enquiry_or_complaint(text, out_dir=None, transport=None):
    """Ask the configured model whether uncertain text is a COMPLAINT or an ENQUIRY.

    Returns 'ENQUIRY', 'COMPLAINT' or None. None means undecided: the caller must
    proceed, so a missing key, a model failure or an unreadable answer can never
    refuse a possible complaint. transport(url, headers, body, timeout) is injected
    in tests; no test touches the network.
    """
    token = (_ask(SYSTEM_PROMPT, text, 2, out_dir, transport, tool='guardrail') or '').upper()
    # [guard] the verdict is a single allowlisted token; model text is never executed or shown.
    if token.startswith('ENQUIRY'):
        return 'ENQUIRY'
    if token.startswith('COMPLAINT'):
        return 'COMPLAINT'
    return None  # [honest] an unreadable verdict is an undecided gate, not a refusal


def classify_category(text, out_dir=None, transport=None):
    """Ask the configured model for one allowlisted category for unclassified text.

    Returns a category name from CATEGORY_TOKENS, or None. None means undecided:
    the keyword verdict 'unclassified' stays in force, so a missing key, a model
    failure or an off-list answer never invents a category. Only ambiguous text
    reaches this call — clear complaints, information requests and policy
    overrides are decided deterministically upstream and never sent to a model.
    """
    token = (_ask(CATEGORY_PROMPT, text, 12, out_dir, transport, tool='classification') or '')
    token = token.strip().strip('.').lower()
    # [guard] only an exact allowlisted token is accepted; anything else is undecided.
    if token in CATEGORY_TOKENS:
        return token
    return None
