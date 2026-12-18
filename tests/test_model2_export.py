import math
import unittest

import pandas as pd

from fe_news.model2_export import FEATURES, build_panel


def _frames():
    base = dict(news_volume=0.0, has_news=0.0, avg_sentiment=math.nan, recency_weighted_sentiment=math.nan,
                recency_window_volume=0.0)
    stock = pd.DataFrame([
        dict(date="2013-12-31", ticker="ACI", sector="Pharmaceuticals", coverage_status="complete", **base),
        dict(date="2014-01-02", ticker="ACI", sector="Pharmaceuticals", coverage_status="complete", **base),
        dict(date="2014-01-02", ticker="BRACBANK", sector="Banking", coverage_status="complete",
             **{**base, "news_volume": 2.0, "has_news": 1.0, "avg_sentiment": 0.4,
                "recency_weighted_sentiment": 0.3, "recency_window_volume": 3.0}),
        dict(date="2014-01-05", ticker="ACI", sector="Pharmaceuticals", coverage_status="not_crawled",
             **{k: math.nan for k in base}),
    ])
    sector = pd.DataFrame([dict(date=d, sector=s, **base) for d in ("2013-12-31", "2014-01-02", "2014-01-05")
                           for s in ("Pharmaceuticals", "Banking")])
    market = pd.DataFrame([{"date": d, **{f"market_{k}": v for k, v in base.items()}}
                           for d in ("2013-12-31", "2014-01-02", "2014-01-05")])
    return stock, sector, market


class TestModel2Export(unittest.TestCase):
    def setUp(self):
        self.p = build_panel(*_frames(), primary_start="2014-01-01")

    def test_primary_period_only_and_unique_keys(self):
        self.assertTrue((self.p.date >= "2014-01-01").all())
        self.assertFalse(self.p.duplicated(["date", "ticker"]).any())
        self.assertEqual(len(FEATURES), 15)

    def test_no_news_on_observed_day_is_zero_not_nan(self):
        r = self.p[(self.p.date == "2014-01-02") & (self.p.ticker == "ACI")].iloc[0]
        self.assertEqual(r.stock_news_volume, 0)
        self.assertEqual(r.stock_avg_sentiment, 0.0)
        self.assertEqual(r.news_features_available, 1)

    def test_observed_values_kept(self):
        r = self.p[(self.p.date == "2014-01-02") & (self.p.ticker == "BRACBANK")].iloc[0]
        self.assertEqual(r.stock_avg_sentiment, 0.4)
        self.assertEqual(r.stock_recency_window_volume, 3.0)

    def test_not_crawled_stays_nan(self):
        r = self.p[(self.p.date == "2014-01-05")].iloc[0]
        self.assertEqual(r.news_features_available, 0)
        for c in FEATURES:
            self.assertTrue(math.isnan(r[c]), c)


if __name__ == "__main__":
    unittest.main()
