import unittest

from fe_news.annotation import cohen_kappa, prf
from fe_news.sentiment_eval import classification_report, chunk_words, aggregate


class TestAgreement(unittest.TestCase):
    def test_kappa_hand_computed(self):
        # po = 0.75, pe = 0.5*0.25 + 0.5*0.75 = 0.5 -> kappa = 0.5
        self.assertAlmostEqual(cohen_kappa(list("yynn"), list("ynnn")), 0.5)

    def test_kappa_perfect_and_empty(self):
        self.assertEqual(cohen_kappa(list("abc"), list("abc")), 1.0)
        self.assertIsNone(cohen_kappa(["", ""], ["x", ""]))   # unlabelled rows are ignored, never invented

    def test_prf(self):
        r = prf([{"GP"}, set(), {"GP"}], [{"GP"}, {"GP"}, set()], "GP")
        self.assertEqual((r["tp"], r["fp"], r["fn"]), (1, 1, 1))
        self.assertAlmostEqual(r["precision"], 0.5)

    def test_sentiment_report_and_chunking(self):
        rep = classification_report(["positive", "negative", "neutral", "neutral"],
                                    ["positive", "neutral", "neutral", "neutral"])
        self.assertAlmostEqual(rep["predicted_neutral_share"], 0.75)
        self.assertEqual(rep["confusion_matrix"]["negative"]["neutral"], 1)
        chunks = chunk_words("w " * 1000, max_words=300, stride=250)
        self.assertGreaterEqual(len(chunks), 4)
        self.assertEqual(" ".join(chunks[0].split()[:2]), "w w")
        agg = aggregate([{"positive": 0.6, "negative": 0.1, "neutral": 0.3}, {"positive": 0.2, "negative": 0.2, "neutral": 0.6}],
                        weights=[300, 100])
        self.assertEqual(agg["label"], "positive")


if __name__ == "__main__":
    unittest.main()
