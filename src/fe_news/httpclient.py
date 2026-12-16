"""Polite HTTP client: honest User-Agent, robots.txt check, per-host delays,
exponential backoff with jitter for 429/5xx and connection errors.

Never logs cookies, CSRF tokens or request bodies. A failed request is reported
as a failure (status + error); it is never converted into an empty result.
"""

from __future__ import annotations

import logging
import os
import random
import time
import urllib.robotparser
from dataclasses import dataclass, field
from urllib.parse import urlsplit

import requests

from . import settings

log = logging.getLogger("fe_news.http")


@dataclass
class FetchResult:
    url: str
    ok: bool
    status: int | None
    final_url: str = ""
    content_type: str = ""
    text: str = ""
    content: bytes = b""
    attempts: int = 0
    elapsed: float = 0.0
    error: str = ""
    redirect_chain: list[str] = field(default_factory=list)
    retry_statuses_seen: list[int] = field(default_factory=list)


def user_agent() -> str:
    cfg = settings()["http"]
    email = os.environ.get(cfg["contact_email_env"], "").strip()
    contact = f"; contact: {email}" if email else ""
    return cfg["user_agent_template"].format(contact=contact)


class PoliteClient:
    def __init__(self, delay_key: str = "live_site_delay_seconds", timeout: float | None = None,
                 sleep=time.sleep, session: requests.Session | None = None):
        cfg = settings()["http"]
        self.cfg = cfg
        self.delay_range = cfg[delay_key]
        self.timeout = timeout or cfg["timeout_seconds"]
        self.sleep = sleep
        self.session = session or requests.Session()
        self.session.headers.update({
            "User-Agent": user_agent(),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en;q=0.9",
        })
        self._last: dict[str, float] = {}
        self._robots: dict[str, urllib.robotparser.RobotFileParser | None] = {}

    # -- robots
    def robots_allowed(self, url: str) -> bool:
        sp = urlsplit(url)
        base = f"{sp.scheme}://{sp.netloc}"
        if base not in self._robots:
            rp = urllib.robotparser.RobotFileParser()
            try:
                r = self.session.get(base + "/robots.txt", timeout=30)
                if r.status_code == 200:
                    # FE serves an HTML page appended after the robots rules; keep rule lines only.
                    lines = [l for l in r.text.splitlines() if not l.lstrip().startswith("<")]
                    rp.parse(lines)
                    self._robots[base] = rp
                else:
                    self._robots[base] = None  # no robots file -> allowed
            except requests.RequestException as exc:
                log.warning("robots.txt unavailable for %s: %s (treated as allowed)", base, exc)
                self._robots[base] = None
        rp = self._robots[base]
        return True if rp is None else rp.can_fetch(self.session.headers["User-Agent"], url)

    # -- pacing
    def _pace(self, host: str) -> None:
        lo, hi = self.delay_range
        wait = random.uniform(lo, hi) - (time.monotonic() - self._last.get(host, 0.0))
        if wait > 0:
            self.sleep(wait)
        self._last[host] = time.monotonic()

    def _backoff(self, attempt: int, retry_after: str | None = None) -> float:
        if retry_after and retry_after.isdigit():
            return min(float(retry_after), self.cfg["backoff_max_seconds"])
        base = self.cfg["backoff_base_seconds"] * (2 ** (attempt - 1))
        return min(base + random.uniform(0, base / 2), self.cfg["backoff_max_seconds"])

    def get(self, url: str, check_robots: bool = True, **kwargs) -> FetchResult:
        return self.request("GET", url, check_robots=check_robots, **kwargs)

    def request(self, method: str, url: str, check_robots: bool = True, **kwargs) -> FetchResult:
        host = urlsplit(url).netloc
        if check_robots and not self.robots_allowed(url):
            return FetchResult(url, False, None, error="disallowed_by_robots_txt")
        res = FetchResult(url, False, None)
        t0 = time.monotonic()
        retry_statuses = set(self.cfg["retry_statuses"])
        max_retries = kwargs.pop("max_retries", self.cfg["max_retries"])
        timeout = kwargs.pop("timeout", self.timeout)
        for attempt in range(1, max_retries + 1):
            res.attempts = attempt
            self._pace(host)
            try:
                r = self.session.request(method, url, timeout=timeout, allow_redirects=True, **kwargs)
            except requests.RequestException as exc:
                res.error = f"{type(exc).__name__}: {str(exc)[:300]}"
                if attempt < max_retries:
                    w = self._backoff(attempt)
                    log.info("network error on %s (attempt %d/%d): %s; backoff %.1fs", url, attempt, max_retries, res.error, w)
                    self.sleep(w)
                    continue
                break
            res.status = r.status_code
            res.final_url = r.url
            res.redirect_chain = [h.url for h in r.history]
            res.content_type = r.headers.get("Content-Type", "")
            if r.status_code in retry_statuses:
                res.retry_statuses_seen.append(r.status_code)
                res.error = f"HTTP {r.status_code}"
                if attempt < max_retries:
                    w = self._backoff(attempt, r.headers.get("Retry-After"))
                    log.info("HTTP %s on %s (attempt %d/%d); backoff %.1fs", r.status_code, url, attempt, max_retries, w)
                    self.sleep(w)
                    continue
                break
            res.content = r.content
            res.text = r.text
            res.ok = 200 <= r.status_code < 300
            res.error = "" if res.ok else f"HTTP {r.status_code}"
            break
        res.elapsed = time.monotonic() - t0
        return res
