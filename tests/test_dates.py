import unittest
from datetime import date, time

from fe_news.dates import parse_date_text, looks_like_date


class TestDateParsing(unittest.TestCase):
    def test_weekday_day_month_year(self):
        p = parse_date_text("Saturday, 16 January 2016")
        self.assertEqual(p.date, date(2016, 1, 16))
        self.assertIsNone(p.time)
        self.assertFalse(p.weekday_mismatch)

    def test_day_month_year(self):
        self.assertEqual(parse_date_text("16 January 2016").date, date(2016, 1, 16))

    def test_month_day_year_with_placeholder_time(self):
        p = parse_date_text("November 26, 2022 00:00:00")
        self.assertEqual(p.date, date(2022, 11, 26))
        self.assertIsNone(p.time)                 # midnight is a placeholder, not a time
        self.assertTrue(p.time_is_placeholder)

    def test_v93_format_still_supported(self):
        self.assertEqual(parse_date_text("January 16, 2016").date, date(2016, 1, 16))

    def test_legacy_posted(self):
        p = parse_date_text("Posted : 06 Nov, 2013 00:00:00")
        self.assertEqual(p.date, date(2013, 11, 6))
        self.assertTrue(p.time_is_placeholder)

    def test_legacy_real_time(self):
        p = parse_date_text("Posted : 06 Nov, 2013 14:35:10")
        self.assertEqual(p.time, time(14, 35, 10))
        self.assertEqual(p.tz_source, "assumed_asia_dhaka")

    def test_iso_utc_converted_to_dhaka(self):
        p = parse_date_text("2026-12-09T04:27:24.000000Z")
        self.assertEqual(p.date, date(2026, 12, 9))
        self.assertEqual(p.time, time(10, 27, 24))
        self.assertEqual(p.tz_source, "explicit_offset")

    def test_iso_utc_crossing_midnight(self):
        p = parse_date_text("2026-12-08T20:30:00Z")   # 02:30 next day in Dhaka
        self.assertEqual(p.date, date(2026, 12, 9))

    def test_online_visible_time(self):
        p = parse_date_text("Dec 09, 2026, 04:27")
        self.assertEqual((p.date, p.time), (date(2026, 12, 9), time(4, 27)))

    def test_twelve_oclock_without_ampm_is_placeholder(self):
        p = parse_date_text("August 29, 2017 12:00:00")
        self.assertEqual(p.date, date(2017, 8, 29))
        self.assertIsNone(p.time)
        self.assertTrue(p.time_is_placeholder)

    def test_explicit_noon_is_a_time(self):
        self.assertEqual(parse_date_text("January 5, 2015 12:00 PM").time, time(12, 0))

    def test_ampm(self):
        self.assertEqual(parse_date_text("January 5, 2015 3:05 PM").time, time(15, 5))

    def test_weekday_mismatch_flagged(self):
        self.assertTrue(parse_date_text("Monday, 16 January 2016").weekday_mismatch)

    def test_invalid_dates_rejected(self):
        self.assertIsNone(parse_date_text("31 February 2016"))
        self.assertIsNone(parse_date_text("FE REPORT"))

    def test_author_is_not_a_date(self):
        self.assertFalse(looks_like_date("Jasim Uddin Haroon"))
        self.assertTrue(looks_like_date("Wednesday, 29 January 2014"))


if __name__ == "__main__":
    unittest.main()
