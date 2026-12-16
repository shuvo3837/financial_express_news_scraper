import unittest

from fe_news.urls import parse_url, epoch_to_iso, wayback_url
from fe_news.prefilter import slug_tier, priority_for

T = "today.thefinancialexpress.com.bd"


class TestUrlNormalisation(unittest.TestCase):
    def test_port80_http_today_print(self):
        i = parse_url("http://today.thefinancialexpress.com.bd:80/print/keep-rice-prices-stable-1547133869")
        self.assertEqual(i.host_key, "today")
        self.assertEqual(i.url_family, "today_print")
        self.assertEqual(i.canonical_url, f"https://{T}/print/keep-rice-prices-stable-1547133869")
        self.assertEqual(i.article_key, "today:keep-rice-prices-stable-1547133869")
        self.assertEqual(i.url_epoch, 1547133869)
        self.assertTrue(i.is_article_candidate)

    def test_public_print_kept_distinct_but_same_article_key(self):
        a = parse_url(f"https://{T}/public/print/dse-submits-revised-proposal-to-bsec-1525111129")
        b = parse_url(f"https://{T}/print/dse-submits-revised-proposal-to-bsec-1525111129")
        c = parse_url(f"https://{T}/stock-corporate/dse-submits-revised-proposal-to-bsec-1525111129")
        self.assertEqual(a.url_family, "today_public_print")
        self.assertNotEqual(a.canonical_url, b.canonical_url)   # Level 1 keeps them apart
        self.assertEqual(a.article_key, b.article_key)          # Level 2 candidate merge
        self.assertEqual(b.article_key, c.article_key)

    def test_public_print_section_is_not_public(self):
        i = parse_url(f"https://{T}/public/print/x-y-z-1525111129")
        self.assertEqual(i.url_section, "")  # old v9.3 bug classified this as section 'public'

    def test_public_section(self):
        i = parse_url(f"https://{T}/public/trade-market/local-car-manufacturing-to-get-fiscal-support-1555611652")
        self.assertEqual(i.url_family, "today_public_section")
        self.assertEqual(i.url_section, "trade-market")

    def test_trailing_space_query_and_slash(self):
        i = parse_url(f"https://{T}/stock-corporate/ab-bank-gets-new-md-1787245197%20")
        self.assertEqual(i.canonical_url, f"https://{T}/stock-corporate/ab-bank-gets-new-md-1787245197")
        j = parse_url(f"https://{T}/stock-corporate/stocks-fall-1669391316/?date=26-11-2022")
        self.assertEqual(j.canonical_url, f"https://{T}/stock-corporate/stocks-fall-1669391316")
        self.assertEqual(j.listing_date_param, "26-11-2022")
        k = parse_url(f"https://{T}/stock-corporate/spacex-set-to-join-nasdaq-100-1782585146?amp=true")
        self.assertEqual(k.canonical_url, f"https://{T}/stock-corporate/spacex-set-to-join-nasdaq-100-1782585146")

    def test_slug_only_legacy_generation(self):
        i = parse_url(f"https://{T}/first-page/bpc-avoids-local-borrowing-at-socbs-cost")
        self.assertIsNone(i.url_epoch)
        self.assertEqual(i.url_section, "first-page")
        self.assertTrue(i.is_article_candidate)

    def test_special_issue(self):
        i = parse_url(f"http://{T}:80/special-issues/rmg-textile-5/the-glooming-and-booming-apparel-retailing-markets-1511884105")
        self.assertEqual(i.url_family, "today_special_issue")
        self.assertEqual(i.special_issue, "rmg-textile-5")

    def test_assets_and_utilities(self):
        self.assertEqual(parse_url(f"https://{T}/public/uploads/grap_front3.jpg").url_family, "asset")
        self.assertEqual(parse_url(f"https://{T}/archive/2016-01-16").url_family, "archive")
        self.assertEqual(parse_url(f"https://{T}/stock-corporate?date=26-11-2022").url_family, "listing")
        self.assertEqual(parse_url(f"https://{T}/page/terms-of-service").url_family, "utility")
        self.assertEqual(parse_url("http://www.thefinancialexpress-bd.com/2014/02/04/template/fe/images/horizontal.png").url_family, "asset")

    def test_www_and_root_online_host(self):
        a = parse_url("https://www.thefinancialexpress.com.bd/stock/bsec-tightens-block-trade-rules")
        b = parse_url("http://thefinancialexpress.com.bd/stock/bsec-tightens-block-trade-rules/")
        self.assertEqual(a.host_key, "online")
        self.assertEqual(a.canonical_url, b.canonical_url)
        self.assertEqual(a.url_family, "online_article")
        self.assertEqual(parse_url("https://thefinancialexpress.com.bd/category/stock").url_family, "listing")

    def test_legacy_domain(self):
        i = parse_url("http://www.thefinancialexpress-bd.com:80/2013/11/06/2475/print")
        self.assertEqual(i.url_family, "legacy_article_print")
        self.assertEqual(i.canonical_url, "https://www.thefinancialexpress-bd.com/2013/11/06/2475")
        self.assertEqual(i.legacy_date, "2013-11-06")
        j = parse_url("http://thefinancialexpress-bd.com/2013/11/06/2475?utm_source=feedburner")
        self.assertEqual(i.article_key, j.article_key)

    def test_legacy_php_generation(self):
        a = parse_url("http://thefinancialexpress-bd.com/more.php?date=2012-09-01&news_id=141797")
        b = parse_url("http://www.thefinancialexpress-bd.com/more.php?news_id=141797&date=2012-09-01&img=1")
        p = parse_url("http://www.thefinancialexpress-bd.com/print_view.php?news_id=141797&date=2012-09-01")
        self.assertEqual(a.url_family, "legacy_php_article")
        self.assertEqual(a.canonical_url, b.canonical_url)
        self.assertEqual(a.article_key, "legacy_php:141797")
        self.assertEqual(p.article_key, a.article_key)        # print variant = same article
        self.assertNotEqual(p.canonical_url, a.canonical_url)
        self.assertEqual(a.legacy_date, "2012-09-01")
        self.assertTrue(a.is_article_candidate)

    def test_legacy_php_bad_date_not_used(self):
        i = parse_url("http://www.thefinancialexpress-bd.com/more.php?news_id=130958&date=31")
        self.assertEqual(i.legacy_date, "")
        self.assertIn("legacy_query_date_invalid", i.notes)

    def test_legacy_innerpage_is_listing(self):
        i = parse_url("http://www.thefinancialexpress-bd.com/innerpage.php?page_category_id=3&date=2012-09-01")
        self.assertEqual(i.url_family, "listing")
        self.assertFalse(i.is_article_candidate)

    def test_special_issue_landing_page_is_listing(self):
        i = parse_url("https://today.thefinancialexpress.com.bd/special-issues/national-insurance-day-2020")
        self.assertEqual(i.url_family, "listing")
        self.assertFalse(i.is_article_candidate)

    def test_legacy_ref_generation(self):
        a = parse_url("http://thefinancialexpress-bd.com/index.php?ref=MjBfMDFfMTVfMTNfMV82XzE1Njg0MA==")
        b = parse_url("http://www.thefinancialexpress-bd.com/index.php?ref=MjBfMDFfMTVfMTNfMV82XzE1Njg0MA%3D%3D&feature=x")
        self.assertEqual(a.url_family, "legacy_ref_article")
        self.assertEqual(a.article_key, "legacy_php:156840")       # same id space as more.php
        self.assertEqual(a.legacy_date, "2013-01-15")
        self.assertEqual(a.canonical_url, b.canonical_url)
        pr = parse_url("http://www.thefinancialexpress-bd.com/print.php?ref=MjBfMDFfMTVfMTNfMV82XzE1Njg0MA==")
        self.assertEqual(pr.url_family, "legacy_ref_print")
        self.assertEqual(pr.article_key, a.article_key)
        self.assertNotEqual(pr.canonical_url, a.canonical_url)
        idx = parse_url("http://thefinancialexpress-bd.com/index.php?ref=MjBfMDFfMTVfMTNfMV82")
        self.assertEqual(idx.url_family, "listing")
        self.assertFalse(idx.is_article_candidate)

    def test_wayback_wrapper(self):
        i = parse_url("https://web.archive.org/web/20151023001505id_/http://www.thefinancialexpress-bd.com/2013/11/06/2482")
        self.assertTrue(i.is_wayback)
        self.assertEqual(i.wayback_timestamp, "20151023001505")
        self.assertEqual(i.host_key, "legacy")
        self.assertEqual(wayback_url("http://x.y/z", "2015"), "https://web.archive.org/web/2015id_/http://x.y/z")

    def test_implausible_epoch_ignored(self):
        self.assertIsNone(parse_url(f"https://{T}/print/call-0123456789").url_epoch)

    def test_epoch_conversion(self):
        utc, dhaka = epoch_to_iso(1669391390)
        self.assertTrue(utc.startswith("2022-11-25T15:49:50"))
        self.assertTrue(dhaka.startswith("2022-11-25T21:49:50+06:00"))

    def test_prefilter(self):
        self.assertEqual(slug_tier("brac-bank-posts-profit-1669391347"), 1)
        self.assertEqual(slug_tier("stocks-fall-as-bear-tightens-its-grip-1669391316"), 2)
        self.assertEqual(slug_tier("bangladesh-ease-past-zimbabwe-in-1st-t20"), 3)
        self.assertEqual(slug_tier(""), 0)
        self.assertEqual(priority_for(3, "stock-corporate"), 1)
        self.assertEqual(priority_for(3, "sports"), 3)


if __name__ == "__main__":
    unittest.main()
