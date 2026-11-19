import unittest

from populate_clean_zones import zone_from_address


class AddressZoneTests(unittest.TestCase):
    def test_bedok_maps_to_east(self):
        self.assertEqual(
            zone_from_address("123 Bedok North Avenue 1"),
            "East",
        )

    def test_sengkang_maps_to_north_east(self):
        self.assertEqual(
            zone_from_address("45 Sengkang East Road"),
            "North-East",
        )

    def test_unknown_town_is_unresolved(self):
        self.assertIsNone(zone_from_address("123 Unknown Town"))

    def test_missing_address_is_unresolved(self):
        self.assertIsNone(zone_from_address(None))


if __name__ == "__main__":
    unittest.main()
