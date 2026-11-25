import json
import tempfile
import unittest
from datetime import date
from pathlib import Path

from populate_clean_corporate import (
    enrich_review_flags,
    load_corporate_emails,
    match_corporate_emails,
)


class CorporateEmailMatchingTests(unittest.TestCase):
    def test_loads_account_from_parsed_email(self):
        record = {
            "source_id": "email:example",
            "ref": "data/docs/example.txt",
            "corporate_account": "merl-c-0042",
            "order_numbers": ["24709"],
            "received_at": "2026-03-02T13:14:00+08:00",
        }
        with tempfile.TemporaryDirectory() as tmp_dir:
            path = Path(tmp_dir) / "emails.jsonl"
            path.write_text(json.dumps(record) + "\n")
            links = load_corporate_emails(path)
        self.assertEqual(links[0]["account"], "MERL-C-0042")
        self.assertEqual(links[0]["order_id"], 24709)

    def test_matches_same_or_next_day_cases_by_order(self):
        cases = [
            {"case_id": 1, "order_id": 24709, "opened_on": date(2026, 3, 2)},
            {"case_id": 2, "order_id": 25311, "opened_on": date(2026, 5, 18)},
        ]
        links = [
            {
                "account": "MERL-C-0042",
                "order_id": 24709,
                "received_on": date(2026, 3, 2),
                "email_ref": "email:a",
            },
            {
                "account": "MERL-C-0042",
                "order_id": 25311,
                "received_on": date(2026, 5, 17),
                "email_ref": "email:b",
            },
        ]
        matches, unresolved = match_corporate_emails(cases, links)
        self.assertEqual(set(matches), {1, 2})
        self.assertEqual(unresolved, [])

    def test_does_not_link_unrelated_dates(self):
        cases = [
            {"case_id": 1, "order_id": 24709, "opened_on": date(2026, 3, 10)}
        ]
        links = [
            {
                "account": "MERL-C-0042",
                "order_id": 24709,
                "received_on": date(2026, 3, 2),
                "email_ref": "email:a",
            }
        ]
        matches, unresolved = match_corporate_emails(cases, links)
        self.assertEqual(matches, {})
        self.assertEqual(unresolved, ["email:a"])

    def test_keeps_notes_account_when_no_email_link_exists(self):
        flags, outcome = enrich_review_flags(
            {"corporate_account": "MERL-C-0042"},
            None,
        )
        self.assertEqual(outcome, "unchanged")
        self.assertEqual(flags["corporate_account"], "MERL-C-0042")

    def test_conflicting_email_and_notes_accounts_stay_unknown(self):
        match = {
            "accounts": {"MERL-C-0042"},
            "email_refs": {"email:a"},
        }
        flags, outcome = enrich_review_flags(
            {"corporate_account": "MERL-C-0099"},
            match,
        )
        self.assertEqual(outcome, "conflict")
        self.assertIsNone(flags["corporate_account"])
        self.assertEqual(
            flags["corporate_account_candidates"],
            ["MERL-C-0042", "MERL-C-0099"],
        )


if __name__ == "__main__":
    unittest.main()
