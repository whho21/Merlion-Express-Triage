"""Warnings when sources disagree (issue #46): the customer's claims vs the POD card vs the SQL order record.

The brief says "if sources disagree, say so and say which one we trust". This module compares, for ONE order:
  - block: the block the customer says they stay at, the block the customer says the photo shows, the block
    printed on the POD card, and the order record (from A's SQL validation of the card);
  - cash on delivery: the amount the order record says to collect vs what the POD card shows.

It returns warnings in the app's existing `Conflict` shape (backend/api_service/models.py: field, values[value,
source, citation], note) with one citation per value, so the API only has to number them and append them. It
copies block numbers and amounts only: never names, addresses, phones or email text.

For C (John), in evidence.gather() after the POD card is built (`record` = the POD record, `identity` = the order,
`claims` = claims_from_email(email_text) saved when the complaint arrived):

    found = conflicts.find_conflicts(record, claims, identity=identity)
    items, cites = conflicts.number_conflicts(found, start_n=start_n + len(bundle['citations']))
    bundle['conflicts'].extend(items); bundle['citations'].extend(cites)
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple

from . import emails

TRUSTED = ("high", "medium")
CLAIM_KEYS = ("stay_block", "pod_block")
BLOCK_RE = re.compile(r"^[0-9]{1,4}[A-Za-z]?$")

BLOCK_NOTE = ("The customer's block does not match our records. The order record and the POD photo agree, so we "
              "trust our records (client's answer: go with our records, but tell the agent the customer says "
              "something different).")
BLOCK_SQL_NOTE = ("The POD photo and the order record show different blocks. Check the photo by eye before "
                  "deciding; do not pick one silently.")
COD_NOTE = ("The cash on the POD slip does not match the order record. Show both and do not pick one silently "
            "(trap T-A08); check the driver's cash log before any refund.")


def _block(value: Any) -> Optional[str]:
    """Return a clean block number ('751', '12A') or None if the value is not a block number."""
    if value is None:
        return None
    text = str(value).strip().upper()
    text = re.sub(r"^(BLK|BLOCK)\s*", "", text)
    return text if BLOCK_RE.match(text) else None


def _money(value: Any) -> Optional[str]:
    """Format an amount as '$12.57', or None if it is not a number."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return f"${value:.2f}"


