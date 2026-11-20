"""Warnings when sources disagree (issue #46): synthetic POD records and emails, no network."""
import copy
import unittest

from backend.unstructured import conflicts

IDENTITY = {"system_version": "v1", "order_id": 22574}


def record(block="751", confidence="high", block_matches=True, cod=None):
    """A small POD record shaped like A's pod_records.jsonl, with a name and address that must never leak."""
    return {
        "source_id": "pod:v1:22574", "image_ref": "data/images/proof_of_delivery/POD_v1_22574.jpg",
        "source_system": "v1", "order_id": 22574, "status": "ok",
        "fields": {
            "block": {"value": block, "confidence": confidence},
            "delivered_to": {"value": "Blk 751 Queenstown St 21 #16-816 Singapore 501969", "confidence": "high"},
            "received_by": {"value": "Jane Tan", "confidence": "high"},
            "cod_on_card": {"value": None, "confidence": "n/a"},
        },
        "validation": {"matches_sql": {"block": block_matches}, "cod": cod or {"card": None, "sql": None}},
        "flags": [],
    }


DEMO_EMAIL = ("From: someone@example.com\nTo: support@merlionexpress.sg\nDate: Fri, 19 Jun 2026 12:13:00 +0800\n"
              "Subject: Wrong address delivered\n\nYou delivered my parcel to the wrong block!! I stay blk 357 but "
              "the POD photo shows blk 779. Order 22574. Please retrieve ASAP.\n")


class ClaimsTests(unittest.TestCase):
    def test_full_email(self):
        claims, locators = conflicts.claims_from_email(DEMO_EMAIL)
        self.assertEqual(claims, {"stay_block": "357", "pod_block": "779"})
        self.assertTrue(locators["stay_block"].startswith("body:char:"))

    def test_body_only_paste(self):
        claims, locators = conflicts.claims_from_email(DEMO_EMAIL.split("\n\n", 1)[1])
        self.assertEqual(claims, {"stay_block": "357", "pod_block": "779"})
        self.assertTrue(locators["pod_block"].startswith("text:char:"))

    def test_no_claims(self):
        claims, locators = conflicts.claims_from_email("Subject: Late\n\nMy parcel is late. Order 24709.")
        self.assertEqual(claims, {"stay_block": None, "pod_block": None})
        self.assertEqual(locators, {})


class FindConflictsTests(unittest.TestCase):
    def test_demo_email_gives_block_and_cash_warnings(self):
        rec = record(cod={"card": None, "sql": 12.57, "conflict": "sql_cod_not_on_card"})
        found = conflicts.find_conflicts(rec, {"stay_block": "357", "pod_block": "blk 779"}, identity=IDENTITY)
        self.assertEqual([w["field"] for w in found], ["block", "cash on delivery"])
        block = found[0]
        self.assertEqual([v["value"] for v in block["values"]], ["357", "779", "751", "751"])
        self.assertEqual(block["values"][2]["cite"]["locator"], "field:block")
        self.assertEqual(block["values"][3]["cite"]["source_id"], "sql:orders")
        self.assertIn("we trust our records", block["note"])
        cash = found[1]
        self.assertEqual([v["value"] for v in cash["values"]], ["$12.57", "no cash shown"])
        self.assertIn("T-A08", cash["note"])

    def test_claims_that_match_the_card_give_no_warning(self):
        self.assertEqual(conflicts.find_conflicts(record(), {"stay_block": "751"}), [])

    def test_nothing_to_compare_gives_no_warning(self):
        self.assertEqual(conflicts.find_conflicts(record(), {}), [])
        self.assertEqual(conflicts.find_conflicts(record(), None), [])

    def test_low_confidence_block_is_not_used(self):
        self.assertEqual(conflicts.find_conflicts(record(confidence="low"), {"stay_block": "357"}), [])

    def test_card_vs_order_record_mismatch_without_claims(self):
        found = conflicts.find_conflicts(record(block_matches=False), {})
        self.assertEqual(found[0]["field"], "block")
        self.assertEqual(found[0]["values"][-1]["value"], "different from the photo")
        self.assertIn("Check the photo by eye", found[0]["note"])

    def test_cash_amounts_differ(self):
        rec = record(cod={"card": 15.0, "sql": 12.57, "conflict": True})
        cash = conflicts.find_conflicts(rec, {})[0]
        self.assertEqual([v["value"] for v in cash["values"]], ["$12.57", "$15.00"])

    def test_missing_or_failed_record(self):
        self.assertEqual(conflicts.find_conflicts(None, {"stay_block": "357"}), [])
        failed = record()
        failed["status"] = "failed"
        self.assertEqual(conflicts.find_conflicts(failed, {"stay_block": "357"}), [])

    def test_never_copies_names_or_addresses(self):
        rec = record(cod={"card": None, "sql": 12.57, "conflict": "sql_cod_not_on_card"})
        text = repr(conflicts.number_conflicts(conflicts.find_conflicts(rec, {"stay_block": "357"}), 1))
        for secret in ("Jane Tan", "Queenstown", "501969", "#16-816", "someone@example.com"):
            self.assertNotIn(secret, text)

    def test_record_is_not_changed(self):
        rec = record(cod={"card": None, "sql": 12.57, "conflict": "sql_cod_not_on_card"})
        before = copy.deepcopy(rec)
        conflicts.find_conflicts(rec, {"stay_block": "357"})
        self.assertEqual(rec, before)


class NumberingTests(unittest.TestCase):
    def test_numbers_start_at_start_n_and_shared_sources_are_cited_once(self):
        rec = record(cod={"card": None, "sql": 12.57, "conflict": "sql_cod_not_on_card"})
        found = conflicts.find_conflicts(rec, {"stay_block": "357"}, identity=IDENTITY)
        items, cites = conflicts.number_conflicts(found, start_n=4)
        self.assertEqual([c["n"] for c in cites], [4, 5, 6, 7])  # claim, POD block, order record, POD cash
        self.assertEqual(items[0]["values"][-1]["citation"], items[1]["values"][0]["citation"])  # same order row
        self.assertEqual(set(items[0]), {"field", "values", "note"})
        self.assertEqual(set(items[0]["values"][0]), {"value", "source", "citation"})

    @unittest.skipUnless(__import__("importlib").util.find_spec("pydantic"), "pydantic not installed")
    def test_output_fits_the_api_models(self):
        from backend.api_service.models import Citation, Conflict
        rec = record(cod={"card": None, "sql": 12.57, "conflict": "sql_cod_not_on_card"})
        items, cites = conflicts.number_conflicts(
            conflicts.find_conflicts(rec, {"stay_block": "357", "pod_block": "779"}, identity=IDENTITY), 1)
        for item in items:
            Conflict.model_validate(item)
        for cite in cites:
            Citation.model_validate(cite)


if __name__ == "__main__":
    unittest.main()
