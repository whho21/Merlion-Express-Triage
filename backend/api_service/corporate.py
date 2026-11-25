"""Verified corporate-account escalation (client Q16/Q17).

The client's rule: count complaints per corporate account by calendar month;
three or more in a month must go to the Head of CX. The logged count comes from
the cleaned case log (`clean_cases.review_flags.corporate_account`), never from
the customer's own claim in the email — and the complaint being triaged counts
as one of the month's complaints (it joins the log when handled). When no
verified history exists, the API says so instead of inferring an escalation.
"""
from __future__ import annotations

import re
from datetime import date

from backend.unstructured.emails import CORPORATE_RE

# Logic tags: [rule] client/guide business check · [cite] numbered citation added · [guard] refusal/PII/privacy boundary · [honest] abstain/limit/unknown · [tz] timezone assumption or conversion · [integrity] source/identity verification · [bound] size/timeout limits · [trace] telemetry
ESCALATION_THRESHOLD = 3


def account_in(text):
    """Return the first MERL-C-#### business account quoted in the complaint."""
    match = CORPORATE_RE.search(text or '')
    return match.group(0).upper() if match else None


def month_of(iso_date):
    """Reduce a YYYY-MM-DD complaint date to its calendar month."""
    if not isinstance(iso_date, str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', iso_date):
        return None
    try:
        return date.fromisoformat(iso_date).strftime('%Y-%m')
    except ValueError:
        return None


def valid_history(history):
    """Accept only a structured provider answer with a non-negative count."""
    if not isinstance(history, dict) or history.get('status') not in ('found', 'not_found'):
        return False
    # [honest] only the logged count is used; the email's own claim is never counted.
    count = history.get('count')
    if not isinstance(count, int) or isinstance(count, bool) or count < 0:
        return False
    return re.fullmatch(r'MERL-C-\d{4}', str(history.get('account', '')), re.I) is not None \
        and re.fullmatch(r'\d{4}-\d{2}', str(history.get('month', ''))) is not None


def apply_escalation(result, account, month, count, citation=None, basis=None):
    """Mutate a saved complaint result with the escalation rule.

    `count` is the month total including the complaint being triaged; `basis`
    states the arithmetic (e.g. '2 logged + this complaint (3)') so the agent
    can check it. Returns True when escalation applies. A recommendation
    becomes an approval case; without one, the limitation still tells the
    agent to escalate.
    """
    # [rule] client Q16/Q17: three or more complaints in a calendar month → Head of CX.
    if count < ESCALATION_THRESHOLD:
        return False
    reason = (f'Corporate account {account} has {basis or count} complaints in {month}; '
              'escalate to the Head of CX.')
    result.setdefault('limitations', []).append(reason)
    recommendation = result.get('recommendation')
    if recommendation:
        recommendation['approval_required'] = True
        recommendation['approver'] = 'Head of CX'
        if citation and citation not in recommendation['citations']:
            recommendation['citations'].append(citation)
    return True
