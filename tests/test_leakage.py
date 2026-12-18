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


class TestFeatureAudit(unittest.TestCase):
    """Automated check that no article after a session's 14:30 cutoff feeds that session's
    features, and that every count/recency value is reproducible (methodology 2026-12-16)."""

    def _setup(self):
        import pandas as pd
        from datetime import date, time
        from fe_news.features import build_features
        from fe_news.timing import TradingCalendar, feature_day
        days = [date(2022, 11, d) for d in (20, 21, 22, 23, 24, 27)]
        cal = TradingCalendar(days, time(14, 30))
        pubs = [("2022-11-21", "10:00:00"), ("2022-11-21", "16:00:00"), ("2022-11-22", ""), ("2022-11-25", "")]
        rows = []
        for i, (d, t) in enumerate(pubs):
            ts = f"{d}T{t}+06:00" if t else ""
            fd = feature_day(cal, d, t, ts)
            rows.append({"article_id": f"a{i}", "publication_date": d, "publication_time": t, "publication_datetime": ts,
                         "feature_day_primary": fd["feature_day_primary"],
                         "feature_day_same_day_sensitivity": fd["feature_day_same_day_sensitivity"],
                         "tickers": "BRACBANK", "sectors": "Banking", "is_market_news": i == 0, "is_macro_news": False,
                         "financial_relevance": "relevant", "sentiment_label": "positive", "sentiment_score": 0.5})
        arts = pd.DataFrame(rows)
        crawled = {date(2022, 11, d) for d in range(19, 28)}
        f = build_features(arts, cal, crawled, days[0], days[-1], {"BRACBANK": "Banking"})
        return arts, f, cal

    def test_clean_build_passes(self):
        from fe_news.leakage import audit_features
        arts, f, cal = self._setup()
        res = {r["check"]: r["result"] for r in audit_features(arts, f, cal)}
        self.assertTrue(all(v == "PASS" for v in res.values()), res)

    def test_article_after_cutoff_in_session_fails(self):
        from fe_news.leakage import audit_features
        arts, f, cal = self._setup()
        bad = arts.copy()
        bad.loc[1, "feature_day_primary"] = "2022-11-21"         # 16:00 article pushed into 21st's session
        res = {r["check"]: r["result"] for r in audit_features(bad, f, cal)}
        self.assertEqual(res["contributing_timed_article_after_cutoff"], "FAIL")

    def test_future_count_in_feature_row_fails(self):
        from fe_news.leakage import audit_features
        arts, f, cal = self._setup()
        f2 = dict(f)
        st = f["stock"].copy()
        st.loc[st.date == "2022-11-21", "recency_window_volume"] += 1   # as if a later article leaked in
        f2["stock"] = st
        res = {r["check"]: r["result"] for r in audit_features(arts, f2, cal)}
        self.assertEqual(res["stock_recency_uses_other_than_past_window"], "FAIL")


class TestFeatureAuditNaN(unittest.TestCase):
    def test_nan_allowed_only_on_not_crawled(self):
        import math
        from fe_news.leakage import audit_features
        t = TestFeatureAudit()
        arts, f, cal = t._setup()
        f2 = dict(f)
        st = f["stock"].copy()
        st.loc[st.date == "2022-11-22", "recency_window_volume"] = math.nan    # 'complete' row -> must FAIL
        f2["stock"] = st
        res = {r["check"]: r["result"] for r in audit_features(arts, f2, cal)}
        self.assertEqual(res["stock_recency_uses_other_than_past_window"], "FAIL")
        st2 = f["stock"].copy()
        st2.loc[st2.date == "2022-11-22", "coverage_status"] = "not_crawled"
        st2.loc[st2.date == "2022-11-22", "recency_window_volume"] = math.nan  # unknown on not_crawled -> allowed
        f2["stock"] = st2
        res = {r["check"]: r["result"] for r in audit_features(arts, f2, cal)}
        self.assertEqual(res["stock_recency_uses_other_than_past_window"], "PASS")
