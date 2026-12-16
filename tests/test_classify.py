"""Article type / news level / relevance confidence (fe_news.classify)."""
import unittest

import tests  # noqa: F401  (adds src/ to sys.path)
from fe_news.classify import classify
from fe_news.tagging import get_tagger


def run(headline, body, section=None):
    t = get_tagger().tag(headline, body, section)
    return t, classify(t, headline, body)


class TestClassify(unittest.TestCase):
    def test_earnings(self):
        t, c = run("BRAC Bank's profit rises 20pc in Q1",
                   "BRAC Bank PLC posted a net profit of Tk 2.0 billion in the first quarter, with earnings per share "
                   "of Tk 1.45, according to its disclosure on the Dhaka Stock Exchange.")
        self.assertEqual(c["article_type"], "earnings_financial_results")
        self.assertEqual(c["news_level"], "stock")
        self.assertEqual(c["tickers"], "BRACBANK")
        self.assertEqual(c["relevance_confidence"], "high")

    def test_corporate_announcement(self):
        _, c = run("Renata recommends 125pc cash dividend",
                   "The board of directors of Renata Limited recommended a 125 per cent cash dividend. The record "
                   "date is set for November 20 and the AGM will be held in December.")
        self.assertEqual(c["article_type"], "corporate_announcement")

    def test_market_wide_not_assigned_to_stocks(self):
        t, c = run("DSEX falls 45 points as investors book profit",
                   "Stocks on the Dhaka Stock Exchange fell for a third day as investors went for profit-taking. "
                   "The benchmark index DSEX dropped 45 points, while turnover fell to Tk 5.2 billion.")
        self.assertEqual(c["article_type"], "stock_market_trading")
        self.assertEqual(c["news_level"], "market")
        self.assertEqual(c["tickers"], "")
        self.assertTrue(c["is_market_news"])

    def test_monetary_policy(self):
        _, c = run("Bangladesh Bank raises policy rate to 9.0pc",
                   "Bangladesh Bank raised the policy rate by 50 basis points to tame inflation, the central bank said "
                   "while unveiling the monetary policy statement. Lending rate is expected to rise for banks.")
        self.assertEqual(c["article_type"], "banking_monetary_policy")
        self.assertEqual(c["tickers"], "")

    def test_irrelevant(self):
        _, c = run("Tigers lose second Test", "Bangladesh lost the second Test by 7 wickets in Chattogram.", "sports")
        self.assertEqual(c["article_type"], "irrelevant_general")
        self.assertEqual(c["relevance_confidence"], "none")
        self.assertEqual(c["news_level"], "none")

    def test_peer_company_is_sector_not_stock(self):
        _, c = run("EXIM Bank opens 150th branch",
                   "Export Import Bank of Bangladesh opened its new branch in Sylhet, the bank said.")
        self.assertEqual(c["tickers"], "")
        self.assertIn("Banking", c["sectors"])
        self.assertEqual(c["news_level"], "sector")


if __name__ == "__main__":
    unittest.main()
