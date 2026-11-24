"""Optional model selects only from reviewed phrases using a non-personal decision token."""
import json
import os
import re
import urllib.request
from pathlib import Path
from backend.unstructured.llm import settings, read_dotenv

# Logic tags: [rule] client/guide business check · [cite] numbered citation added · [guard] refusal/PII/privacy boundary · [honest] abstain/limit/unknown · [tz] timezone assumption or conversion · [integrity] source/identity verification · [bound] size/timeout limits · [trace] telemetry
PHRASES = {
    'apology': ('The verified evidence supports an apology for the late delivery.',
                'The recorded late delivery supports an apology.'),
    'abstain': ('The question cannot be answered from the saved verified evidence.',
                'The saved verified evidence is insufficient to answer this question.'),
    'refund': ('The saved assessment supports a calculated delivery-fee refund; verify payment and any required approval before acting.',
               'Check payment and any required approval before acting on the calculated delivery-fee refund.'),
    'trace': ('The saved assessment supports referral to customer service for a trace.',
              'Refer the saved case to customer service for a trace.'),
}


# [trace] every answered call is recorded to the local spend log (best effort);
# the path is a module attribute so tests can redirect it.
SPEND_LOG = Path(__file__).resolve().parents[2] / 'output' / 'unstructured' / 'spend_log.jsonl'


def log_spend(model, usage):
    """Record this answered call's token usage to SPEND_LOG; never raises."""
    if not isinstance(usage, dict) or not isinstance(usage.get('prompt_tokens'), int):
        return None  # test fakes and malformed replies carry no usage — nothing to log
    try:
        from collections import Counter
        from backend.unstructured.extract_images import record_spend
        counts = Counter(prompt_tokens=int(usage['prompt_tokens']),
                         completion_tokens=int(usage.get('completion_tokens') or 0))
        return record_spend(SPEND_LOG.parent, model, counts, tool='answer')
    except Exception:  # [honest] spend logging must never break the answer
        return None


