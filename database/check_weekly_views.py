#!/usr/bin/env python3
from __future__ import annotations

import argparse
from datetime import date, timedelta

import mysql.connector


def parse_args():
    parser = argparse.ArgumentParser(
        description="Verify Developer B weekly complaint SQL views."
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

    try:
        cursor = connection.cursor(dictionary=True)

        cursor.execute(
            """
            SELECT COUNT(*) AS canonical_cases
            FROM clean_cases
            WHERE opened_on IS NOT NULL
            """
        )
        dated_cases = cursor.fetchone()["canonical_cases"]

        cursor.execute(
            """
            SELECT COUNT(*) AS canonical_cases
            FROM clean_cases
            """
        )
        total_cases = cursor.fetchone()["canonical_cases"]

        cursor.execute(
            """
            SELECT COUNT(*) AS zone_rows
            FROM view_weekly_complaints_by_zone
            """
        )
        zone_rows = cursor.fetchone()["zone_rows"]

        cursor.execute(
            """
            SELECT COUNT(*) AS driver_rows
            FROM view_weekly_complaints_by_driver
            """
        )
        driver_rows = cursor.fetchone()["driver_rows"]

        cursor.execute(
            """
            SELECT COALESCE(SUM(complaints), 0) AS zone_complaints
            FROM view_weekly_complaints_by_zone
            """
        )
        zone_complaints = cursor.fetchone()["zone_complaints"]

        cursor.execute(
            """
            SELECT COALESCE(SUM(complaints), 0) AS driver_complaints
            FROM view_weekly_complaints_by_driver
            """
        )
        driver_complaints = cursor.fetchone()["driver_complaints"]

        cursor.execute(
            """
            SELECT COUNT(*) AS unknown_zones
            FROM clean_cases
            WHERE reporting_zone IS NULL
            """
        )
        unknown_zones = cursor.fetchone()["unknown_zones"]

        cursor.execute(
            """
            SELECT COUNT(*) AS unknown_drivers
            FROM clean_cases
            WHERE driver_id IS NULL
            """
        )
        unknown_drivers = cursor.fetchone()["unknown_drivers"]

        print(f"Total canonical cases: {total_cases}")
        print(f"Cases with opened date: {dated_cases}")
        print(f"Zone view aggregate total: {zone_complaints}")
        print(f"Driver view aggregate total: {driver_complaints}")
        print(f"Zone view rows: {zone_rows}")
        print(f"Driver view rows: {driver_rows}")
        print(f"Unknown zones: {unknown_zones}")
        print(f"Unknown drivers: {unknown_drivers}")

        failed = []
        if zone_complaints != dated_cases:
            failed.append(
                f"zone view total {zone_complaints} != dated cases {dated_cases}"
            )
        if driver_complaints != dated_cases:
            failed.append(
                f"driver view total {driver_complaints} != dated cases {dated_cases}"
            )

        cursor.close()
    finally:
        connection.close()

    if failed:
        raise SystemExit("Weekly reconciliation failed: " + "; ".join(failed))


if __name__ == "__main__":
    main()
