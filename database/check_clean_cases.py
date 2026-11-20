#!/usr/bin/env python3
from __future__ import annotations

import argparse

import mysql.connector


CHECKS = (
    (
        "B-01 raw and canonical reconciliation",
        "SELECT COUNT(*) FROM raw_case_log",
        505,
    ),
    (
        "B-02 canonical complaint count",
        "SELECT COUNT(*) FROM clean_cases",
        500,
    ),
    (
        "B-03 raw-to-canonical membership count",
        "SELECT COUNT(*) FROM clean_case_members",
        505,
    ),
    (
        "B-04 unmapped source rows",
        """
        SELECT COUNT(*)
        FROM raw_case_log r
        LEFT JOIN clean_case_members m ON m.raw_case_id = r.raw_case_id
        WHERE m.raw_case_id IS NULL
        """,
        0,
    ),
    (
        "B-05 merged duplicate memberships",
        """
        SELECT COUNT(*)
        FROM clean_case_members
        WHERE dedup_status = 'merged_duplicate'
        """,
        5,
    ),
    (
        "B-06 July opened cases",
        """
        SELECT COUNT(*)
        FROM clean_cases
        WHERE opened_on >= '2026-07-01'
          AND opened_on < '2026-08-01'
        """,
        4,
    ),
    (
        "B-07 no ambiguous opened dates",
        """
        SELECT COUNT(*)
        FROM clean_cases
        WHERE opened_date_status = 'ambiguous'
        """,
        0,
    ),
    (
        "B-08 unknown zone cases",
        """
        SELECT COUNT(*)
        FROM clean_cases
        WHERE reporting_zone IS NULL
        """,
        25,
    ),
    (
        "B-09 unresolved order identities",
        """
        SELECT COUNT(*)
        FROM clean_cases
        WHERE system_version IS NULL OR order_id IS NULL
        """,
        337,
    ),
    (
        "B-10 unresolved driver identities",
        """
        SELECT COUNT(*)
        FROM clean_cases
        WHERE driver_id IS NULL
        """,
        124,
    ),
    (
        "B-11 refund over S$50 without PN",
        """
        SELECT COUNT(*)
        FROM clean_cases
        WHERE guide_gap_status = 'refund_over_50_no_pn'
        """,
        5,
    ),
    (
        "B-12 merged and canonical lineage total",
        """
        SELECT COUNT(*) + (
            SELECT COUNT(*)
            FROM clean_case_members
            WHERE dedup_status = 'merged_duplicate'
        )
        FROM clean_cases
        """,
        505,
    ),
)


def parse_args():
    parser = argparse.ArgumentParser(
        description="Verify Developer B cleaned case reconciliation."
    )
    parser.add_argument("--database", default="merlion_express")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=3306)
    parser.add_argument("--user", default="root")
    parser.add_argument("--password", default="capstone")
    return parser.parse_args()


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
    failures = []

    try:
        cursor = connection.cursor()
        for label, query, expected in CHECKS:
            cursor.execute(query)
            actual = cursor.fetchone()[0]
            ok = actual == expected
            print(f"{label}: {'PASS' if ok else 'FAIL'} "
                  f"(expected={expected}, actual={actual})")
            if not ok:
                failures.append(label)
        cursor.close()
    finally:
        connection.close()

    if failures:
        raise SystemExit(
            "Developer B reconciliation failed: " + "; ".join(failures)
        )


if __name__ == "__main__":
    main()
