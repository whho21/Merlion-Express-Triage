#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

import mysql.connector


DEFAULT_RULE_VERSION = "case-clean-v0.1"


def parse_args():
    parser = argparse.ArgumentParser(
        description="Create provisional clean_cases and clean_case_members."
    )
    parser.add_argument("--database", default="scratch_merlion")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=3306)
    parser.add_argument("--user", default="root")
    parser.add_argument("--password", default="capstone")
    parser.add_argument(
        "--rule-version",
        default=DEFAULT_RULE_VERSION,
    )
    return parser.parse_args()


def hashlib_sha256(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()[:16]


def parse_decimal(value):
    if value is None:
        return None, "missing"
    if isinstance(value, (int, float, Decimal)):
        text = str(value)
    elif isinstance(value, str):
        text = value.strip().replace("S$", "").replace("$", "").replace(",", "")
    else:
        return None, "unparsed"

    try:
        amount = Decimal(text)
        return amount.quantize(Decimal("0.01")), "parsed"
    except (InvalidOperation, ValueError):
        return None, "unparsed"


def parse_ambiguous_date(value):
    if value is None:
        return None, "missing"

    if isinstance(value, (datetime, date)):
        parsed = value.date() if isinstance(value, datetime) else value
        return parsed, "parsed"

    if not isinstance(value, str):
        return None, "unparsed"

    text = value.strip()
    if not text:
        return None, "missing"

    if "-" in text:
        try:
            return date.fromisoformat(text), "parsed"
        except ValueError:
            pass
        try:
            return datetime.fromisoformat(text).date(), "parsed"
        except ValueError:
            pass

    slash = text.split("/")
    if len(slash) == 3:
        day_text, month_text, year_text = slash
        try:
            day = int(day_text)
            month = int(month_text)
            year = int(year_text)
        except ValueError:
            return None, "unparsed"
        try:
            return date(year, month, day), "parsed"
        except ValueError:
            return None, "unparsed"

    return None, "unparsed"


def normalized_zone(value):
    if value is None:
        return None, "missing"

    text = str(value).strip().upper()
    aliases = {
        "CTRL": "Central",
        "CENTRAL": "Central",
        "E": "East",
        "EAST": "East",
        "N": "North",
        "NORTH": "North",
        "NE": "North-East",
        "N-E": "North-East",
        "N-EAST": "North-East",
        "NORTH EAST": "North-East",
        "NORTH-EAST": "North-East",
        "W": "West",
        "WEST": "West",
    }
    if not text:
        return None, "missing"
    if text not in aliases:
        return None, "unrecognized"
    return aliases[text], "parsed"


def main():
    args = parse_args()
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
            SELECT COUNT(*)
            FROM raw_case_log
            """
        )
        raw_count = cursor.fetchone()["COUNT(*)"]
        if raw_count != 505:
            raise SystemExit(
                f"Expected 505 raw_case_log rows, found {raw_count}"
            )

        cursor.execute(
            """
            SELECT raw_case_id, raw_values
            FROM raw_case_log
            ORDER BY raw_case_id
            """
        )
        raw_rows = cursor.fetchall()

        prepared_rows = []
        signature_representatives = {}

        for raw in raw_rows:
            raw_values = json.loads(raw["raw_values"])
            signature_values = [
                (name, entry)
                for name, entry in raw_values.items()
                if name != "Case No"
            ]
            signature = json.dumps(signature_values, sort_keys=True)
            representative = signature_representatives.setdefault(signature, raw["raw_case_id"])
            prepared_rows.append(
                {
                    "raw": raw,
                    "raw_values": raw_values,
                    "signature": signature,
                    "representative": representative,
                }
            )

        extra_copy_count = sum(
            1
            for row in prepared_rows
            if row["raw"]["raw_case_id"] != row["representative"]
        )
        if extra_copy_count != 5:
            raise SystemExit(
                f"Expected 5 extra duplicate copies, found {extra_copy_count}"
            )

        cursor.execute("DELETE FROM clean_case_members")
        cursor.execute("DELETE FROM clean_cases")

        mapped = 0
        canonical_ids = {}

        for prepared in prepared_rows:
            raw = prepared["raw"]
            raw_values = prepared["raw_values"]

            def raw_value(name):
                entry = raw_values.get(name)
                if not isinstance(entry, dict):
                    return None
                return entry.get("value")

            case_no = raw_value("Case No")
            opened_value = raw_value("Date Opened")
            closed_value = raw_value("Date Closed")
            refund_value = raw_value("Refund (S$)")
            voucher_value = raw_value("Voucher (S$)")
            zone_value = raw_value("Zone")

            opened_on, opened_status = parse_ambiguous_date(opened_value)
            closed_on, closed_status = parse_ambiguous_date(closed_value)
            refund_amount, refund_status = parse_decimal(refund_value)
            voucher_amount, voucher_status = parse_decimal(voucher_value)
            reporting_zone, zone_status = normalized_zone(zone_value)

            if not case_no:
                case_no = None

            signature = prepared["signature"]
            is_representative = (
                raw["raw_case_id"] == prepared["representative"]
            )

            if signature not in canonical_ids:
                cursor.execute(
                    """
                    INSERT INTO clean_cases (
                        case_no,
                        opened_on,
                        opened_date_status,
                        closed_on,
                        closed_date_status,
                        category,
                        reporting_zone,
                        zone_status,
                        refund_amount,
                        refund_status,
                        voucher_amount,
                        voucher_status,
                        review_flags
                    )
                    VALUES (
                        %s, %s, %s, %s, %s, %s, %s, %s,
                        %s, %s, %s, %s, %s
                    )
                    """,
                    (
                        case_no,
                        opened_on,
                        opened_status,
                        closed_on,
                        closed_status,
                        raw_value("Category"),
                        reporting_zone,
                        zone_status,
                        refund_amount,
                        refund_status,
                        voucher_amount,
                        voucher_status,
                        json.dumps(
                            {"rule_version": args.rule_version}
                        ),
                    ),
                )
                canonical_ids[signature] = cursor.lastrowid

            dedup_status = (
                "canonical"
                if is_representative
                else "merged_duplicate"
            )
            dedup_reason = (
                "Canonical representative selected for exact match excluding Case No"
                if is_representative
                else "Exact match excluding Case No; client confirmed duplicate merge"
            )
            candidate_group_id = (
                hashlib_sha256(signature)
                if not is_representative
                else None
            )

            cursor.execute(
                """
                INSERT INTO clean_case_members (
                    raw_case_id,
                    case_id,
                    member_role,
                    dedup_status,
                    candidate_group_id,
                    dedup_reason,
                    rule_version
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    raw["raw_case_id"],
                    canonical_ids[signature],
                    "source_row",
                    dedup_status,
                    candidate_group_id,
                    dedup_reason,
                    args.rule_version,
                ),
            )
            mapped += 1

        cursor.execute("SELECT COUNT(*) AS count FROM clean_cases")
        clean_count = cursor.fetchone()["count"]
        cursor.execute("SELECT COUNT(*) AS count FROM clean_case_members")
        member_count = cursor.fetchone()["count"]

        if mapped != raw_count or member_count != raw_count:
            connection.rollback()
            raise SystemExit(
                "Reconciliation failed: "
                f"raw={raw_count}, mapped={mapped}, memberships={member_count}"
            )
        if clean_count != 500:
            connection.rollback()
            raise SystemExit(
                f"Reconciliation failed: expected 500 cleaned cases, "
                f"found {clean_count}"
            )
        if extra_copy_count != 5:
            connection.rollback()
            raise SystemExit(
                f"Reconciliation failed: expected 5 extra copies, "
                f"found {extra_copy_count}"
            )

        connection.commit()
        cursor.close()

        print(f"Rule version: {args.rule_version}")
        print(f"raw_case_log: {raw_count}")
        print(f"clean_cases: {clean_count}")
        print(f"clean_case_members: {member_count}")
        print(f"mapped source rows: {mapped}")

    finally:
        connection.close()


if __name__ == "__main__":
    main()