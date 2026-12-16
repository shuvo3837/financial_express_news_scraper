"""Daily stock / sector / market features (fe_news.features): alignment, coverage, no leakage."""
import math
import unittest
from datetime import date

import pandas as pd

import tests  # noqa: F401  (adds src/ to sys.path)
from fe_news.features import build_features, coverage_table
from fe_news.timing import TradingCalendar

# DSE week: Sun-Thu. 2022-11-20 (Sun) .. 2022-11-24 (Thu), 2022-11-27 (Sun)
DAYS = [date(2022, 11, d) for d in (20, 21, 22, 23, 24, 27)]
CAL = TradingCalendar(DAYS)
TICKERS = {"BRACBANK": "Banking", "CITYBANK": "Banking", "ACI": "Pharmaceuticals"}


def art(day, tick="", sect="", label="positive", score=0.6, market=False, rel="relevant"):
    return {"feature_day_primary": day, "tickers": tick, "sectors": sect, "sentiment_label": label,
            "sentiment_score": score, "is_market_news": market, "is_macro_news": False, "financial_relevance": rel}


class TestFeatures(unittest.TestCase):
    def setUp(self):
        arts = pd.DataFrame([
            art("2022-11-21", "BRACBANK", "Banking", "positive", 0.8),
            art("2022-11-21", "BRACBANK;CITYBANK", "Banking", "negative", -0.4),
            art("2022-11-22", "", "", "negative", -0.5, market=True),
            art("2022-11-23", "ACI", "Pharmaceuticals", "neutral", 0.0),
            art("2022-11-24", "BRACBANK", "Banking", "positive", 0.9, rel="irrelevant"),
            art("2022-11-27", "BRACBANK", "Banking", "positive", 0.7),   # future relative to 11-22
        ])
        crawled = {date(2022, 11, d) for d in range(19, 26)}           # 11-26 (Sat) and 11-27 not crawled
        self.f = build_features(arts, CAL, crawled, date(2022, 11, 20), date(2022, 11, 27), TICKERS)

    def row(self, df, **kw):
        m = df
        for k, v in kw.items():
            m = m[m[k] == v]
        self.assertEqual(len(m), 1)
        return m.iloc[0]

    def test_counts_and_balance(self):
        r = self.row(self.f["stock"], ticker="BRACBANK", date="2022-11-21")
        self.assertEqual((r.news_volume, r.positive_count, r.negative_count), (2, 1, 1))
        self.assertAlmostEqual(r.avg_sentiment, 0.2)
        self.assertEqual(r.net_sentiment, 0.0)
        self.assertAlmostEqual(r.sentiment_intensity, 0.6)

    def test_market_news_not_assigned_to_stocks(self):
        r = self.row(self.f["stock"], ticker="BRACBANK", date="2022-11-22")
        self.assertEqual(r.news_volume, 0)
        m = self.row(self.f["market"], date="2022-11-22")
        self.assertEqual(m.market_news_volume, 1)
        self.assertEqual(m.market_negative_count, 1)

    def test_no_future_leakage_in_recency(self):
        r = self.row(self.f["stock"], ticker="BRACBANK", date="2022-11-22")
        # window covers 11-21 and 11-22 only; the 11-27 article must not appear
        self.assertEqual(r.recency_window_volume, 2)
        self.assertAlmostEqual(r.recency_weighted_sentiment, 0.2)

    def test_irrelevant_excluded(self):
        r = self.row(self.f["stock"], ticker="BRACBANK", date="2022-11-24")
        self.assertEqual(r.news_volume, 0)

    def test_sector_counts_once_per_article(self):
        r = self.row(self.f["sector"], sector="Banking", date="2022-11-21")
        self.assertEqual(r.news_volume, 2)

    def test_not_crawled_is_null_not_zero(self):
        cov = self.row(self.f["coverage"], date="2022-11-27")
        self.assertEqual(cov.coverage_status, "partial")      # source days 11-24..11-26: 11-26 not crawled
        r = self.row(self.f["stock"], ticker="CITYBANK", date="2022-11-27")
        self.assertEqual(r.news_volume, 0)                    # partial -> observed zero is still reported
        cov2 = coverage_table(CAL, set(), date(2022, 11, 20), date(2022, 11, 27))
        self.assertTrue((cov2.coverage_status == "not_crawled").all())
        f2 = build_features(pd.DataFrame([art("2022-11-21", "ACI")]).iloc[0:0], CAL, set(),
                            date(2022, 11, 20), date(2022, 11, 27), TICKERS)
        self.assertTrue(math.isnan(f2["stock"].iloc[0].news_volume))

    def test_source_days_for_sunday_include_weekend(self):
        cov = self.row(self.f["coverage"], date="2022-11-27")
        self.assertEqual(cov.source_days_total, 3)            # Thu 24, Fri 25, Sat 26

    def test_limited_source_caps_status_at_partial(self):
        crawled = {date(2022, 11, d) for d in range(19, 28)}
        cov = coverage_table(CAL, crawled, date(2022, 11, 21), date(2022, 11, 23), limited_dates={date(2022, 11, 21)})
        st = dict(zip(cov.date, cov.coverage_status))
        self.assertEqual(st["2022-11-22"], "partial")         # its source day 11-21 is archive-limited
        self.assertEqual(st["2022-11-23"], "complete")        # source day 11-22 is not limited


if __name__ == "__main__":
    unittest.main()