def _identity(record: Dict[str, Any], identity: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """The order key for citations: the caller's identity, else the POD record's own system and order."""
    if identity:
        return {"system_version": identity["system_version"], "order_id": identity["order_id"]}
    return {"system_version": record.get("source_system"), "order_id": record.get("order_id")}


def _pod_cite(record: Dict[str, Any], key: Dict[str, Any], field: str, label: str) -> Dict[str, Any]:
    return {"source_id": record.get("source_id"), "type": "image", "ref": record.get("image_ref"),
            "locator": f"field:{field}", "record_key": key, "label": label}


def _sql_cite(key: Dict[str, Any], label: str) -> Dict[str, Any]:
    return {"source_id": "sql:orders", "type": "sql", "ref": "merlion_express.orders",
            "locator": "system_version/order_id", "record_key": key, "label": label}


def _claim_cite(locator: Optional[str], label: str) -> Dict[str, Any]:
    return {"source_id": "complaint:email", "type": "document", "ref": "complaint email (this request)",
            "locator": locator or "body", "record_key": None, "label": label}


def claims_from_email(text: str) -> Tuple[Dict[str, Optional[str]], Dict[str, str]]:
    """Read the customer's block claims from a pasted email with A's email parser.

    Returns ({'stay_block': '357', 'pod_block': '779'}, {'stay_block': 'body:char:a-b', ...}). Block numbers
    and their positions only, so the result is safe to keep in a session (no names or contact details)."""
    record = emails.parse_email_text(text, "complaint:email", "complaint email (this request)")
    found = record.get("claims") or {}
    locators = (record.get("locators") or {}).get("claims") or {}
    claims = {key: _block(found.get(key)) for key in CLAIM_KEYS}
    if not any(claims.values()):
        # Pasted without the From/Date/Subject headers: the parser stops early, so read the text directly.
        for key, pattern in (("stay_block", emails.STAY_BLOCK_RE), ("pod_block", emails.POD_BLOCK_RE)):
            match = pattern.search(text)
            if match and _block(match.group(1)):
                claims[key] = _block(match.group(1))
                locators[key] = f"text:char:{match.start(1)}-{match.end(1)}"
    return claims, {key: locators[key] for key in CLAIM_KEYS if claims[key] and key in locators}


def find_conflicts(record: Optional[Dict[str, Any]], claims: Optional[Dict[str, Any]] = None, *,
                   claim_locators: Optional[Dict[str, str]] = None,
                   identity: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
    """Compare the claims, the POD card and the order record for one order; return [] when nothing disagrees.

    Each warning is {'field', 'note', 'values': [{'value', 'source', 'cite'}]}, where 'cite' is a citation
    without its number (number_conflicts() adds the numbers). A missing or failed POD record gives []."""
    if not record or record.get("status") == "failed":
        return []
    key = _identity(record, identity)
    fields = record.get("fields") or {}
    validation = record.get("validation") or {}
    matches = validation.get("matches_sql") if isinstance(validation.get("matches_sql"), dict) else {}
    claims = claims or {}
    claim_locators = claim_locators or {}
    warnings: List[Dict[str, Any]] = []

    block_field = fields.get("block") or {}
    card_block = _block(block_field.get("value")) if block_field.get("confidence") in TRUSTED else None
    if card_block:
        stay, pod_said = _block(claims.get("stay_block")), _block(claims.get("pod_block"))
        customer_differs = any(b and b != card_block for b in (stay, pod_said))
        if customer_differs or matches.get("block") is False:
            values = []
            if stay:
                values.append({"value": stay, "source": "Customer says they stay at block",
                               "cite": _claim_cite(claim_locators.get("stay_block"), "Customer's claim")})
            if pod_said:
                values.append({"value": pod_said, "source": "Customer says the POD photo shows block",
                               "cite": _claim_cite(claim_locators.get("pod_block"), "Customer's claim")})
            values.append({"value": card_block, "source": "POD photo shows block",
                           "cite": _pod_cite(record, key, "block", "POD block")})
            if matches.get("block") is True:
                values.append({"value": card_block, "source": "Order record (matches the POD photo)",
                               "cite": _sql_cite(key, "Order record")})
                note = BLOCK_NOTE
            elif matches.get("block") is False:
                values.append({"value": "different from the photo", "source": "Order record",
                               "cite": _sql_cite(key, "Order record")})
                note = BLOCK_SQL_NOTE
            else:
                note = BLOCK_NOTE.split(" The order record")[0] + " The order record was not checked."
            warnings.append({"field": "block", "note": note, "values": values})

    cod = validation.get("cod") if isinstance(validation.get("cod"), dict) else {}
    if cod.get("conflict"):
        sql_amount = _money(cod.get("sql"))
        card_amount = _money(cod.get("card"))
        values = []
        if sql_amount:
            values.append({"value": sql_amount, "source": "Order record: cash to collect",
                           "cite": _sql_cite(key, "Order record")})
        values.append({"value": card_amount or "no cash shown", "source": "POD slip: cash collected",
                       "cite": _pod_cite(record, key, "cod_on_card", "POD cash")})
        warnings.append({"field": "cash on delivery", "note": COD_NOTE, "values": values})
    return warnings


def number_conflicts(warnings: List[Dict[str, Any]], start_n: int) -> Tuple[List[Dict[str, Any]],
                                                                           List[Dict[str, Any]]]:
    """Give each distinct citation a number from start_n; return (conflicts in the API shape, citations)."""
    citations: List[Dict[str, Any]] = []
    seen: Dict[Tuple[Any, ...], int] = {}
    items = []
    for warning in warnings:
        values = []
        for value in warning["values"]:
            cite = value["cite"]
            sig = (cite["source_id"], cite["ref"], cite["locator"])
            if sig not in seen:
                seen[sig] = start_n + len(citations)
                citations.append({"n": seen[sig], **cite})
            values.append({"value": value["value"], "source": value["source"], "citation": seen[sig]})
        items.append({"field": warning["field"], "values": values, "note": warning["note"]})
    return items, citations
