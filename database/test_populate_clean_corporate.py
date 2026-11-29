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
            "sender": "foo.zhi.hao@outlook.com",
        }
        with tempfile.TemporaryDirectory() as tmp_dir:
            path = Path(tmp_dir) / "emails.jsonl"
            path.write_text(json.dumps(record) + "\n")
            links = load_corporate_emails(path)
        self.assertEqual(links[0]["account"], "MERL-C-0042")
        self.assertEqual(links[0]["order_id"], 24709)
        self.assertEqual(links[0]["sender"], "foo.zhi.hao@outlook.com")

    def test_converts_email_date_to_singapore_time(self):
        record = {
            "source_id": "email:example",
            "corporate_account": "MERL-C-0042",
            "order_numbers": ["24709"],
            "received_at": "2026-03-01T20:30:00-08:00",
            "sender": "foo.zhi.hao@outlook.com",
        }
        with tempfile.TemporaryDirectory() as tmp_dir:
            path = Path(tmp_dir) / "emails.jsonl"
            path.write_text(json.dumps(record) + "\n")
            links = load_corporate_emails(path)
        self.assertEqual(links[0]["received_on"], date(2026, 3, 2))

    def test_matches_same_or_next_day_cases_by_order(self):
        cases = [
            {
                "case_id": 1,
                "order_id": 24709,
                "system_version": "v1",
                "contacts": {"foo@example.com"},
                "opened_on": date(2026, 3, 2),
            },
            {
                "case_id": 2,
                "order_id": 25311,
                "system_version": "v2",
                "contacts": {"clara@example.com"},
                "opened_on": date(2026, 5, 18),
            },
        ]
        links = [
            {
                "account": "MERL-C-0042",
                "order_id": 24709,
                "received_on": date(2026, 3, 2),
                "system_hint": None,
                "sender": "foo@example.com",
                "email_ref": "email:a",
            },
            {
                "account": "MERL-C-0042",
                "order_id": 25311,
                "received_on": date(2026, 5, 17),
                "system_hint": "v2",
                "sender": "clara@example.com",
                "email_ref": "email:b",
            },
        ]
        matches, unresolved = match_corporate_emails(cases, links)
        self.assertEqual(set(matches), {1, 2})
        self.assertEqual(unresolved, [])

    def test_does_not_link_unrelated_dates(self):
        cases = [
            {
                "case_id": 1,
                "order_id": 24709,
                "system_version": "v1",
                "contacts": {"foo@example.com"},
                "opened_on": date(2026, 3, 10),
            }
        ]
        links = [
            {
                "account": "MERL-C-0042",
                "order_id": 24709,
                "received_on": date(2026, 3, 2),
                "system_hint": None,
                "sender": "foo@example.com",
                "email_ref": "email:a",
            }
        ]
        matches, unresolved = match_corporate_emails(cases, links)
        self.assertEqual(matches, {})
        self.assertEqual(unresolved, ["email:a"])

    def test_does_not_link_an_unrelated_matching_order_number(self):
        cases = [
            {
                "case_id": 1,
                "order_id": 24709,
                "system_version": "v2",
                "contacts": {"other@example.com"},
                "opened_on": date(2026, 3, 2),
            },
            {
                "case_id": 2,
                "order_id": 24709,
                "system_version": "v1",
                "contacts": {"foo@example.com"},
                "opened_on": date(2026, 3, 2),
            },
        ]
        links = [
            {
                "account": "MERL-C-0042",
                "order_id": 24709,
                "received_on": date(2026, 3, 2),
                "system_hint": "v1",
                "sender": "foo@example.com",
                "email_ref": "email:a",
            }
        ]
        matches, unresolved = match_corporate_emails(cases, links)
        self.assertEqual(set(matches), {2})
        self.assertEqual(unresolved, [])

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

        rerun_flags, rerun_outcome = enrich_review_flags(flags, match)
        self.assertEqual(rerun_outcome, "conflict")
        self.assertIsNone(rerun_flags["corporate_account"])
        self.assertEqual(
            rerun_flags["corporate_account_candidates"],
            ["MERL-C-0042", "MERL-C-0099"],
        )


if __name__ == "__main__":
    unittest.main()
