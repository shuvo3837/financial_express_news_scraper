"""Extraction tests on synthetic pages that reproduce the verified FE markup
(text is invented; no FE article content is stored in the repository)."""

import unittest

from fe_news.extract import extract_article
from fe_news.urls import parse_url

PRINT = """<html><head><title>Banks post higher profit</title></head><body><div id="main">
<div class="single_news"><h1 class="single-heading" style="x">Banks post higher profit</h1>
<p><span><i class="fa fa-user" aria-hidden="true"></i>   FE REPORT   |  </span><span style="padding: 3px;"><i
 class="fa fa-clock-o" aria-hidden="true"></i>
 Saturday, 26 November 2022 </span></p><hr></div>
<div class="single_news"><div id="myText"><p><br />First paragraph of the synthetic story about banks and profit.<br />Second line of the story with more detail on lending.</p></div></div>
<div class="footer_txt"><h3>Editor : X</h3></div></div></body></html>"""

PRINT_NO_AUTHOR = """<html><body><div class="single_news"><h1 class="single-heading">Panel named</h1>
<p><span> </span><span style="padding: 3px;"><i class="fa fa-clock-o"></i> Wednesday, 29 January 2014 </span></p></div>
<div class="single_news"><div id="myText"><div>A synthetic first sentence of reasonable length for testing the extractor here.</div><div>Second synthetic sentence follows so the body is long enough to pass checks fully.</div></div></div></body></html>"""

SECTION = """<html><head><title>Finance News</title><link rel="canonical" href="https://today.thefinancialexpress.com.bd/stock-corporate/x-y-1669391390"></head><body>
<div id="post-content"><div class="breadcrumb"><p><a href="/"><i class="fa fa-home"></i></a></p><p><a href="/stock-corporate"> / STOCK &amp; CORPORATE</a></p></div>
<div class="head-section"><h1 class="single-heading">Stocks fall as bear tightens grip at SoCBs\\' cost</h1>
<p><span><i class="fa fa-user"></i>   FE REPORT   |  </span><span style="padding: 3px;"><i class="fa fa-clock-o"></i>
 November 26, 2022 00:00:00 </span> <a href="/print/x"><span class="pull-right"><i class="fa fa-print"></i></span></a></p></div>
<div id="post-image"><hr></div>
<div><p></p><p>The DSEX of the Dhaka Stock Exchange fell 20 points in a synthetic test paragraph.</p><p>Turnover also dropped in this invented second paragraph of text.</p></div>
<div></div><hr><div class="post-share">Share if you like</div></div></body></html>"""

ONLINE = """<html><head><meta property="article:published_time" content="2026-12-09T04:27:24.000000Z"/>
<meta property="article:author" content="FE REPORT"/>
<script type="application/ld+json">{"@context":"https://schema.org","@type":"NewsArticle","title":"BSEC tightens rules","datePublished":"2026-12-09T04:27:24.000000Z","dateModified":"2026-12-09T05:00:00.000000Z","articleSection":"Stock"}</script>
</head><body><header><h1 class="text-3xl">BSEC tightens rules</h1></header>
<div class="article-body"><div><p>The securities regulator changed synthetic rules in this test paragraph.</p><p>Second synthetic paragraph about circuit breakers and block trades.</p></div></div></body></html>"""

LEGACY = """<html><head><title>Is X ready? | VIEWS &amp; REVIEWS | The financial express</title></head><body>
<table><tr><td><span id="news_publish_time">Posted : 06 Nov, 2013 00:00:00</span></td></tr></table>
<div id="hl1">Kicker line</div><div id="hl2">Is X ready?</div><div id="rpt">Quamrul Islam Chowdhury</div>
<div id="newsDtl"><ins class="adsbygoogle"></ins><p><br />Synthetic legacy body paragraph one with enough characters to count.<br /><br />Synthetic legacy body paragraph two with more characters added here.</p></div></body></html>"""


