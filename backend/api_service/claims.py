"""Safe customer claims (issue #46): what the complaint email claims, kept for conflict checks.

Only non-personal values leave the parser: block numbers, money amounts, a
delivery-status token and an order-age number, each with a body locator. Names,
addresses, phones and the email text itself are never stored or returned.
"""
from __future__ import annotations

import re
from datetime import date, timedelta

from backend.unstructured import conflicts
from backend.unstructured.emails import AMOUNT_EXTRA_RE, DAYS_AGO_RE, STATUS_CLAIM_RE

# Logic tags: [rule] client/guide business check · [cite] numbered citation added · [guard] refusal/PII/privacy boundary · [honest] abstain/limit/unknown · [tz] timezone assumption or conversion · [integrity] source/identity verification · [bound] size/timeout limits · [trace] telemetry
SAFE_KEYS = ('stay_block', 'pod_block', 'days_ago', 'amount_extra', 'status_claimed')
# [rule] "I ordered 7 days ago" is approximate; only a clear disagreement is a warning.
ORDER_AGE_TOLERANCE_DAYS = 3

DISPLAY_STATUS = {'IN_TRANSIT': 'still in transit', 'DELIVERED': 'delivered',
                  'RETURNED': 'returned', 'FAILED_ATTEMPT': 'not delivered after an attempt'}


def safe_claims(text):
    """Extract the allowlisted claims and locators from a pasted complaint email.

    Returns ({'stay_block': '357', 'days_ago': 7, ...}, {'stay_block': 'body:char:a-b', ...}).
    """
    # [guard] the allowlist is the only thing that leaves the parser.
    claims, locators = conflicts.claims_from_email(text)
    claims, locators = dict(claims), dict(locators)
    for key, pattern, cast in (('days_ago', DAYS_AGO_RE, int),
                               ('amount_extra', AMOUNT_EXTRA_RE, float),
                               ('status_claimed', STATUS_CLAIM_RE, str)):
        match = pattern.search(text or '')
        if not match:
            continue
        try:
            value = cast(match.group(1))
        except (TypeError, ValueError):
            continue
        claims[key] = value
        locators[key] = f'text:char:{match.start(1)}-{match.end(1)}'
    return ({key: claims[key] for key in SAFE_KEYS if claims.get(key) is not None},
            {key: locators[key] for key in SAFE_KEYS if key in locators})


def display_status(value):
    """Human wording for a status token; unknown values stay lower-case."""
    return DISPLAY_STATUS.get(str(value).upper(), str(value).lower())


def claimed_order_date(days_ago, email_date):
    """The order date the customer's 'N days ago' claim implies, or None."""
    if not isinstance(days_ago, int) or isinstance(days_ago, bool) or days_ago < 0:
        return None
    if not isinstance(email_date, date):
        return None
    return email_date - timedelta(days=days_ago)


def order_age_gap_days(created, email_date, days_ago):
    """Days between the record's order date and the claim's implied date, or None."""
    claimed = claimed_order_date(days_ago, email_date)
    if claimed is None or not isinstance(created, (date, str)):
        return None
    try:
        created_date = created if isinstance(created, date) else date.fromisoformat(str(created)[:10])
    except ValueError:
        return None
    return (created_date - claimed).days


def age_disagrees(created, email_date, days_ago):
    # [rule] issue #46: the claim becomes a published conflict only beyond the
    # tolerance — approximation is normal, contradiction is not.
    gap = order_age_gap_days(created, email_date, days_ago)
    return gap is not None and abs(gap) >= ORDER_AGE_TOLERANCE_DAYS
