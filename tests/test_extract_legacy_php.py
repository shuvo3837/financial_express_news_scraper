import unittest

from fe_news.collect import decode_html
from fe_news.extract import _looks_like_byline, extract_article
from fe_news.urls import parse_url

# Structure copied from a real 2012 more.php page (Step 14 pilot), text shortened.
PAGE = """<html><head><meta http-equiv="Content-Type" content="text/html; charset=ISO-8859-1">
<title>Population boom prevents BD</title></head><body>
<div id="LQRibbon"><div style="float:left">&nbsp;VOL <script>document.write('20')</script>
NO 325 REGD NO DA 1589 | Dhaka, Wednesday April 11 2012</div></div>
<div style="float:left"><a href="innerpage.php?page_category_id=2&date=2012-04-11"><h2> LAST PAGE</h2></a></div>
<div style="padding-bottom:10px">
<div id="lead_title"><a href="more.php?news_id=126318&date=2012-04-11">Population boom prevents BD</a><br></div>
<div align="justify"><div style="float:right"><script>google_ad_client = "x";</script></div>
FE Report<br /><br />Environment Minister Dr Hasan Mahmud Tuesday said that Bangladesh could have emerged as a
developed country if its population had not doubled in last 40 years.<br /><br />The Communiqu\xe9 was issued
on the same day, and the dialogue continued for several hours in the city.</div></div></body></html>"""


class TestLegacyPhp(unittest.TestCase):
    def setUp(self):
        html = decode_html(PAGE.encode("cp1252"))
        info = parse_url("http://www.thefinancialexpress-bd.com/more.php?news_id=126318&date=2012-04-11")
        self.r = extract_article(html, info, 200, "20120412031957")

    def test_layout_and_fields(self):
        r = self.r
        self.assertEqual(r["layout"], "legacy_php")
        self.assertEqual(r["headline"], "Population boom prevents BD")
        self.assertEqual(r["publication_date"], "2012-04-11")      # from page ribbon, not capture (2012-04-12)
        self.assertEqual(r["date_source"], "page_edition_ribbon")
        self.assertEqual(r["publication_time"], "")
        self.assertEqual(r["page_section"], "last-page")
        self.assertEqual(r["raw_byline"], "FE Report")
        self.assertTrue(r["full_article_text"].startswith("Environment Minister"))
        self.assertNotIn("google_ad", r["full_article_text"])
        self.assertEqual(r["extraction_status"], "ok")

    def test_cp1252_decoded(self):
        self.assertIn("Communiqué", self.r["full_article_text"])
        self.assertNotIn("\ufffd", self.r["full_article_text"])

    def test_no_ribbon_means_no_date(self):
        html = decode_html(PAGE.replace("NO 325 REGD NO DA 1589 | Dhaka, Wednesday April 11 2012", "").encode("cp1252"))
        r = extract_article(html, parse_url("http://www.thefinancialexpress-bd.com/more.php?news_id=1&date=2012-04-11"),
                            200, "20120412031957")
        self.assertEqual(r["publication_date"], "")                # URL date and capture date are NOT substituted
        self.assertIn("publication_date_missing", r["extraction_error"])

    def test_byline_heuristic(self):
        self.assertTrue(_looks_like_byline("FE Report"))
        self.assertTrue(_looks_like_byline("FE Correspondent, Khulna"))
        self.assertTrue(_looks_like_byline("Mahmudur Rahman"))
        self.assertFalse(_looks_like_byline("conventional explanation that considers"))
        self.assertFalse(_looks_like_byline("Prices rose."))

    def test_decode_prefers_utf8(self):
        self.assertEqual(decode_html("Taka – ৳".encode("utf-8")), "Taka – ৳")


if __name__ == "__main__":
    unittest.main()
