import csv
import tempfile
import unittest
from pathlib import Path

from fe_news.dedup import deduplicate

BODY_A = " ".join(f"word{i} market shares bank" for i in range(60))
BODY_B = " ".join(f"other{i} cement steel rod" for i in range(60))
BODY_A_EDIT = BODY_A.replace("word59 market", "word59 updated")

COLS = ["article_id", "canonical_url", "article_key", "url_family", "headline", "publication_date", "publication_time",
        "full_article_text", "body_sha1", "extraction_status", "section_source", "article_text_length"]


def _row(aid, canon, key, fam, head, d, body, sha=None):
    return {"article_id": aid, "canonical_url": canon, "article_key": key, "url_family": fam, "headline": head,
            "publication_date": d, "publication_time": "", "full_article_text": body, "body_sha1": sha or str(hash(body)),
            "extraction_status": "ok", "section_source": "breadcrumb" if fam.endswith("section_article") else "",
            "article_text_length": len(body)}


class TestDedup(unittest.TestCase):
    def run_dedup(self, rows):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            inp = d / "in.csv"
            with open(inp, "w", newline="", encoding="utf-8-sig") as fh:
                w = csv.DictWriter(fh, fieldnames=COLS); w.writeheader(); w.writerows(rows)
            stats = deduplicate(inp, d / "out.csv", d / "map.csv", d / "rev.csv")
            with open(d / "map.csv", encoding="utf-8-sig") as fh:
                m = {r["article_id"]: r for r in csv.DictReader(fh)}
            with open(d / "out.csv", encoding="utf-8-sig") as fh:
                out = list(csv.DictReader(fh))
            with open(d / "rev.csv", encoding="utf-8-sig") as fh:
                rev = list(csv.DictReader(fh))
        return stats, m, out, rev

    def test_print_and_section_variant_merge_and_keep_records(self):
        rows = [_row("a1", "https://t/stock-corporate/x-1", "today:x-1", "today_section_article", "X", "2022-11-26", BODY_A, "h"),
                _row("a2", "https://t/print/x-1", "today:x-1", "today_print", "X", "2022-11-26", BODY_A, "h")]
        stats, m, out, _ = self.run_dedup(rows)
        self.assertEqual(stats["unique_articles"], 1)
        self.assertEqual(len(out), 2)                         # nothing deleted
        self.assertEqual(m["a2"]["merge_decision"], "merged_duplicate")
        self.assertEqual(m["a2"]["canonical_record_id"], "a1")  # section page preferred
        self.assertTrue(m["a2"]["duplicate_reason"].startswith("L2"))

    def test_same_headline_different_dates_not_merged(self):
        rows = [_row("b1", "https://t/a/stock-market-report-1", "today:1", "today_section_article", "Stock market report", "2016-01-16", BODY_A),
                _row("b2", "https://t/a/stock-market-report-2", "today:2", "today_section_article", "Stock market report", "2016-01-20", BODY_B)]
        stats, m, _, _ = self.run_dedup(rows)
        self.assertEqual(stats["unique_articles"], 2)

    def test_similar_headline_different_body_not_merged(self):
        rows = [_row("c1", "https://t/a/x1", "today:x1", "today_section_article", "Stocks fall for third day", "2020-03-01", BODY_A),
                _row("c2", "https://t/a/x2", "today:x2", "today_section_article", "Stocks fall for third day", "2020-03-01", BODY_B)]
        stats, m, _, rev = self.run_dedup(rows)
        self.assertEqual(stats["unique_articles"], 2)
        self.assertEqual(len(rev), 1)                          # same headline+date -> review, not merge

    def test_cross_host_same_article_merged(self):
        rows = [_row("d1", "https://legacy/2014/01/29/16", "legacy:2014-01-29/16", "legacy_article", "Speaker nominates panel", "2014-01-29", BODY_A),
                _row("d2", "https://t/print/speaker-nominates-panel", "today:speaker-nominates-panel", "today_print", "Speaker nominates panel", "2014-01-29", BODY_A_EDIT)]
        stats, m, _, _ = self.run_dedup(rows)
        self.assertEqual(stats["unique_articles"], 1)
        self.assertTrue(m["d1"]["duplicate_reason"].startswith("L3") or m["d2"]["duplicate_reason"].startswith("L3"))

    def test_missing_body_not_merged_on_headline(self):
        rows = [_row("e1", "https://t/a/e1", "today:e1", "today_section_article", "Budget passed", "2019-06-30", ""),
                _row("e2", "https://t/a/e2", "today:e2", "today_section_article", "Budget passed", "2019-06-30", BODY_A)]
        stats, _, _, rev = self.run_dedup(rows)
        self.assertEqual(stats["unique_articles"], 2)
        self.assertEqual(len(rev), 1)


if __name__ == "__main__":
    unittest.main()
