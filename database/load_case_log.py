#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
from datetime import date, datetime, time
from decimal import Decimal
from pathlib import Path

import mysql.connector
import openpyxl


EXPECTED_HEADERS = (
    "Case No",
    "Date Opened",
    "Channel",
    "Customer",
    "Contact",
    "Order Ref",
    "Category",
    "Zone",
    "Driver",
    "Resolution",
    "Refund (S$)",
    "Voucher (S$)",
    "Handled By",
    "Approved By",
    "Date Closed",
    "Notes",
)


def json_value(value):
    if isinstance(value, (datetime, date, time)):
        return {"value": value.isoformat(), "type": type(value).__name__}
    if isinstance(value, Decimal):
        return {"value": str(value), "type": "Decimal"}
    if value is None:
        return {"value": None, "type": "null"}
    return {"value": value, "type": type(value).__name__}


def parse_args():
    parser = argparse.ArgumentParser(
        description="Load the Case Log workbook into raw_case_log."
    )
    parser.add_argument(
        "--workbook",
        default="data/tabular/CS_case_log_Oct25-Jun26.xlsx",
    )
    parser.add_argument("--database", default="merlion_express")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=3306)
    parser.add_argument("--user", default="root")
    parser.add_argument("--password", default="capstone")
    return parser.parse_args()


def validate_headers(headers):
    if len(headers) != len(EXPECTED_HEADERS):
        raise SystemExit(
            f"Expected {len(EXPECTED_HEADERS)} columns, found {len(headers)}"
        )

    normalised = [
        str(header).strip() if header is not None else ""
        for header in headers
    ]
    if any(not header for header in normalised):
        raise SystemExit("Blank workbook headers are not allowed")
    if len(set(normalised)) != len(normalised):
        raise SystemExit("Duplicate workbook headers are not allowed")
    if tuple(normalised) != EXPECTED_HEADERS:
        raise SystemExit(
            "Unexpected Case Log headers. Expected: "
            + ", ".join(EXPECTED_HEADERS)
        )


def validate_source_row_count(rows):
    if len(rows) != 505:
        raise SystemExit(f"Expected 505 source rows, found {len(rows)}")


def main():
    args = parse_args()
    workbook_path = Path(args.workbook)
    if not workbook_path.is_file():
        raise SystemExit(f"Workbook not found: {workbook_path}")

    source_hash = hashlib.sha256(workbook_path.read_bytes()).hexdigest()
    workbook = openpyxl.load_workbook(workbook_path, read_only=True, data_only=True)
    sheet = workbook["Case Log"]
    headers = [
        cell.value
        for cell in next(sheet.iter_rows(min_row=1, max_row=1))
    ]
    validate_headers(headers)

    rows = list(sheet.iter_rows(min_row=2, values_only=True))
    validate_source_row_count(rows)

    connection = mysql.connector.connect(
        host=args.host,
        port=args.port,
        user=args.user,
        password=args.password,
        database=args.database,
        charset="utf8mb4",
    )

    try:
        cursor = connection.cursor()
        loaded = 0

        for row_number, values in enumerate(rows, start=2):
            if len(values) != len(headers):
                connection.rollback()
                raise SystemExit(
                    f"Row {row_number} has {len(values)} cells; "
                    f"expected {len(headers)}"
                )
            raw_values = {
                str(header): json_value(value)
                for header, value in zip(headers, values)
            }

            cursor.execute(
                """
                INSERT INTO raw_case_log (
                    source_file_hash,
                    source_ref,
                    sheet_name,
                    `row_number`,
                    raw_values,
                    parse_status
                )
                VALUES (%s, %s, %s, %s, %s, %s)
                ON DUPLICATE KEY UPDATE
                    raw_values = VALUES(raw_values),
                    parse_status = VALUES(parse_status)
                """,
                (
                    source_hash,
                    workbook_path.as_posix(),
                    "Case Log",
                    row_number,
                    json.dumps(raw_values, ensure_ascii=False),
                    "loaded",
                ),
            )
            loaded += 1

        cursor.execute(
            """
            SELECT COUNT(*)
            FROM raw_case_log
            WHERE source_file_hash = %s
              AND sheet_name = %s
            """,
            (source_hash, "Case Log"),
        )
        actual_count = cursor.fetchone()[0]
        if loaded != 505:
            connection.rollback()
            raise SystemExit(
                f"Expected 505 source rows, found {loaded}"
            )
        if actual_count != 505:
            connection.rollback()
            raise SystemExit(
                f"Expected 505 matching database rows, found {actual_count}"
            )

        connection.commit()
        cursor.close()

        print(f"Workbook: {workbook_path}")
        print(f"SHA-256: {source_hash}")
        print(f"Source rows processed: {loaded}")
        print(f"raw_case_log row count: {actual_count}")
    finally:
        connection.close()


if __name__ == "__main__":
    main()
