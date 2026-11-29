#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

import mysql.connector


DEFAULT_RULE_VERSION = "case-clean-v0.1"

ORDER_REF_RE = re.compile(
    r"(?i)(?:^|[^A-Za-z0-9])(?:V([12])[- ]?)?([0-9]{3,6})(?:$|[^0-9])"
)
DRIVER_RE = re.compile(r"\bDRV\d{3}\b", re.I)


def parse_args():
    parser = argparse.ArgumentParser(
        description="Create provisional clean_cases and clean_case_members."
    )
    parser.add_argument("--database", default="merlion_express")
    parser.add_argument("--source-database", default="merlion_express")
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


def parse_order_reference(value):
    if value is None:
        return None, None, "missing"
    text = str(value).strip()
    if not text:
        return None, None, "missing"

    explicit = re.search(r"\bV([12])(?:[- ])?([0-9]{3,6})\b", text, re.I)
    if explicit:
        return f"v{explicit.group(1)}", int(explicit.group(2)), "explicit"

    bare = re.search(
        r"(?:ORD\s*|[#\s-])?([0-9]{3,6})(?:$|[^0-9])",
        text,
        re.I,
    )
    if bare:
        return None, int(bare.group(1)), "bare"

    return None, None, "unparsed"


def resolved_order(cursor, text, opened_on=None, customer_name=None, customer_phone=None):
    system_version, order_id, source_status = parse_order_reference(text)
    if order_id is None:
        return None, None, source_status

    if system_version is not None:
        cursor.execute(
            """
            SELECT system_version, order_id
            FROM orders
            WHERE system_version = %s AND order_id = %s
            """,
            (system_version, order_id),
        )
        row = cursor.fetchone()
        if row is None:
            return None, None, "not_found"
        return row["system_version"], int(row["order_id"]), "resolved_explicit"

    cursor.execute(
        """
        SELECT system_version, order_id, order_date,
               customer_name, customer_phone
        FROM orders
        WHERE order_id = %s
        ORDER BY system_version
        """,
        (order_id,),
    )
    rows = cursor.fetchall()
    if len(rows) == 1:
        return rows[0]["system_version"], int(rows[0]["order_id"]), "resolved_unique"
    if len(rows) > 1:
        eligible = []
        for row in rows:
            if opened_on is not None and row["order_date"] is not None:
                if row["order_date"] > opened_on:
                    continue

            name_matches = (
                customer_name is not None
                and str(row["customer_name"] or "").strip().casefold()
                == str(customer_name).strip().casefold()
            )
            phone_matches = (
                customer_phone is not None
                and str(row["customer_phone"] or "").strip()
                == str(customer_phone).strip()
            )
            strong_matches = name_matches and phone_matches
            supporting_matches = name_matches or phone_matches
            if strong_matches:
                eligible.append(row)
            elif supporting_matches:
                continue

        if len(eligible) == 1:
            return (
                eligible[0]["system_version"],
                int(eligible[0]["order_id"]),
                "resolved_contact_or_date",
            )
        if eligible:
            return None, order_id, "ambiguous"
        return None, order_id, "ambiguous"
    return None, None, "not_found"


def resolved_driver(cursor, value):
    if value is None:
        return None, "missing"
    match = DRIVER_RE.search(str(value))
    if match is None:
        return None, "unrecognized"
    driver_code = match.group(0).upper()
    cursor.execute(
        """
        SELECT driver_id
        FROM drivers
        WHERE driver_code = %s
        """,
        (driver_code,),
    )
    row = cursor.fetchone()
    if row is None:
        return None, "not_found"
    return int(row["driver_id"]), "resolved"


