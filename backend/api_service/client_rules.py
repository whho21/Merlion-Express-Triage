"""[cite] Verify client rule wording before citing a supported operational rule.

The operational rules live in their own tracked workbook (`client_rules.xlsx`), separate from the
clarifications log. A row is citable only when its ID and verbatim answer match the pinned values,
its status is confirmed-answered, and the file is unchanged across the read. The file path is
configuration (`CAPSTONE_CLIENT_RULES_PATH`), not a hard-coded documentation link.
"""
import hashlib
import os
from pathlib import Path

from backend.unstructured.xlsx import XlsxError, read_workbook

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_REF = 'backend/api_service/client_rules.xlsx'
SHEET = 'Client Q&A'
# Logic tags: [rule] client/guide business check · [cite] numbered citation added · [guard] refusal/PII/privacy boundary · [honest] abstain/limit/unknown · [integrity] source/identity verification · [bound] size/timeout limits · [trace] telemetry
# [rule] Verbatim client answers the API executes, keyed by rule ID (never paraphrased).
ANSWERS = {
    'Q10': 'Cash on delivery. The amount in our system is what the driver should have collected. The slip is what the driver wrote down at the door. If they don\'t match, flag it so my team can check whether the customer was over- or under-charged.',
    'Q14': "Refunds. We don't know what's inside a parcel. The customer has to show a receipt. The delivery fee they paid is the rate card price plus GST. A video counts as a photo.",
    'Q16': "Approvals and business customers. Yes, flag any refund over $50 that I haven't approved. We don't mark business customers in the log, so you'll only know it's one when the customer quotes their business account number. Count \"three complaints in a month\" by calendar month.",
    'Q17': 'Parcel still in transit after the promised date. Send it to my team to trace.',
    'Q29': '"Delivered" but the customer says it never came, and no proof of delivery. Send it to my team to trace straight away.',
    # [rule] client Q43 (22 Nov): the assumed split is confirmed — clean/sealed slip
    # rejects, incomplete data refers — with one addition: an opened slip means
    # investigate, goodwill voucher up to $20. Verbatim, matching client_rules.xlsx
    # row 44 (the citation check compares the whole cell, including the question echo).
    'Q43': ('Q43 (assumed rules — please confirm or correct) — When an item is reported missing with a clean POD slip, we reject the claim and point the customer to the merchant, per the guide. When our data is incomplete (no slip, no photo, or no item value for lost parcels), we\'ll refer the case to your team instead of proposing an amount ourselves — is that the right split?\n'
            'Client Answer: Q43. Yes. One addition: if the slip says the box was opened, don\u2019t reject. Investigate, and a goodwill voucher of up to $20 is allowed.'),
    # [rule] client Q40 (21 Nov): the assistant serves complaints only; order-detail
    # requests are refused and pointed at the order system. Verbatim answer, which
    # must match client_rules.xlsx exactly (the citation check compares them).
    'Q40': ('Q40a. The assistant is for complaints only. If someone asks it for an address or a driver without a complaint, it should say no and point them to our normal order system. That is where my agents look things up, and it keeps a record of who looked.\n\n'
            'Q40b. No names on the candidate cards. Order number, status, zone and masked postal code are enough. My agents confirm the order with the customer first, then the name can appear.'),
}


def _rules_ref():
    return os.environ.get('CAPSTONE_CLIENT_RULES_PATH', '').strip() or DEFAULT_REF


def citation(rule):
    """Return the citation for one client rule ID (e.g. 'Q17'), or None when the pinned wording no longer matches."""
    # [honest] an unrecognised rule ID or any doubt about the workbook yields None:
    # the caller drops the citation instead of citing an unverified client rule.
    rule = str(rule).strip()
    if rule not in ANSWERS:
        return None
    ref = _rules_ref()
    path = ROOT / ref
    try:
        # [integrity] hash before and after the read: a workbook edited mid-read
        # invalidates the citation.
        before = hashlib.sha256(path.read_bytes()).hexdigest()
        match = next(((number, values) for number, values in read_workbook(path)[SHEET]
                      if len(values) > 4 and isinstance(values[0], str) and values[0].strip() == rule), None)
        if match is None:
            return None
        number, values = match
        # [integrity] the citation survives only with the exact pinned client answer and a confirmed status.
        if values[3] != ANSWERS[rule] or values[4] != 'Client Answered':
            return None
        if hashlib.sha256(path.read_bytes()).hexdigest() != before:
            return None
    except (OSError, ValueError, KeyError, IndexError, XlsxError):
        return None
    # [cite] the returned source_id/locator point at the exact workbook row, so any
    # reviewer can open the pinned client answer behind a recommendation or referral.
    return {'source_id': f'client:{rule}', 'type': 'document', 'ref': ref,
            'locator': f'sheet:{SHEET}|row:{number}', 'record_key': None,
            'label': f'Client {rule}'}
