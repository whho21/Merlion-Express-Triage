#!/usr/bin/env python3
from __future__ import annotations

import argparse

import mysql.connector


def parse_args():
    parser = argparse.ArgumentParser(
        description="Report unresolved clean-case identity and zone fields."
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
            SELECT
                COUNT(*) AS unresolved_zones,
                SUM(system_version IS NULL OR order_id IS NULL)
                    AS zones_without_identity,
                SUM(system_version IS NOT NULL AND order_id IS NOT NULL)
                    AS zones_with_identity
            FROM clean_cases
            WHERE reporting_zone IS NULL
            """
        )
        zones = cursor.fetchone()

        cursor.execute(
            """
            SELECT
                COUNT(*) AS unresolved_drivers,
                SUM(system_version IS NULL OR order_id IS NULL)
                    AS drivers_without_identity,
                SUM(system_version IS NOT NULL AND order_id IS NOT NULL)
                    AS drivers_with_identity
            FROM clean_cases
            WHERE driver_id IS NULL
            """
        )
        drivers = cursor.fetchone()

        cursor.execute(
            """
            SELECT order_link_status, COUNT(*) AS count
            FROM clean_cases
            GROUP BY order_link_status
            ORDER BY order_link_status
            """
        )
        order_statuses = cursor.fetchall()

        cursor.execute(
            """
            SELECT driver_link_status, COUNT(*) AS count
            FROM clean_cases
            GROUP BY driver_link_status
            ORDER BY driver_link_status
            """
        )
        driver_statuses = cursor.fetchall()

        print("Unresolved zones:")
        print(zones)
        print("Unresolved drivers:")
        print(drivers)
        print("Order link statuses:")
        for row in order_statuses:
            print(row)
        print("Driver link statuses:")
        for row in driver_statuses:
            print(row)
        cursor.close()
    finally:
        connection.close()


if __name__ == "__main__":
    main()
