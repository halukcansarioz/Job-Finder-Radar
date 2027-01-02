from __future__ import annotations

import unittest
from datetime import datetime, timezone

from src.dates import parse_source_datetime, source_datetime_iso


class TestSourceDateParsing(unittest.TestCase):
    def test_parses_unix_seconds_and_milliseconds(self):
        expected = datetime(2027, 1, 1, tzinfo=timezone.utc)
        self.assertEqual(parse_source_datetime(1798761600), expected)
        self.assertEqual(parse_source_datetime(1798761600000), expected)
        self.assertEqual(parse_source_datetime("1798761600"), expected)

    def test_parses_iso_and_rfc2822_as_utc(self):
        self.assertEqual(
            source_datetime_iso("2027-01-01T10:00:00+03:00"),
            "2027-01-01T07:00:00+00:00",
        )
        self.assertEqual(
            source_datetime_iso("Mon, 04 Jan 2027 09:00:00 +0000"),
            "2027-01-04T09:00:00+00:00",
        )

    def test_assumes_utc_for_naive_dates_and_rejects_invalid_values(self):
        self.assertEqual(
            source_datetime_iso("2027-01-01T10:00:00"),
            "2027-01-01T10:00:00+00:00",
        )
        invalid_values = (None, "", False, 0, -1, "not-a-date", 999999999999999999999)
        for value in invalid_values:
            with self.subTest(value=value):
                self.assertEqual(source_datetime_iso(value), "")


if __name__ == "__main__":
    unittest.main()
