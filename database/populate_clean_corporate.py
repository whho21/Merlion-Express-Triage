#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import re
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import mysql.connector


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_EMAILS_PATH = ROOT / "output" / "unstructured" / "emails.jsonl"
CORPORATE_RE = re.compile(r"MERL-C-\d{4}", re.I)
SINGAPORE = ZoneInfo("Asia/Singapore")


def parse_args():
    parser = argparse.ArgumentParser(
        description="Populate clean-case corporate accounts from verified emails."
    )
    parser.add_argument("--database", default="merlion_express")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=3306)
    parser.add_argument("--user", default="root")
    parser.add_argument("--password", default="capstone")
    parser.add_argument(
        "--emails",
        type=Path,
        default=DEFAULT_EMAILS_PATH,
        help="Path to the generated emails.jsonl file.",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Validate the generated email file without modifying MySQL.",
    )
    return parser.parse_args()


def review_flags(value):
    if value is None:
        return {}
    if isinstance(value, dict):
        return dict(value)
    if isinstance(value, str):
        parsed = json.loads(value)
        if not isinstance(parsed, dict):
            raise ValueError("clean_cases.review_flags must be a JSON object")
        return parsed
    raise ValueError("clean_cases.review_flags must be JSON")


def load_corporate_emails(path):
    links = []
    with path.open(encoding="utf-8") as stream:
        for line_number, line in enumerate(stream, start=1):
            if not line.strip():
                continue
            record = json.loads(line)
            if not isinstance(record, dict):
                raise ValueError(
                    f"Corporate email record on line {line_number} must be an object"
                )
            account = record.get("corporate_account")
            if account is None:
                continue
            if (
                not isinstance(account, str)
                or CORPORATE_RE.fullmatch(account) is None
                or not isinstance(record.get("order_numbers"), list)
                or len(record["order_numbers"]) != 1
                or not isinstance(record.get("received_at"), str)
                or not isinstance(record.get("sender"), str)
                or (
                    record.get("system_hint") is not None
                    and record.get("system_hint") not in {"v1", "v2"}
                )
                or not isinstance(
                    record.get("source_id") or record.get("ref"), str
                )
            ):
                raise ValueError(
                    f"Invalid corporate email record on line {line_number}"
                )
            try:
                order_id = int(record["order_numbers"][0])
            except (TypeError, ValueError) as exc:
                raise ValueError(
                    f"Invalid order reference on line {line_number}"
                ) from exc
            try:
                received_at = datetime.fromisoformat(record["received_at"])
                if received_at.tzinfo is None:
                    raise ValueError("received_at has no timezone")
                received_on = received_at.astimezone(SINGAPORE).date()
            except ValueError as exc:
                raise ValueError(
                    f"Invalid received_at on line {line_number}"
                ) from exc
            links.append(
                {
                    "account": account.upper(),
                    "order_id": order_id,
                    "system_hint": record.get("system_hint"),
                    "received_on": received_on,
                    "sender": record["sender"].strip().casefold(),
                    "email_ref": str(record.get("source_id") or record["ref"]),
                }
            )
    return links


def match_corporate_emails(cases, email_links):
    matches = {}
    unresolved = []
    for email_link in email_links:
        candidates = []
        for case in cases:
            opened_on = case.get("opened_on")
            if (
                case.get("order_id") == email_link["order_id"]
                and email_link["sender"] in case.get("contacts", set())
                and (
                    email_link.get("system_hint") is None
                    or case.get("system_version")
                    == email_link["system_hint"]
                )
                and opened_on is not None
                and timedelta(0)
                <= opened_on - email_link["received_on"]
                <= timedelta(days=1)
            ):
                candidates.append(case)
        if not candidates:
            unresolved.append(email_link["email_ref"])
            continue
        for case in candidates:
            match = matches.setdefault(
                case["case_id"],
                {
                    "accounts": set(),
                    "email_refs": set(),
                },
            )
            match["accounts"].add(email_link["account"])
            match["email_refs"].add(email_link["email_ref"])
    return matches, unresolved


def enrich_review_flags(value, match):
    flags = review_flags(value)
    if match is None:
        return flags, "unchanged"

    if flags.get("corporate_account_source") == "conflict":
        candidates = flags.get("corporate_account_candidates")
        if not isinstance(candidates, list) or not all(
            isinstance(candidate, str) for candidate in candidates
        ):
            raise ValueError("corporate account conflict candidates must be strings")
        prior_accounts = {candidate.upper() for candidate in candidates}
    else:
        account = flags.get("corporate_account")
        if account is not None and not isinstance(account, str):
            raise ValueError("corporate_account review flag must be a string or null")
        prior_accounts = {account.upper()} if account else set()

    accounts = sorted(match["accounts"])
    candidates = sorted(prior_accounts | set(accounts))
    if len(accounts) != 1 or len(candidates) != 1:
        flags["corporate_account"] = None
        flags["corporate_account_source"] = "conflict"
        flags["corporate_account_candidates"] = candidates
        return flags, "conflict"

    flags["corporate_account"] = accounts[0]
    flags["corporate_account_source"] = "complaint_email"
    flags["corporate_account_email_refs"] = sorted(match["email_refs"])
    flags.pop("corporate_account_candidates", None)
    return flags, "linked"


def main():
    args = parse_args()
    email_links = load_corporate_emails(args.emails)
    if args.check:
        print(f"Corporate email links valid: {len(email_links)}")
        return

    connection = mysql.connector.connect(
        host=args.host,
        port=args.port,
        user=args.user,
        password=args.password,
        database=args.database,
        charset="utf8mb4",
    )

    try:
        cursor = connection.cursor(dictionary=True)
        cursor.execute(
            """
            SELECT c.case_id, c.case_no, c.opened_on, c.system_version,
                   c.order_id, c.review_flags,
                   JSON_UNQUOTE(
                       JSON_EXTRACT(r.raw_values, '$.\"Contact\".value')
                   ) AS contact
            FROM clean_cases c
            JOIN clean_case_members m ON m.case_id = c.case_id
            JOIN raw_case_log r ON r.raw_case_id = m.raw_case_id
            """
        )
        cases_by_id = {}
        for row in cursor.fetchall():
            case = cases_by_id.setdefault(
                row["case_id"],
                {
                    key: row[key]
                    for key in (
                        "case_id",
                        "case_no",
                        "opened_on",
                        "system_version",
                        "order_id",
                        "review_flags",
                    )
                },
            )
            case.setdefault("contacts", set())
            if isinstance(row["contact"], str) and row["contact"].strip():
                case["contacts"].add(row["contact"].strip().casefold())
        cases = list(cases_by_id.values())
        matches, unresolved = match_corporate_emails(cases, email_links)
        linked = 0
        conflicts = 0

        for case in cases:
            match = matches.get(case["case_id"])
            flags, outcome = enrich_review_flags(case["review_flags"], match)
            if outcome == "unchanged":
                continue
            if outcome == "linked":
                linked += 1
            else:
                conflicts += 1

            cursor.execute(
                """
                UPDATE clean_cases
                SET review_flags = %s
                WHERE case_id = %s
                """,
                (json.dumps(flags, sort_keys=True), case["case_id"]),
            )

        connection.commit()
        cursor.close()
        print(f"Corporate email links read: {len(email_links)}")
        print(f"Corporate clean-case rows linked: {linked}")
        print(f"Corporate clean-case conflicts: {conflicts}")
        print(f"Corporate emails unresolved: {len(unresolved)}")
        if unresolved:
            print("Unresolved email refs: " + ", ".join(unresolved))
    finally:
        connection.close()


if __name__ == "__main__":
    main()