def classify_guide_gap(refund_amount, approval_status, category, notes):
    notes_text = str(notes or "")
    if refund_amount is not None and refund_amount > Decimal("50.00"):
        if approval_status == "PN_APPROVED":
            return "refund_over_50_approved"
        return "refund_over_50_no_pn"
    if "COD" in str(category or "").upper():
        return "cod_not_assessed"
    if re.search(r"MERL-C-\d{4}", notes_text, re.I):
        return "corporate_not_assessed"
    if "LATE" in str(category or "").upper():
        return "late_not_assessed"
    return "not_assessed"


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
    source_connection = None
    if args.source_database != args.database:
        source_connection = mysql.connector.connect(
            host=args.host,
            port=args.port,
            user=args.user,
            password=args.password,
            database=args.source_database,
            charset="utf8mb4",
        )
    else:
        source_connection = connection

    try:
        cursor = connection.cursor(dictionary=True)
        source_cursor = source_connection.cursor(dictionary=True)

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
            order_value = raw_value("Order Ref")
            driver_value = raw_value("Driver")
            resolution_value = raw_value("Resolution")
            approved_by = raw_value("Approved By")
            customer_name = raw_value("Customer")
            customer_phone = raw_value("Contact")
            notes_value = raw_value("Notes")

            opened_on, opened_status = parse_ambiguous_date(opened_value)
            closed_on, closed_status = parse_ambiguous_date(closed_value)
            refund_amount, refund_status = parse_decimal(refund_value)
            voucher_amount, voucher_status = parse_decimal(voucher_value)
            reporting_zone, zone_status = normalized_zone(zone_value)
            system_version, order_id, order_status = resolved_order(
                source_cursor,
                order_value,
                opened_on,
                customer_name,
                customer_phone,
            )
            driver_id, driver_status = resolved_driver(source_cursor, driver_value)

            approval_status = (
                "PN_APPROVED"
                if approved_by is not None
                and str(approved_by).strip().upper() == "PN"
                else "NOT_RECORDED"
            )

            category_value = raw_value("Category")
            notes_text = str(notes_value or "")
            guide_gap_status = classify_guide_gap(
                refund_amount,
                approval_status,
                category_value,
                notes_value,
            )

            if not case_no:
                case_no = None

            signature = prepared["signature"]
            is_representative = (
                raw["raw_case_id"] == prepared["representative"]
            )

            if signature not in canonical_ids:
                existing_case_id = None
                if case_no is not None:
                    cursor.execute(
                        """
                        SELECT case_id
                        FROM clean_cases
                        WHERE case_no = %s
                        LIMIT 1
                        """,
                        (case_no,),
                    )
                    existing = cursor.fetchone()
                    if existing is not None:
                        existing_case_id = existing["case_id"]

                review_flags = json.dumps(
                    {
                        "rule_version": args.rule_version,
                        "corporate_account": (
                            re.search(
                                r"MERL-C-\d{4}",
                                notes_text,
                                re.I,
                            ).group(0).upper()
                            if re.search(
                                r"MERL-C-\d{4}",
                                notes_text,
                                re.I,
                            )
                            else None
                        ),
                        "guide_gap_status": guide_gap_status,
                    }
                )
                values = (
                    case_no,
                    opened_on,
                    opened_status,
                    closed_on,
                    closed_status,
                    raw_value("Category"),
                    raw_value("Category"),
                    system_version,
                    order_id,
                    order_status,
                    driver_id,
                    driver_status,
                    reporting_zone,
                    zone_status,
                    resolution_value,
                    refund_amount,
                    refund_status,
                    voucher_amount,
                    voucher_status,
                    approval_status,
                    guide_gap_status,
                    review_flags,
                )

                if existing_case_id is not None:
                    cursor.execute(
                        """
                        UPDATE clean_cases
                        SET opened_on=%s,
                            opened_date_status=%s,
                            closed_on=%s,
                            closed_date_status=%s,
                            case_type=%s,
                            category=%s,
                            system_version=%s,
                            order_id=%s,
                            order_link_status=%s,
                            driver_id=%s,
                            driver_link_status=%s,
                            reporting_zone=%s,
                            zone_status=%s,
                            historical_resolution=%s,
                            refund_amount=%s,
                            refund_status=%s,
                            voucher_amount=%s,
                            voucher_status=%s,
                            approval_status=%s,
                            guide_gap_status=%s,
                            review_flags=%s
                        WHERE case_id=%s
                        """,
                        values[1:] + (existing_case_id,),
                    )
                    canonical_ids[signature] = existing_case_id
                else:
                    cursor.execute(
                        """
                        INSERT INTO clean_cases (
                            case_no,
                            opened_on,
                            opened_date_status,
                            closed_on,
                            closed_date_status,
                            case_type,
                            category,
                            system_version,
                            order_id,
                            order_link_status,
                            driver_id,
                            driver_link_status,
                            reporting_zone,
                            zone_status,
                            historical_resolution,
                            refund_amount,
                            refund_status,
                            voucher_amount,
                            voucher_status,
                            approval_status,
                            guide_gap_status,
                            review_flags
                        )
                        VALUES (
                            %s, %s, %s, %s, %s, %s, %s, %s,
                            %s, %s, %s, %s, %s, %s, %s, %s,
                            %s, %s, %s, %s, %s, %s
                        )
                        """,
                        values,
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
                ON DUPLICATE KEY UPDATE
                    case_id = VALUES(case_id),
                    member_role = VALUES(member_role),
                    dedup_status = VALUES(dedup_status),
                    candidate_group_id = VALUES(candidate_group_id),
                    dedup_reason = VALUES(dedup_reason),
                    rule_version = VALUES(rule_version)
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
        source_cursor.close()
        if source_connection is not connection:
            source_connection.close()

        print(f"Rule version: {args.rule_version}")
        print(f"raw_case_log: {raw_count}")
        print(f"clean_cases: {clean_count}")
        print(f"clean_case_members: {member_count}")
        print(f"mapped source rows: {mapped}")

    finally:
        connection.close()
        if source_connection is not connection:
            source_connection.close()


if __name__ == "__main__":
    main()