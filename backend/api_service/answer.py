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
