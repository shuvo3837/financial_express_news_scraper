"""Progressive crawl ordering and article selection (fe_news.crawl)."""
import unittest
from datetime import date

import tests  # noqa: F401  (adds src/ to sys.path)
from fe_news.crawl import (days_of_month, is_selected, month_list, ordered_months,
                           van_der_corput_order)


class TestCrawlOrder(unittest.TestCase):
    def test_permutation_complete(self):
        for n in (1, 2, 3, 7, 16, 180):
            self.assertEqual(sorted(van_der_corput_order(n)), list(range(n)))

    def test_prefix_spread_over_years(self):
        months = ordered_months("2012-01", "2026-12")
        self.assertEqual(len(months), 180)
        first16_years = {m[:4] for m in months[:16]}
        # 16 months already touch at least 12 of the 15 years
        self.assertGreaterEqual(len(first16_years), 12)

    def test_month_list_and_days(self):
        self.assertEqual(month_list("2012-11", "2013-02"), ["2012-11", "2012-12", "2013-01", "2013-02"])
        self.assertEqual(len(days_of_month("2016-02", date(2026, 1, 1))), 29)
        self.assertEqual(len(days_of_month("2026-12", date(2026, 12, 15))), 15)


class TestSelection(unittest.TestCase):
    def test_full_sections_always(self):
        self.assertTrue(is_selected("stock-corporate", 3))
        self.assertTrue(is_selected("trade-market", None))

    def test_other_sections_need_slug_signal(self):
        self.assertTrue(is_selected("first-page", 2))
        self.assertTrue(is_selected("metro-news", 1))
        self.assertFalse(is_selected("first-page", 3))
        self.assertFalse(is_selected("sports", 1))
        self.assertFalse(is_selected("world", 2))


if __name__ == "__main__":
    unittest.main()
