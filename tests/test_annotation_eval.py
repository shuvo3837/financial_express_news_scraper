"""Regression tests for the evaluation helpers (macro-F1 on non-sentiment fields)."""

import unittest

import tests  # noqa: F401  (adds src/ to sys.path)
from fe_news.annotation_eval import sent3
from fe_news.sentiment_eval import classification_report


class TestGenericReport(unittest.TestCase):
    def test_non_sentiment_labels_counted(self):
        # Bug fixed 2026-12-16: with the default sentiment LABELS, yes/no classes were
        # dropped and macro-F1 came out 0.
        r = classification_report(["yes", "no", "no", "yes"], ["yes", "no", "yes", "yes"], labels=None)
        self.assertEqual(r["accuracy"], 0.75)
        self.assertGreater(r["macro_f1"], 0.7)
        self.assertEqual(set(r["per_class"]), {"yes", "no"})

    def test_default_labels_unchanged_for_sentiment(self):
        r = classification_report(["positive", "negative", "neutral"], ["positive", "negative", "neutral"])
        self.assertEqual(r["macro_f1"], 1.0)
        self.assertEqual(set(r["per_class"]), {"positive", "negative", "neutral"})

    def test_mixed_maps_to_neutral(self):
        self.assertEqual(sent3("mixed"), "neutral")
        self.assertEqual(sent3("positive"), "positive")


if __name__ == "__main__":
    unittest.main()


class TestMerge(unittest.TestCase):
    def _frames(self):
        import pandas as pd
        cols = ["ann_id", "company_tags", "sector_tags", "market_wide", "relevance", "article_type", "sentiment"]
        a1 = pd.DataFrame([["X1", "ACI;RENATA", "Pharmaceuticals", "no", "relevant", "company_specific", "positive"],
                           ["X2", "", "", "yes", "relevant", "stock_market_trading", "negative"]], columns=cols)
        a2 = pd.DataFrame([["X1", "RENATA;ACI", "Pharmaceuticals", "no", "relevant", "company_specific", "positive"],
                           ["X2", "", "", "yes", "relevant", "stock_market_trading", "neutral"]], columns=cols)
        return a1.set_index("ann_id"), a2.set_index("ann_id")

    def test_tag_order_is_not_a_disagreement(self):
        from fe_news.annotation_merge import merge
        import pandas as pd
        a1, a2 = self._frames()
        adj = pd.DataFrame([{"ann_id": "X2", "final_company_tags": "", "final_sector_tags": "", "final_market_wide": "yes",
                             "final_relevance": "relevant", "final_article_type": "stock_market_trading",
                             "final_sentiment": "negative", "adjudication_note": "index fell"}]).set_index("ann_id")
        f = merge(a1, a2, adj)
        self.assertEqual(f.at["X1", "final_company_tags"], "ACI;RENATA")
        self.assertEqual(f.at["X2", "final_sentiment"], "negative")
        self.assertTrue(f.at["X2", "adjudicated"])
        self.assertFalse(f.at["X1", "adjudicated"])

    def test_missing_adjudication_raises(self):
        from fe_news.annotation_merge import merge
        a1, a2 = self._frames()
        with self.assertRaises(ValueError):
            merge(a1, a2, None)


class TestEditionDate(unittest.TestCase):
    def test_nan_listing_date_falls_through_to_legacy_date(self):
        from fe_news.coverage import _edition_date
        self.assertEqual(_edition_date(float("nan"), "2012-01-05", None), ("2012-01-05", "legacy_url_date"))
        self.assertEqual(_edition_date(None, None, None), ("", "unknown"))
