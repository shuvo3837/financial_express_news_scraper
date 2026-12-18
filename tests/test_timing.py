import unittest
from datetime import date, time

from fe_news.timing import TradingCalendar, feature_day

# Sun 2022-11-20 .. Thu 2022-11-24 trading; Fri 25 / Sat 26 weekend; Sun 27 trading;
# Mon 28 treated as a holiday in this synthetic calendar.
DAYS = [date(2022, 11, d) for d in (20, 21, 22, 23, 24, 27, 29)]
CAL = TradingCalendar(DAYS, time(14, 30))


class TestFeatureDay(unittest.TestCase):
    def test_timed_before_close_same_day(self):
        r = feature_day(CAL, "2022-11-22", "10:05:00", "2022-11-22T10:05:00+06:00")
        self.assertEqual(r["feature_day_primary"], "2022-11-22")
        self.assertEqual(r["timing_rule"], "timed")

    def test_timed_after_close_next_trading_day(self):
        r = feature_day(CAL, "2022-11-22", "15:00:00", "2022-11-22T15:00:00+06:00")
        self.assertEqual(r["feature_day_primary"], "2022-11-23")

    def test_exactly_at_close_is_usable(self):
        r = feature_day(CAL, "2022-11-22", "14:30:00", "2022-11-22T14:30:00+06:00")
        self.assertEqual(r["feature_day_primary"], "2022-11-22")

    def test_utc_input_converted_to_dhaka(self):
        # 08:45 UTC = 14:45 Dhaka -> after close
        r = feature_day(CAL, "2022-11-22", "14:45:00", "2022-11-22T08:45:00+00:00")
        self.assertEqual(r["feature_day_primary"], "2022-11-23")

    def test_friday_and_saturday_map_to_next_trading_day(self):
        for d in ("2022-11-25", "2022-11-26"):
            r = feature_day(CAL, d, "09:00:00", f"{d}T09:00:00+06:00")
            self.assertEqual(r["feature_day_primary"], "2022-11-27")
            rd = feature_day(CAL, d)
            self.assertEqual(rd["feature_day_primary"], "2022-11-27")
            self.assertEqual(rd["feature_day_same_day_sensitivity"], "2022-11-27")

    def test_holiday_skipped(self):
        r = feature_day(CAL, "2022-11-27", "16:00:00", "2022-11-27T16:00:00+06:00")
        self.assertEqual(r["feature_day_primary"], "2022-11-29")

    def test_date_only_previous_day_rule_primary(self):
        r = feature_day(CAL, "2022-11-22")
        self.assertEqual(r["timing_rule"], "date_only")
        self.assertEqual(r["feature_day_primary"], "2022-11-23")             # never same day
        self.assertEqual(r["feature_day_same_day_sensitivity"], "2022-11-22")

    def test_midnight_placeholder_without_time_is_date_only(self):
        # extractor leaves publication_time empty for "00:00:00" placeholders
        r = feature_day(CAL, "2022-11-22", "", "2022-11-22T00:00:00+06:00")
        self.assertEqual(r["timing_rule"], "date_only")
        self.assertEqual(r["feature_day_primary"], "2022-11-23")

    def test_primary_never_before_publication(self):
        for d in range(19, 31):
            ds = f"2022-11-{d:02d}"
            r = feature_day(CAL, ds)
            if r["feature_day_primary"]:
                self.assertGreater(r["feature_day_primary"], ds)

    def test_no_date(self):
        r = feature_day(CAL, "")
        self.assertEqual(r["feature_day_primary"], "")
        self.assertEqual(r["timing_rule"], "no_date")


if __name__ == "__main__":
    unittest.main()


class TestCalendarExtension(unittest.TestCase):
    def test_extension_outside_verified_range_only(self):
        from datetime import date
        from fe_news.timing import TradingCalendar
        cal = TradingCalendar([date(2012, 10, 1), date(2012, 10, 2)])          # Mon, Tue
        ext = cal.extended(date(2012, 9, 27), date(2012, 10, 6))
        added = [d for d in ext.days if d not in cal.days]
        # Thu 27 Sep, Sun 30 Sep before; Wed 3, Thu 4 Oct after; Fri/Sat never
        self.assertEqual(added, [date(2012, 9, 27), date(2012, 9, 30), date(2012, 10, 3), date(2012, 10, 4)])
        self.assertTrue(ext.is_verified(date(2012, 10, 1)))
        self.assertFalse(ext.is_verified(date(2012, 10, 3)))


