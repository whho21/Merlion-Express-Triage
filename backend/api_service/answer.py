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
# The backend computes every GPS number (gps.position_at_delivery); the model only words
# them for the agent. Anything it adds that was not given is rejected.
GPS_BANNED = re.compile(r'\b(address|customer|home|door|proves?|proof|confirm\w*|definitely|certainly|guarantee\w*)\b', re.I)


def gps_fallback(n):
    """Deterministic sentence used when the model is off, fails or adds facts."""
    when = ('at the delivery time' if n['closest_ping_is'] == 'at'
            else f"{n['minutes_from_delivery']} min {n['closest_ping_is']} delivery")
    return (f"The driver's closest GPS ping was at {n['closest_ping_time']}, {when}, at "
            f"{n['speed_at_closest_ping_kmh']} km/h; {n['pings_within_200m_of_stop']} of {n['pings_in_window']} "
            f"pings in the hour around delivery were within 200 m of that position.")


def _allowed_numbers(n):
    allowed = {'200', '1'}  # the 200 m band and "one hour"
    for value in n.values():
        text = str(value)
        allowed.add(text)
        allowed.update(re.findall(r'\d+', text))
    return allowed


def gps_words_ok(text, n):
    """[guard] one short sentence, only the given numbers, no claims about the customer."""
    if not isinstance(text, str):
        return False
    text = text.strip()
    if not 20 <= len(text) <= 300 or '\n' in text or GPS_BANNED.search(text):
        return False
    allowed = _allowed_numbers(n)
    return all(tok in allowed for tok in re.findall(r'\d+(?::\d+)?', text))


def describe_gps(numbers):
    """One plain sentence about the GPS facts for the agent; never raises."""
    fallback = gps_fallback(numbers)
    root = Path(__file__).resolve().parents[2]
    model = os.environ.get('CAPSTONE_ANSWER_MODEL', read_dotenv(root / '.env').get('CAPSTONE_ANSWER_MODEL', ''))
    try:
        config = settings(root)
    except Exception:
        return fallback
    key, base = config['api_key'], config['base_url']
    if not key or not re.fullmatch(r'[A-Za-z0-9._-]{1,80}', model):
        return fallback
    # [guard] the model sees only computed, non-personal numbers (no order, driver,
    # customer or address), and its sentence is checked before it is shown.
    payload = json.dumps({'model': model, 'temperature': 0, 'max_tokens': 80, 'messages': [
        {'role': 'system', 'content': (
            'You write one plain English sentence (under 40 words) for a customer-service agent, describing '
            'driver GPS facts around a recorded delivery time. Use only the numbers given, with the units given '
            '(times are Singapore time, distances in metres from the driver\'s own GPS position at the delivery time; '
            'the driver may have been moving, so do not call it a stop). '
            'Do not mention the customer, the address or the door, and do not say the GPS proves or confirms anything.')},
        {'role': 'user', 'content': json.dumps(numbers)}]}).encode()
    request = urllib.request.Request(base.rstrip('/') + '/chat/completions', data=payload,
        headers={'Authorization': 'Bearer ' + key, 'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(request, timeout=4) as response:
            body = response.read(8193)
        if len(body) > 8192:
            return fallback
        parsed = json.loads(body)
        log_gps_spend(model, parsed.get('usage'))
        text = parsed['choices'][0]['message']['content'].strip()
        return text if gps_words_ok(text, numbers) else fallback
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
