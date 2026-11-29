#!/usr/bin/env python3
from __future__ import annotations

import argparse
import re

import mysql.connector


TOWN_ZONES = {
    "ANG MO KIO": "North-East",
    "BEDOK": "East",
    "BISHAN": "Central",
    "BUKIT BATOK": "West",
    "BUKIT MERAH": "Central",
    "BUKIT PANJANG": "West",
    "BUKIT TIMAH": "Central",
    "CHOA CHU KANG": "West",
    "CLEMENTI": "West",
    "GEYLANG": "Central",
    "HOUGANG": "North-East",
    "JURONG EAST": "West",
    "JURONG WEST": "West",
    "KALLANG": "Central",
    "PASIR RIS": "East",
    "PUNGGOL": "North-East",
    "QUEENSTOWN": "Central",
    "SEMBAWANG": "North",
    "SENGKANG": "North-East",
    "SERANGOON": "North-East",
    "TAMPINES": "East",
    "TOA PAYOH": "Central",
    "WOODLANDS": "North",
    "YISHUN": "North",
}


def parse_args():
    parser = argparse.ArgumentParser(
        description="Populate reviewed address-town operations zones."
    )
    parser.add_argument("--database", default="merlion_express")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=3306)
    parser.add_argument("--user", default="root")
    parser.add_argument("--password", default="capstone")
    return parser.parse_args()


def zone_from_address(address):
    if not isinstance(address, str):
        return None
    upper = re.sub(r"\s+", " ", address.upper()).strip()
    matches = [
        (town, zone)
        for town, zone in TOWN_ZONES.items()
        if re.search(rf"\b{re.escape(town)}\b", upper)
    ]
    if len(matches) != 1:
        return None
    return matches[0][1]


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
            SELECT case_id, system_version, order_id
            FROM clean_cases
            WHERE reporting_zone IS NULL
            """
        )
        cases = cursor.fetchall()
        populated = 0
        unresolved = 0

        for case in cases:
            system_version = case["system_version"]
            order_id = case["order_id"]
            if system_version is None or order_id is None:
                unresolved += 1
                continue

            cursor.execute(
                """
                SELECT delivery_address
                FROM orders
                WHERE system_version = %s AND order_id = %s
                LIMIT 1
                """,
                (system_version, order_id),
            )
            order_row = cursor.fetchone()
            zone = zone_from_address(
                order_row["delivery_address"] if order_row else None
            )
            if zone is None:
                unresolved += 1
                continue

            cursor.execute(
                """
                UPDATE clean_cases
                SET reporting_zone = %s,
                    zone_status = 'address_town_resolved'
                WHERE case_id = %s
                """,
                (zone, case["case_id"]),
            )
            populated += 1

        connection.commit()
        cursor.close()
        print(f"Address zones populated: {populated}")
        print(f"Address zones unresolved: {unresolved}")
    finally:
        connection.close()


if __name__ == "__main__":
    main()
