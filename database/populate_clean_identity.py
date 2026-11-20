#!/usr/bin/env python3
from __future__ import annotations

import argparse

import mysql.connector


def parse_args():
    parser = argparse.ArgumentParser(
        description="Populate evidence-backed clean-case delivery/driver fields."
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
            UPDATE clean_cases c
            JOIN (
                SELECT d.system_version, d.order_id, d.driver_id
                FROM deliveries d
                JOIN (
                    SELECT system_version, order_id,
                           MAX(delivered_time) AS delivered_time
                    FROM deliveries
                    WHERE delivered_time IS NOT NULL
                    GROUP BY system_version, order_id
                ) latest
                  ON latest.system_version = d.system_version
                 AND latest.order_id = d.order_id
                 AND latest.delivered_time = d.delivered_time
            ) evidence
              ON evidence.system_version = c.system_version
             AND evidence.order_id = c.order_id
            SET c.driver_id = evidence.driver_id,
                c.driver_link_status = 'resolved_delivery'
            WHERE evidence.driver_id IS NOT NULL
            """
        )
        populated = cursor.rowcount

        cursor.execute(
            """
            UPDATE clean_cases
            SET driver_link_status = 'unresolved'
            WHERE driver_id IS NULL
              AND (driver_link_status IS NULL OR driver_link_status != 'unresolved')
            """
        )

        cursor.execute(
            """
            SELECT COUNT(*) AS count
            FROM clean_cases
            WHERE driver_id IS NOT NULL
            """
        )
        resolved = cursor.fetchone()["count"]
        cursor.execute(
            """
            SELECT COUNT(*) AS count
            FROM clean_cases
            WHERE driver_id IS NULL
            """
        )
        unresolved = cursor.fetchone()["count"]

        connection.commit()
        cursor.close()

        print(f"Driver rows updated: {populated}")
        print(f"Resolved clean-case drivers: {resolved}")
        print(f"Unresolved clean-case drivers: {unresolved}")
    finally:
        connection.close()


if __name__ == "__main__":
    main()