class TestCutoffMethodology(unittest.TestCase):
    """Model 2 methodology update 2026-12-16 (DECISION_LOG D-15/D-16): 14:30 Asia/Dhaka cutoff,
    conservative date-only rule, unresolved sessions outside the verified calendar."""

    def test_boundary_one_second_either_side_of_cutoff(self):
        self.assertEqual(feature_day(CAL, "2022-11-22", "14:29:59", "2022-11-22T14:29:59+06:00")["feature_day_primary"], "2022-11-22")
        self.assertEqual(feature_day(CAL, "2022-11-22", "14:30:00", "2022-11-22T14:30:00+06:00")["feature_day_primary"], "2022-11-22")
        self.assertEqual(feature_day(CAL, "2022-11-22", "14:30:01", "2022-11-22T14:30:01+06:00")["feature_day_primary"], "2022-11-23")

    def test_utc_boundary(self):
        # 08:30:00 UTC = 14:30 Dhaka (usable same day); 08:30:01 UTC is after the cutoff
        self.assertEqual(feature_day(CAL, "2022-11-22", "14:30:00", "2022-11-22T08:30:00+00:00")["feature_day_primary"], "2022-11-22")
        self.assertEqual(feature_day(CAL, "2022-11-22", "14:30:01", "2022-11-22T08:30:01+00:00")["feature_day_primary"], "2022-11-23")

    def test_date_only_never_assumed_before_cutoff(self):
        r = feature_day(CAL, "2022-11-22")
        self.assertEqual(r["feature_day_primary"], "2022-11-23")
        self.assertEqual(r["timestamp_status"], "date_only_no_time")
        self.assertIn("not assumed available before 14:30", r["alignment_reason"])

    def test_date_only_on_weekend_and_before_holiday(self):
        self.assertEqual(feature_day(CAL, "2022-11-25")["feature_day_primary"], "2022-11-27")   # Friday
        self.assertEqual(feature_day(CAL, "2022-11-27")["feature_day_primary"], "2022-11-29")   # Sun -> skips Mon holiday
        self.assertEqual(feature_day(CAL, "2022-11-28")["feature_day_primary"], "2022-11-29")   # on the holiday

    def test_after_close_before_holiday(self):
        r = feature_day(CAL, "2022-11-27", "14:31:00", "2022-11-27T14:31:00+06:00")
        self.assertEqual(r["feature_day_primary"], "2022-11-29")
        self.assertEqual(r["timestamp_status"], "verified_page_timestamp")
        self.assertIn("after 14:30", r["alignment_reason"])

    def test_missing_timestamp_with_date_is_date_only(self):
        r = feature_day(CAL, "2022-11-22", "", "2022-11-22T00:00:00+06:00")
        self.assertEqual(r["timing_rule"], "date_only")
        self.assertEqual(r["feature_day_primary"], "2022-11-23")

    def test_missing_date_excluded(self):
        r = feature_day(CAL, "")
        self.assertEqual((r["feature_day_primary"], r["timestamp_status"]), ("", "missing_date"))
        self.assertIn("excluded", r["alignment_reason"])

    def test_before_verified_calendar_is_unresolved(self):
        r = feature_day(CAL, "2022-11-10")
        self.assertEqual(r["feature_day_primary"], "")
        self.assertEqual(r["calendar_status"], "unresolved")
        r = feature_day(CAL, "2022-11-19", "09:00:00", "2022-11-19T09:00:00+06:00")
        self.assertEqual((r["feature_day_primary"], r["calendar_status"]), ("", "unresolved"))

    def test_after_verified_calendar_is_unresolved(self):
        for args in (("2022-11-29",), ("2022-11-29", "15:00:00", "2022-11-29T15:00:00+06:00"), ("2022-12-05",)):
            r = feature_day(CAL, *args)
            self.assertEqual((r["feature_day_primary"], r["calendar_status"]), ("", "unresolved"), args)

    def test_inside_calendar_is_verified(self):
        self.assertEqual(feature_day(CAL, "2022-11-22")["calendar_status"], "verified")
