import unittest
from datetime import date, time

import pandas as pd

from fe_news.leakage import audit_articles, audit_merge
from fe_news.timing import TradingCalendar, feature_day

CAL = TradingCalendar([date(2022, 11, d) for d in (20, 21, 22, 23, 24, 27)], time(14, 30))


def mk(aid, pd_, pt="", pdt=""):
    r = {"article_id": aid, "publication_date": pd_, "publication_time": pt, "publication_datetime": pdt}
    r.update(feature_day(CAL, pd_, pt, pdt))
    return r


class TestLeakage(unittest.TestCase):
    def test_correct_mapping_passes(self):
        a = pd.DataFrame([mk("a", "2022-11-22", "15:00:00", "2022-11-22T15:00:00+06:00"), mk("b", "2022-11-25"),
                          mk("c", "2022-11-21")])
        self.assertTrue(all(r["result"] == "PASS" for r in audit_articles(a, CAL)))

    def test_detects_after_cutoff_and_same_day_date_only(self):
        a = pd.DataFrame([
            {"article_id": "x", "publication_date": "2022-11-22", "publication_time": "15:00:00",
             "publication_datetime": "2022-11-22T15:00:00+06:00", "feature_day_primary": "2022-11-22",
             "feature_day_same_day_sensitivity": "2022-11-22"},
            {"article_id": "y", "publication_date": "2022-11-22", "publication_time": "", "publication_datetime": "",
             "feature_day_primary": "2022-11-22", "feature_day_same_day_sensitivity": "2022-11-22"},
            {"article_id": "z", "publication_date": "", "publication_time": "", "publication_datetime": "",
             "feature_day_primary": "2022-11-22", "feature_day_same_day_sensitivity": ""},
        ])
        res = {r["check"]: r for r in audit_articles(a, CAL)}
        self.assertEqual(res["timed_article_after_cutoff"]["violations"], 1)
        self.assertEqual(res["date_only_not_previous_day"]["violations"], 1)
        self.assertEqual(res["feature_day_without_page_date"]["violations"], 1)

    def test_merge_checks(self):
        m1 = pd.DataFrame({"Date": ["d1", "d2"], "Ticker": ["GP", "GP"], "rsi": [1.0, 2.0]})
        news = pd.DataFrame({"Date": ["d1", "d2", "d2"], "Ticker": ["GP", "GP", "GP"], "n": [0, 1, 1]})
        merged = m1.merge(news, on=["Date", "Ticker"], how="left")
        res = {r["check"]: r for r in audit_merge(m1, news, merged, ["n"], ["rsi"])}
        self.assertEqual(res["duplicate_keys_news"]["result"], "FAIL")
        self.assertEqual(res["row_count_changed"]["violations"], 1)
        ok_news = news.drop_duplicates(["Date", "Ticker"])
        ok = m1.merge(ok_news, on=["Date", "Ticker"], how="left")
        self.assertTrue(all(r["result"] == "PASS" for r in audit_merge(m1, ok_news, ok, ["n"], ["rsi"])))


if __name__ == "__main__":
    unittest.main()
