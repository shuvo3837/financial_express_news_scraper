import sqlite3
import unittest

from fe_news.collect import alternate_captures


class AltCaptureTests(unittest.TestCase):
    def setUp(self):
        self.con = sqlite3.connect(":memory:")
        self.con.execute("""CREATE TABLE url_sightings (original_url TEXT, canonical_url TEXT, source TEXT,
            source_detail TEXT, capture_timestamp TEXT, statuscode TEXT, mimetype TEXT, digest TEXT, seen_at TEXT)""")
        rows = [("o", "c", "wayback_cdx", "", "20130101000000", "200", "text/html", "D1", ""),
                ("o", "c", "wayback_cdx", "", "20130201000000", "200", "text/html", "D1", ""),
                ("o", "c", "cdx_inventory_2012_2026_csv", "", "20130301000000", "200", "text/html", "D2", ""),
                ("o", "c", "wayback_cdx", "", "20130401000000", "302", "text/html", "D3", ""),
                ("o", "c", "live_archive", "", "", "", "", "", "")]
        self.con.executemany("INSERT INTO url_sightings VALUES (?,?,?,?,?,?,?,?,?)", rows)

    def test_excludes_tried_and_non200_and_same_digest(self):
        alts = alternate_captures(self.con, "c", exclude_ts={"20130101000000"}, exclude_digests={"D1"}, limit=5)
        self.assertEqual(alts, [("o", "20130301000000")])

    def test_one_per_digest_newest_first(self):
        alts = alternate_captures(self.con, "c", limit=5)
        self.assertEqual([t for _, t in alts], ["20130301000000", "20130201000000"])

    def test_unknown_url(self):
        self.assertEqual(alternate_captures(self.con, "zzz"), [])


if __name__ == "__main__":
    unittest.main()