class TestExtraction(unittest.TestCase):
    def test_print_layout(self):
        info = parse_url("https://today.thefinancialexpress.com.bd/print/banks-post-higher-profit-1669391390")
        r = extract_article(PRINT, info, 200)
        self.assertEqual(r["layout"], "today_print")
        self.assertEqual(r["headline"], "Banks post higher profit")
        self.assertEqual(r["author"], "FE REPORT")
        self.assertEqual(r["publication_date"], "2022-11-26")
        self.assertEqual(r["publication_time"], "")
        self.assertEqual(r["time_source"], "not_provided")
        self.assertIn("Saturday, 26 November 2022", r["raw_byline"])
        self.assertEqual(r["paragraph_count"], 2)
        self.assertEqual(r["url_timestamp"], 1669391390)
        self.assertTrue(r["url_timestamp_datetime_dhaka"].startswith("2022-11-25T21:49:50"))

    def test_date_never_becomes_author(self):
        info = parse_url("https://today.thefinancialexpress.com.bd/print/panel-named")
        r = extract_article(PRINT_NO_AUTHOR, info, 200)
        self.assertEqual(r["author"], "")
        self.assertEqual(r["publication_date"], "2014-01-29")

    def test_section_layout(self):
        info = parse_url("https://today.thefinancialexpress.com.bd/stock-corporate/x-y-1669391390")
        r = extract_article(SECTION, info, 200)
        self.assertEqual(r["layout"], "today_section")
        self.assertEqual(r["page_section"], "stock-corporate")
        self.assertEqual(r["section_source"], "breadcrumb")
        self.assertEqual(r["headline"], "Stocks fall as bear tightens grip at SoCBs' cost")
        self.assertEqual(r["time_source"], "placeholder_midnight_ignored")
        self.assertEqual(r["publication_time"], "")
        self.assertNotIn("Share if you like", r["full_article_text"])
        self.assertEqual(r["paragraph_count"], 2)

    def test_online_layout(self):
        info = parse_url("https://thefinancialexpress.com.bd/stock/bsec-tightens-rules")
        r = extract_article(ONLINE, info, 200)
        self.assertEqual(r["layout"], "online_next")
        self.assertEqual(r["publication_date"], "2026-12-09")
        self.assertEqual(r["publication_time"], "10:27:24")
        self.assertTrue(r["publication_datetime"].endswith("+06:00"))
        self.assertEqual(r["date_source"], "jsonld_datePublished")
        self.assertEqual(r["page_section"], "stock")
        self.assertTrue(r["page_modified_datetime"].startswith("2026-12-09T05:00"))

    def test_legacy_layout_and_capture_kept_separate(self):
        info = parse_url("https://web.archive.org/web/20151023001505id_/http://www.thefinancialexpress-bd.com/2013/11/06/2482")
        r = extract_article(LEGACY, info, 200, capture_timestamp="20151023001505")
        self.assertEqual(r["layout"], "legacy_bd")
        self.assertEqual(r["publication_date"], "2013-11-06")      # NOT the 2015 capture date
        self.assertEqual(r["archive_capture_datetime"][:10], "2015-10-23")
        self.assertEqual(r["author"], "Quamrul Islam Chowdhury")
        self.assertEqual(r["page_section"], "views-reviews")
        self.assertEqual(r["kicker"], "Kicker line")

    def test_missing_date_stays_unknown(self):
        info = parse_url("https://today.thefinancialexpress.com.bd/print/x-y-1669391390")
        html = PRINT.replace("Saturday, 26 November 2022", "")
        r = extract_article(html, info, 200, capture_timestamp="20230101000000")
        self.assertEqual(r["publication_date"], "")             # no epoch / capture substitution
        self.assertEqual(r["date_source"], "missing")
        self.assertIn("publication_date_missing", r["extraction_error"])
        self.assertEqual(r["extraction_status"], "partial")


if __name__ == "__main__":
    unittest.main()
