"""Lexicon sentiment (fe_news.sentiment, method lm)."""
import unittest

import tests  # noqa: F401  (adds src/ to sys.path)
from fe_news.sentiment import lm_sentiment, split_sentences


class TestLM(unittest.TestCase):
    def test_positive(self):
        r = lm_sentiment("Profit rises strongly", "The company achieved strong gains and improved profitability.")
        self.assertEqual(r["sentiment_label"], "positive")
        self.assertGreater(r["sentiment_score"], 0)

    def test_negative(self):
        r = lm_sentiment("Losses widen", "The bank reported losses and a decline in income amid weak demand.")
        self.assertEqual(r["sentiment_label"], "negative")
        self.assertLess(r["sentiment_score"], 0)

    def test_negated_positive_not_counted(self):
        r = lm_sentiment("", "The results were not good.")
        self.assertEqual(r["lm_positive"], 0)

    def test_neutral_without_evidence(self):
        r = lm_sentiment("Board meeting on Sunday", "The board will meet on Sunday at the head office.")
        self.assertEqual(r["sentiment_label"], "neutral")
        self.assertEqual(r["sentiment_score"], 0.0)

    def test_split_sentences(self):
        s = split_sentences("First sentence is long enough. Second one is also long enough here.\nThird paragraph text sentence.")
        self.assertEqual(len(s), 3)


if __name__ == "__main__":
    unittest.main()
