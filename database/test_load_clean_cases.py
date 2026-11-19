import unittest
from datetime import date
from decimal import Decimal

from load_clean_cases import (
    normalized_zone,
    parse_ambiguous_date,
    parse_decimal,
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


if __name__ == "__main__":
    unittest.main()