import unittest

from populate_clean_zones import zone_from_address


class AddressZoneTests(unittest.TestCase):
    def test_ang_mo_kio_maps_to_north_east(self):
        self.assertEqual(
            zone_from_address("Blk 757 Ang Mo Kio St 21 #14-809 Singapore 725038"),
            "North-East",
        )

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

    def test_queenstown_maps_to_central(self):
        self.assertEqual(
            zone_from_address(
                "Blk 766 Queenstown Central #11-469 Singapore 704723"
            ),
            "Central",
        )

    def test_unknown_town_is_unresolved(self):
        self.assertIsNone(zone_from_address("123 Unknown Town"))

    def test_missing_address_is_unresolved(self):
        self.assertIsNone(zone_from_address(None))


if __name__ == "__main__":
    unittest.main()
