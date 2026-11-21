"""Order reference formats from the case log resolve to the same order (issue #61)."""
import unittest

from backend.api_service.service import order_references


class OrderReferenceFormatTests(unittest.TestCase):
    # [rule] client Q12: only V1-/V2- names the system; '#', 'ORD' and a space
    # after V1 are agent typing styles.
    def test_space_after_system_prefix_names_the_system(self):
        self.assertEqual(order_references('v1 24952'), {'24952': ['v1']})
        self.assertEqual(order_references('V2 22033'), {'22033': ['v2']})

    def test_hash_and_ord_prefixes_offer_both_systems(self):
        self.assertEqual(order_references('#22033'), {'22033': ['v1', 'v2']})
        self.assertEqual(order_references('ORD25939'), {'25939': ['v1', 'v2']})
        self.assertEqual(order_references('ORD 25939'), {'25939': ['v1', 'v2']})

    def test_every_format_in_one_email(self):
        self.assertEqual(
            order_references('v1 24952, #22033 and ORD25939'),
            {'24952': ['v1'], '22033': ['v1', 'v2'], '25939': ['v1', 'v2']},
        )

    def test_block_phone_postal_and_amount_are_still_not_orders(self):
        self.assertEqual(
            order_references('blk 12345 call 91234567 postal 123456 paid $20011 unit #05-234'),
            {},
        )


if __name__ == '__main__':
    unittest.main()
