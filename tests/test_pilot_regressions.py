"""Regression tests for defects found in the Step 14 pilot (AI-assisted review)."""
import unittest

from fe_news.extract import _paragraphs
from fe_news.tagging import get_tagger
from bs4 import BeautifulSoup


class TestPilotRegressions(unittest.TestCase):
    def setUp(self):
        self.t = get_tagger()

    def test_e_gp_is_not_grameenphone(self):
        r = self.t.tag("DCCI workshop on e-GP ends",
                       "The workshop discussed the e-GP tendering system used by the government for public procurement. "
                       "Speakers said e-GP improves transparency in stock of contracts and market access for suppliers.")
        self.assertNotIn("GP", r["company_tags"])

    def test_gp_excluded_from_universe(self):
        r = self.t.tag("GP shares rise on DSE", "Grameenphone shares rose 2 per cent on the Dhaka Stock Exchange.")
        self.assertEqual(r["company_tags"], [])

    def test_foreign_wire_gets_no_sector(self):
        r = self.t.tag("Volkswagen stops production at Chinese plant",
                       "FRANKFURT, July 11 (AFP): Volkswagen shuttered production at a plant in China due to slowing "
                       "demand for internal combustion engine cars. The steel and engineering units and power supply "
                       "contracts were also affected, the automobile maker said.")
        self.assertEqual(r["sector_tags"], [])

    def test_bangladesh_sector_story_still_tagged(self):
        r = self.t.tag("Gas crisis hits fertiliser factories",
                       "Gas supply shortage in Bangladesh forced several fertiliser factories to suspend production, "
                       "Titas Gas officials said in Dhaka on Tuesday. Power plants also faced gas supply cuts.")
        self.assertIn("Fuel & Power", r["sector_tags"])

    def test_single_ipo_is_relevant(self):
        r = self.t.tag("Esquire Knit to float IPO worth Tk 1.50b",
                       "Esquire Knit Composite is set to float Tk 1.50 billion IPO after approval from BSEC, the "
                       "securities regulator, to raise capital from investors.")
        self.assertEqual(r["financial_relevance"], "relevant")

    def test_single_ipo_without_market_wide_is_capital_market_news(self):
        r = self.t.tag("Esquire Knit to raise Tk 1.5b", "Esquire Knit Composite will raise the money through an IPO approved by BSEC.")
        self.assertFalse(r["market_wide"])
        self.assertEqual(r["financial_relevance"], "relevant")
        self.assertIn("capital_market_news", r["relevance_reasons"])

    def test_ipo_with_taka_without_anchor_is_capital_market_news(self):
        r = self.t.tag("Esquire Knit to float Tk 1.50b IPO",
                       "Esquire Knit Composite is set to float Tk 1.50 billion IPO (initial public offering) under the "
                       "book building method.")
        self.assertEqual(r["financial_relevance"], "relevant")

    def test_domestic_bss_dateline_not_vetoed(self):
        r = self.t.tag("Gas shortage hits steel mills",
                       "CHATTOGRAM, Jul 3 (BSS): Steel mills and re-rolling mills cut MS rod production due to gas "
                       "supply shortages; Titas Gas said gas pressure would improve after LNG imports.")
        self.assertIn("Engineering", r["sector_tags"])

    def test_bare_beximco_after_bxpharma_is_not_tagged(self):
        r = self.t.tag("Square Pharma stays ahead of peers",
                       "Beximco Pharmaceuticals received Tk 63 million. Beximco's profit declined due to higher "
                       "expenses, its shares fell on the DSE.")
        self.assertEqual(r["company_tags"], ["SQURPHARMA"])

    def test_beximco_ltd_is_excluded_not_tagged(self):
        r = self.t.tag("Beximco group firms post results",
                       "Beximco Pharmaceuticals posted higher profit, while Beximco Ltd shares fell 3 per cent on the DSE.")
        self.assertNotIn("BEXIMCO", r["company_tags"])

    def test_escaped_quotes_removed_from_body(self):
        node = BeautifulSoup("<div>The country\\'s crisis. He said \\\"hope\\\" remains.</div>", "html.parser").div
        self.assertEqual(_paragraphs(node), ["The country's crisis. He said \"hope\" remains."])


if __name__ == "__main__":
    unittest.main()
