import unittest

from load_case_log import (
    EXPECTED_HEADERS,
    validate_headers,
    validate_source_row_count,
)


class ValidateHeadersTests(unittest.TestCase):
    def test_expected_headers_pass(self):
        validate_headers(list(EXPECTED_HEADERS))

    def test_duplicate_header_is_rejected(self):
        headers = list(EXPECTED_HEADERS)
        headers[-1] = headers[-2]
        with self.assertRaisesRegex(SystemExit, "Duplicate workbook headers"):
            validate_headers(headers)

    def test_blank_header_is_rejected(self):
        headers = list(EXPECTED_HEADERS)
        headers[-1] = ""
        with self.assertRaisesRegex(SystemExit, "Blank workbook headers"):
            validate_headers(headers)

    def test_missing_header_is_rejected(self):
        with self.assertRaisesRegex(SystemExit, "Expected 16 columns"):
            validate_headers(list(EXPECTED_HEADERS)[:-1])

    def test_reordered_header_is_rejected(self):
        headers = list(EXPECTED_HEADERS)
        headers[0], headers[1] = headers[1], headers[0]
        with self.assertRaisesRegex(SystemExit, "Unexpected Case Log headers"):
            validate_headers(headers)

    def test_unexpected_header_is_rejected(self):
        headers = list(EXPECTED_HEADERS)
        headers[0] = "Wrong Header"
        with self.assertRaisesRegex(SystemExit, "Unexpected Case Log headers"):
            validate_headers(headers)

    def test_wrong_source_row_count_is_rejected(self):
        with self.assertRaisesRegex(SystemExit, "Expected 505 source rows"):
            validate_source_row_count([()] * 504)

    def test_correct_source_row_count_passes(self):
        validate_source_row_count([()] * 505)


if __name__ == "__main__":
    unittest.main()
