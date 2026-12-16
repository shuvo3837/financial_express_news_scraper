import unittest

import pandas as pd

from fe_news.aggregate import FEATURES, build_daily_features

DAYS = ["2022-11-20", "2022-11-21", "2022-11-22", "2022-11-23", "2022-11-24", "2022-11-27"]
SECTOR = {"JAMUNAOIL": "Fuel & Power", "PADMAOIL": "Fuel & Power", "ACI": "Pharmaceuticals"}


def art(day, comp="", sect="", mkt=False, s=0.5, rel="relevant", same=None):
    return {"feature_day_primary": day, "feature_day_same_day_sensitivity": same or day, "company_tags": comp,
            "sector_tags": sect, "market_wide": str(mkt), "financial_relevance": rel, "sentiment": s}


class TestAggregate(unittest.TestCase):
    def setUp(self):
        self.arts = pd.DataFrame([
            art("2022-11-21", comp="JAMUNAOIL", s=0.8),
            art("2022-11-21", comp="JAMUNAOIL;PADMAOIL", sect="Fuel & Power", s=-0.4),
            art("2022-11-22", mkt=True, s=0.2),
            art("2022-11-23", comp="ACI", sect="Pharmaceuticals", s=0.6),
            art("2022-11-24", comp="JAMUNAOIL", s=0.9, rel="irrelevant"),
            art("", comp="JAMUNAOIL", s=1.0),                       # no feature day -> unused
        ])
        self.f = build_daily_features(self.arts, DAYS, ["JAMUNAOIL", "PADMAOIL", "ACI"], SECTOR)

    def row(self, t, d):
        r = self.f[(self.f.Ticker == t) & (self.f.Date == pd.Timestamp(d))]
        self.assertEqual(len(r), 1)
        return r.iloc[0]

    def test_shape_and_feature_limit(self):
        self.assertEqual(len(self.f), 3 * len(DAYS))
        self.assertFalse(self.f.duplicated(["Date", "Ticker"]).any())
        self.assertLessEqual(len(FEATURES), 20)

    def test_company_counts_and_mean(self):
        r = self.row("JAMUNAOIL", "2022-11-21")
        self.assertEqual(r.news_company_count_1d, 2)
        self.assertAlmostEqual(r.news_company_sent_1d, 0.2)
        self.assertEqual(r.news_company_has_1d, 1)

    def test_no_look_ahead(self):
        r = self.row("JAMUNAOIL", "2022-11-20")
        self.assertEqual(r.news_company_count_7d, 0)
        self.assertEqual(r.news_company_sent_ewm, 0)
        self.assertEqual(self.row("JAMUNAOIL", "2022-11-21").news_market_count_1d, 0)

    def test_windows_look_back(self):
        r = self.row("JAMUNAOIL", "2022-11-23")
        self.assertEqual(r.news_company_count_3d, 2)
        self.assertEqual(r.news_company_count_1d, 0)
        self.assertEqual(r.news_company_has_1d, 0)
        self.assertEqual(self.row("JAMUNAOIL", "2022-11-27").news_company_count_3d, 0)   # irrelevant article ignored

    def test_sector_shared_and_own_sector_counted(self):
        self.assertEqual(self.row("PADMAOIL", "2022-11-21").news_sector_count_1d, 1)
        self.assertEqual(self.row("JAMUNAOIL", "2022-11-21").news_sector_count_1d, 1)
        b = self.row("ACI", "2022-11-23")
        self.assertEqual(b.news_company_count_1d, 1)
        self.assertEqual(b.news_sector_count_1d, 1)   # 12-stock universe: every stock is in sector analysis

    def test_market_applies_to_all(self):
        for t in ("JAMUNAOIL", "PADMAOIL", "ACI"):
            self.assertEqual(self.row(t, "2022-11-22").news_market_count_1d, 1)

    def test_same_day_rule_uses_other_column(self):
        a = pd.DataFrame([art("2022-11-22", comp="JAMUNAOIL", s=0.5, same="2022-11-21")])
        p = build_daily_features(a, DAYS, ["JAMUNAOIL"], SECTOR, rule="primary")
        s = build_daily_features(a, DAYS, ["JAMUNAOIL"], SECTOR, rule="same_day")
        self.assertEqual(p[p.Date == pd.Timestamp("2022-11-21")].iloc[0].news_company_count_1d, 0)
        self.assertEqual(s[s.Date == pd.Timestamp("2022-11-21")].iloc[0].news_company_count_1d, 1)


if __name__ == "__main__":
    unittest.main()
