#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import re
from collections import defaultdict

import mysql.connector


CORPORATE_RE = re.compile(r"\bMERL-C-\d{4}\b", re.I)


def parse_args():
    parser = argparse.ArgumentParser(
        description="Check corporate complaint counts by calendar month."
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
    counts = defaultdict(lambda: defaultdict(int))

    try:
        cursor = connection.cursor(dictionary=True)
        cursor.execute(
            """
            SELECT raw_values
            FROM raw_case_log
            """
        )
        for raw in cursor.fetchall():
            raw_values = json.loads(raw["raw_values"])
            notes_entry = raw_values.get("Notes")
            date_entry = raw_values.get("Date Opened")
            notes = (
                notes_entry.get("value")
                if isinstance(notes_entry, dict)
                else None
            )
            date_value = (
                date_entry.get("value")
                if isinstance(date_entry, dict)
                else None
            )
            if not notes or not date_value:
                continue

            match = CORPORATE_RE.search(str(notes))
            if match is None:
                continue

            text = str(date_value)
            month = text[:7] if "-" in text and len(text) >= 7 else None
            if month is None:
                continue
            account = match.group(0).upper()
            counts[account][month] += 1
        cursor.close()
    finally:
        connection.close()

    if not counts:
        print("Corporate accounts found: 0")
        print("No corporate monthly counts available.")
        return

    print("Corporate accounts found:")
    for account in sorted(counts):
        for month in sorted(counts[account]):
            count = counts[account][month]
            status = "escalate_to_pn" if count >= 3 else "below_escalation_threshold"
            print(f"{account} {month}: {count} complaints ({status})")


if __name__ == "__main__":
    main()
