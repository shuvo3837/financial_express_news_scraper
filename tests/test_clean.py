"""Cleaning rules (fe_news.clean)."""
import unittest
from datetime import date

import pandas as pd

import tests  # noqa: F401  (adds src/ to sys.path)
from fe_news.clean import clean_headline, clean_text, reject_reason


class TestClean(unittest.TestCase):
    def test_html_artifacts_and_entities(self):
        self.assertEqual(clean_text("Profit <b>rose</b> &amp; sales grew.\n\nShare this news\nAdvertisement"),
                         "Profit rose & sales grew.")

    def test_headline(self):
        self.assertEqual(clean_headline("  BRAC Bank&#39;s  profit <i>up</i> | "), "BRAC Bank's profit up")

    def test_reject_reasons(self):
        end = date(2026, 12, 15)
        base = {"exclusion_reason": "", "publication_date": "2015-10-04", "extraction_status": "ok", "article_body": "x" * 300}
        self.assertEqual(reject_reason(pd.Series(base), end), "")
        self.assertEqual(reject_reason(pd.Series({**base, "publication_date": "2009-05-01"}), end), "outside_target_period")
        self.assertEqual(reject_reason(pd.Series({**base, "article_body": "short"}), end), "body_too_short")
        self.assertIn("duplicate_of", reject_reason(pd.Series({**base, "exclusion_reason": "duplicate_of:fe_1"}), end))

    def test_same_headline_different_articles_not_rejected_here(self):
        # rejection never looks at headlines; merging needs body evidence (fe_news.dedup)
        end = date(2026, 12, 15)
        r = {"exclusion_reason": "", "publication_date": "2019-07-01", "extraction_status": "ok", "article_body": "y" * 400}
        self.assertEqual(reject_reason(pd.Series(r), end), "")


if __name__ == "__main__":
    unittest.main()
