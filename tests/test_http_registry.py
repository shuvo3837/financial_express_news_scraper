"""Retry/backoff behaviour and checkpoint-resume behaviour, without network."""

import tempfile
import unittest
from pathlib import Path

import requests

from fe_news import registry
from fe_news.httpclient import PoliteClient
from fe_news.inventory import register_url


class _Resp:
    def __init__(self, status, text="ok", ctype="text/html"):
        self.status_code = status
        self.text = text
        self.content = text.encode()
        self.headers = {"Content-Type": ctype}
        self.url = "https://example.test/x"
        self.history = []


class _FakeSession(requests.Session):
    def __init__(self, script):
        super().__init__()
        self.script = list(script)
        self.calls = 0

    def request(self, method, url, **kw):
        self.calls += 1
        item = self.script.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


class TestRetry(unittest.TestCase):
    def _client(self, script):
        sleeps = []
        c = PoliteClient(session=_FakeSession(script), sleep=sleeps.append)
        return c, sleeps

    def test_retries_503_then_succeeds(self):
        c, sleeps = self._client([_Resp(503), _Resp(502), _Resp(200, "hello")])
        r = c.get("https://example.test/x", check_robots=False)
        self.assertTrue(r.ok)
        self.assertEqual(r.attempts, 3)
        self.assertEqual(r.retry_statuses_seen, [503, 502])
        self.assertGreaterEqual(len(sleeps), 2)

    def test_persistent_503_is_failure_not_empty(self):
        c, _ = self._client([_Resp(503)] * 10)
        r = c.get("https://example.test/x", check_robots=False)
        self.assertFalse(r.ok)
        self.assertEqual(r.status, 503)
        self.assertEqual(r.text, "")
        self.assertIn("503", r.error)

    def test_network_error_retried(self):
        c, _ = self._client([requests.ConnectionError("boom"), _Resp(200)])
        self.assertTrue(c.get("https://example.test/x", check_robots=False).ok)

    def test_404_not_retried(self):
        c, _ = self._client([_Resp(404)])
        r = c.get("https://example.test/x", check_robots=False)
        self.assertEqual((r.ok, r.status, r.attempts), (False, 404, 1))

    def test_backoff_grows(self):
        c, _ = self._client([])
        self.assertLess(c._backoff(1), c._backoff(4) + 1e-9)


class TestRegistryResume(unittest.TestCase):
    def test_resume_and_upsert(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "r.sqlite"
            con = registry.connect(p)
            u = "http://today.thefinancialexpress.com.bd:80/print/brac-bank-profit-1669391347"
            register_url(con, u, "wayback_cdx", "b1", "20221201000000", "301", "text/html")
            register_url(con, u, "wayback_cdx", "b1", "20221202000000", "200", "text/html")
            register_url(con, "https://today.thefinancialexpress.com.bd/print/brac-bank-profit-1669391347",
                         "live_archive", "archive:2022-11-26", listing_date="2022-11-26")
            registry.log_task(con, "archive:2022-11-26", "live_archive", "done", 200, 5)
            con.commit()
            con.close()
            con = registry.connect(p)   # simulated restart
            rows = con.execute("SELECT * FROM urls").fetchall()
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["best_capture_status"], "200")
            self.assertEqual(rows[0]["listing_date"], "2022-11-26")
            self.assertEqual(con.execute("SELECT COUNT(*) FROM url_sightings").fetchone()[0], 3)
            self.assertTrue(registry.task_done(con, "archive:2022-11-26"))
            self.assertFalse(registry.task_done(con, "archive:2022-11-27"))
            con.close()


if __name__ == "__main__":
    unittest.main()
