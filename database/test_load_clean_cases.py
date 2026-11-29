import unittest
from datetime import date
from decimal import Decimal

from load_clean_cases import (
    classify_guide_gap,
    normalized_zone,
    parse_ambiguous_date,
    parse_decimal,
    parse_order_reference,
    resolved_order,
)


class ParseAmbiguousDateTests(unittest.TestCase):
    def test_native_date_passes(self):
        parsed, status = parse_ambiguous_date(date(2026, 4, 3))
        self.assertEqual(parsed, date(2026, 4, 3))
        self.assertEqual(status, "parsed")

    def test_iso_date_passes(self):
        parsed, status = parse_ambiguous_date("2026-04-03")
        self.assertEqual(parsed, date(2026, 4, 3))
        self.assertEqual(status, "parsed")

    def test_iso_datetime_passes(self):
        parsed, status = parse_ambiguous_date("2026-07-02T00:00:00")
        self.assertEqual(parsed, date(2026, 7, 2))
        self.assertEqual(status, "parsed")

    def test_unambiguous_slash_date_is_day_first(self):
        parsed, status = parse_ambiguous_date("13/04/2026")
        self.assertEqual(parsed, date(2026, 4, 13))
        self.assertEqual(status, "parsed")

    def test_slash_date_is_day_first(self):
        parsed, status = parse_ambiguous_date("03/04/2026")
        self.assertEqual(parsed, date(2026, 4, 3))
        self.assertEqual(status, "parsed")

    def test_missing_date_is_missing(self):
        parsed, status = parse_ambiguous_date(None)
        self.assertIsNone(parsed)
        self.assertEqual(status, "missing")


class ParseDecimalTests(unittest.TestCase):
    def test_missing_is_not_zero(self):
        parsed, status = parse_decimal(None)
        self.assertIsNone(parsed)
        self.assertEqual(status, "missing")

    def test_numeric_value_is_decimal(self):
        parsed, status = parse_decimal(12)
        self.assertEqual(parsed, Decimal("12.00"))
        self.assertEqual(status, "parsed")

    def test_prefixed_value_is_parsed(self):
        parsed, status = parse_decimal("S$ 12.50")
        self.assertEqual(parsed, Decimal("12.50"))
        self.assertEqual(status, "parsed")

    def test_invalid_value_is_unparsed(self):
        parsed, status = parse_decimal("pending")
        self.assertIsNone(parsed)
        self.assertEqual(status, "unparsed")


class NormalizedZoneTests(unittest.TestCase):
    def test_known_alias_is_normalized(self):
        zone, status = normalized_zone("N-East")
        self.assertEqual(zone, "North-East")
        self.assertEqual(status, "parsed")

    def test_blank_zone_is_missing(self):
        zone, status = normalized_zone(None)
        self.assertIsNone(zone)
        self.assertEqual(status, "missing")

    def test_unrecognized_zone_is_unknown(self):
        zone, status = normalized_zone("Sentosa")
        self.assertIsNone(zone)
        self.assertEqual(status, "unrecognized")


class ParseOrderReferenceTests(unittest.TestCase):
    def test_explicit_v1_is_resolved_as_hint(self):
        system_version, order_id, status = parse_order_reference("V1-24709")
        self.assertEqual(system_version, "v1")
        self.assertEqual(order_id, 24709)
        self.assertEqual(status, "explicit")

    def test_ord_prefixed_number_is_bare_candidate(self):
        system_version, order_id, status = parse_order_reference("ORD20621")
        self.assertIsNone(system_version)
        self.assertEqual(order_id, 20621)
        self.assertEqual(status, "bare")

    def test_hash_prefixed_number_is_bare_candidate(self):
        system_version, order_id, status = parse_order_reference("#20757")
        self.assertIsNone(system_version)
        self.assertEqual(order_id, 20757)
        self.assertEqual(status, "bare")

    def test_missing_reference_is_missing(self):
        system_version, order_id, status = parse_order_reference(None)
        self.assertIsNone(system_version)
        self.assertIsNone(order_id)
        self.assertEqual(status, "missing")


class FakeIdentityCursor:
    def __init__(self, rows):
        self.rows = rows
        self.executed = []

    def execute(self, sql, params=()):
        self.executed.append((sql, params))

    def fetchone(self):
        return self.rows[0] if len(self.rows) == 1 else None

    def fetchall(self):
        return self.rows


class ResolvedOrderTests(unittest.TestCase):
    def test_explicit_hint_resolves_without_contact(self):
        cursor = FakeIdentityCursor([
            {"system_version": "v1", "order_id": 24709}
        ])
        system_version, order_id, status = resolved_order(
            cursor,
            "V1-24709",
        )
        self.assertEqual(system_version, "v1")
        self.assertEqual(order_id, 24709)
        self.assertEqual(status, "resolved_explicit")

    def test_phone_match_resolves_one_candidate(self):
        cursor = FakeIdentityCursor([
            {
                "system_version": "v1",
                "order_id": 24709,
                "order_date": date(2026, 3, 1),
                "customer_name": "Customer A",
                "customer_phone": "91234567",
            },
            {
                "system_version": "v2",
                "order_id": 24709,
                "order_date": date(2026, 3, 20),
                "customer_name": "Customer B",
                "customer_phone": "98765432",
            },
        ])
        system_version, order_id, status = resolved_order(
            cursor,
            "24709",
            date(2026, 3, 2),
            "Customer A",
            "91234567",
        )
        self.assertEqual(system_version, "v1")
        self.assertEqual(order_id, 24709)
        self.assertEqual(status, "resolved_contact_or_date")

    def test_no_supporting_evidence_stays_ambiguous(self):
        cursor = FakeIdentityCursor([
            {
                "system_version": "v1",
                "order_id": 24709,
                "order_date": date(2026, 1, 1),
                "customer_name": "Customer A",
                "customer_phone": "91234567",
            },
            {
                "system_version": "v2",
                "order_id": 24709,
                "order_date": date(2026, 3, 20),
                "customer_name": "Customer B",
                "customer_phone": "98765432",
            },
        ])
        system_version, order_id, status = resolved_order(
            cursor,
            "24709",
            date(2026, 3, 2),
            None,
            None,
        )
        self.assertIsNone(system_version)
        self.assertEqual(order_id, 24709)
        self.assertEqual(status, "ambiguous")


class GuideGapTests(unittest.TestCase):
    def test_refund_over_50_needs_pn(self):
        status = classify_guide_gap(
            Decimal("60.00"),
            "NOT_RECORDED",
            "Lost parcel",
            None,
        )
        self.assertEqual(status, "refund_over_50_no_pn")

    def test_refund_over_50_with_pn_is_approved(self):
        status = classify_guide_gap(
            Decimal("60.00"),
            "PN_APPROVED",
            "Lost parcel",
            None,
        )
        self.assertEqual(status, "refund_over_50_approved")

    def test_cod_is_not_assessed_when_claimed_values_are_missing(self):
        status = classify_guide_gap(
            None,
            "NOT_RECORDED",
            "COD overcharge",
            None,
        )
        self.assertEqual(status, "cod_not_assessed")

    def test_corporate_account_is_not_assessed_for_monthly_count(self):
        status = classify_guide_gap(
            None,
            "NOT_RECORDED",
            "Late delivery",
            "account MERL-C-0042",
        )
        self.assertEqual(status, "corporate_not_assessed")


if __name__ == "__main__":
    unittest.main()