def select_answer(outcome):
    phrases = PHRASES.get(outcome)
    if phrases is None:
        return None
    fallback = phrases[0]
    root = Path(__file__).resolve().parents[2]
    model = os.environ.get('CAPSTONE_ANSWER_MODEL', read_dotenv(root / '.env').get('CAPSTONE_ANSWER_MODEL', ''))
    config = settings(root)
    key, base = config['api_key'], config['base_url']
    if not key or not re.fullmatch(r'[A-Za-z0-9._-]{1,80}', model):
        return fallback
    # [guard] the model sees only an allowlisted outcome label and answers A or B.
    payload = json.dumps({'model': model, 'temperature': 0, 'max_tokens': 12,
                          'messages': [{'role': 'system', 'content': 'Choose a wording style. Return exactly A or B.'},
                                       {'role': 'user', 'content': outcome}]}).encode()
    request = urllib.request.Request(base.rstrip('/') + '/chat/completions', data=payload,
        headers={'Authorization': 'Bearer ' + key, 'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(request, timeout=3) as response:
            body = response.read(4097)
        # [bound] oversized model output is discarded for the deterministic phrase.
        if len(body) > 4096:
            return fallback
        parsed = json.loads(body)
        # [trace] record the token usage of every real model call.
        log_spend(model, parsed.get('usage'))
        token = parsed['choices'][0]['message']['content']
        return phrases[1] if token == 'B' else fallback
    # [guard] any model failure keeps the deterministic fallback phrase.
    except Exception:
        return fallback


# ---- GPS card wording -------------------------------------------------------
# The backend computes every GPS fact (gps.closest_ping) as display slots. The
# model only writes the sentence around {placeholders}; it never sees or writes a
# number, and its own words may not describe timing, movement, distance or the
# customer (#111 review: a number check alone does not check meaning). The slots
# are filled in by code after the template passes.
GPS_SLOTS = {
    'closest_ping_time': 'time (HH:MM, Singapore) of the recorded GPS ping closest to the recorded delivery time',
    'timing': 'how far that ping is from the recorded delivery time, e.g. "N min after the recorded delivery time"',
    'movement': 'the speed recorded at that ping, e.g. "at a recorded speed of N km/h"',
    'near_count': 'how many of the pings in the hour around delivery are within the radius, e.g. "N of M pings"',
    'radius': 'the radius used for that count, in metres',
}
GPS_REQUIRED = ('closest_ping_time', 'timing', 'movement', 'near_count')
GPS_FALLBACK = ('The closest recorded GPS ping was at {closest_ping_time}, {timing}, {movement}; '
                '{near_count} in the hour around delivery were within {radius} of it.')
# Words that would add a claim the slots do not make.
GPS_CLAIM_WORDS = re.compile(
    r"\b(stop\w*|stationary|parked|idle|wait\w*|moving|move\w*|drov\w*|driv(?:e|es|ing)|travel\w*|arriv\w*|left|"
    r"reach\w*|near\w*|far|away|close|closer|before|after|early|earlier|late|later|delivered|address|customer|home|"
    r"door|block|prove\w*|proof|confirm\w*|shows?|showed|definitely|certainly|clearly|likely|probably|guarantee\w*)\b",
    re.I)


def gps_template_ok(template):
    """[guard] placeholders only for facts: no digits, no claim words, each required slot once."""
    if not isinstance(template, str):
        return False
    template = template.strip()
    if not 20 <= len(template) <= 240 or '\n' in template or not template.endswith('.'):
        return False
    names = re.findall(r'\{(\w+)\}', template)
    if any(n not in GPS_SLOTS for n in names) or any(names.count(r) != 1 for r in GPS_REQUIRED):
        return False
    words = re.sub(r'\{\w+\}', ' ', template)
    if re.search(r'[0-9{}]', words) or GPS_CLAIM_WORDS.search(words):
        return False
    return True


def fill_gps(template, slots):
    return re.sub(r'\{(\w+)\}', lambda m: slots[m.group(1)], template)


def gps_fallback(slots):
    """Deterministic sentence used when the model is off, fails or its template is rejected."""
    return fill_gps(GPS_FALLBACK, slots)


def describe_gps(slots):
    """One plain sentence about the GPS facts for the agent; never raises."""
    fallback = gps_fallback(slots)
    root = Path(__file__).resolve().parents[2]
    model = os.environ.get('CAPSTONE_ANSWER_MODEL', read_dotenv(root / '.env').get('CAPSTONE_ANSWER_MODEL', ''))
    try:
        config = settings(root)
    except Exception:
        return fallback
    key, base = config['api_key'], config['base_url']
    if not key or not re.fullmatch(r'[A-Za-z0-9._-]{1,80}', model):
        return fallback
    # [guard] the model receives only the placeholder names and what they mean:
    # no numbers, no order, driver, customer or address.
    payload = json.dumps({'model': model, 'temperature': 0, 'max_tokens': 80, 'messages': [
        {'role': 'system', 'content': (
            'Write one plain English sentence template (under 30 words) for a customer-service agent about GPS '
            'records around a recorded delivery time. Use each of these placeholders exactly once, written in curly '
            'braces: {closest_ping_time}, {timing}, {movement}, {near_count}; you may also use {radius}. Do not write '
            'any numbers or times yourself, and do not describe timing, movement, distance, the delivery outcome or '
            'the customer except through the placeholders. Return only the sentence.')},
        {'role': 'user', 'content': json.dumps(GPS_SLOTS)}]}).encode()
    request = urllib.request.Request(base.rstrip('/') + '/chat/completions', data=payload,
        headers={'Authorization': 'Bearer ' + key, 'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(request, timeout=4) as response:
            body = response.read(8193)
        if len(body) > 8192:
            return fallback
        parsed = json.loads(body)
        log_gps_spend(model, parsed.get('usage'))
        template = parsed['choices'][0]['message']['content'].strip()
        return fill_gps(template, slots) if gps_template_ok(template) else fallback
    except Exception:
        return fallback


def log_gps_spend(model, usage):
    """[trace] record the GPS wording call as one paid complaint-flow call; never raises."""
    if not isinstance(usage, dict) or not isinstance(usage.get('prompt_tokens'), int):
        return None
    try:
        from collections import Counter
        from backend.unstructured.extract_images import record_spend
        counts = Counter(paid_call=1, prompt_tokens=int(usage['prompt_tokens']),
                         completion_tokens=int(usage.get('completion_tokens') or 0))
        return record_spend(SPEND_LOG.parent, model, counts, tool='gps_summary')
    except Exception:
        return None
