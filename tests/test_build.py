"""End-to-end build helpers (fe_news.build): sentiment cache re-use."""
import tempfile
import unittest
from pathlib import Path

import pandas as pd

import tests  # noqa: F401  (adds src/ to sys.path)
from fe_news.build import score_with_cache


def frame(rows):
    return pd.DataFrame(rows, columns=["article_id", "body_sha1", "headline", "article_body"])


class TestSentimentCache(unittest.TestCase):
    def test_scores_only_new_or_changed(self):
        with tempfile.TemporaryDirectory() as d:
            cache = Path(d) / "cache.csv"
            f1 = frame([["a1", "h1", "Profit rises", "The company's net profit rose strongly and gains improved."],
                        ["a2", "h2", "Loss widens", "The firm reported a loss and a decline, with losses mounting."]])
            score_with_cache(f1, cache, use_finbert=False)
            self.assertEqual(len(pd.read_csv(cache)), 2)
            f2 = frame([["a1", "h1", "Profit rises", "The company's net profit rose strongly and gains improved."],
                        ["a2", "h2b", "Loss widens", "Changed body: the firm reported a loss and a decline."],
                        ["a3", "h3", "AGM held", "The annual general meeting was held in Dhaka."]])
            out = score_with_cache(f2, cache, use_finbert=False)
            self.assertEqual(len(pd.read_csv(cache)), 4)          # a2 re-scored (new hash) + a3
            self.assertEqual(len(out), 3)
            self.assertEqual(out.article_id.tolist(), ["a1", "a2", "a3"])
            self.assertTrue(out.sentiment_lm_label.notna().all())


if __name__ == "__main__":
    unittest.main()
