"""FE live-archive discovery (today host = print edition).

Verified behaviour (Step 12 evidence, Dec 2026):
  * GET /archive/YYYY-MM-DD returns the edition index for that date back to
    2012-01-02 (the old POST form with _token/archdate simply redirects here, so
    no CSRF token or session cookie is needed).
  * The archive page shows AT MOST ~6 links per section (a teaser index, not a
    complete list).
  * GET /<section>?date=DD-MM-YYYY returns the full section list for that date
    (single page; ?page=2 is empty). It is fetched whenever a section reaches
    the archive-page cap, so discovery is complete without querying every
    section every day.
  * Pre-2014 archive pages label many articles under /editorial/ regardless of
    the printed section; the article page breadcrumb is the section authority.
"""

from __future__ import annotations

import logging
import random
import sqlite3
from collections import defaultdict
from datetime import date, timedelta
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup

from . import settings
from .httpclient import PoliteClient
from .inventory import register_url
from .registry import log_task, task_done
from .textnorm import normalize_text
from .urls import TODAY, parse_url

log = logging.getLogger("fe_news.discovery")
BASE = f"https://{TODAY}"
ARCHIVE_CAP = 6


def parse_listing(html: str, page_url: str) -> list[dict]:
    soup = BeautifulSoup(html, "html.parser")
    seen, out = set(), []
    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        if not href or href.startswith(("javascript:", "#", "mailto:")):
            continue
        absu = urljoin(page_url, href).split("#")[0]
        info = parse_url(absu)
        if info.host_key != "today" or not info.is_article_candidate:
            continue
        if info.canonical_url in seen:
            continue
        seen.add(info.canonical_url)
        headline = normalize_text(a.get_text(" ", strip=True)).replace("\\'", "'")
        out.append({"url": absu, "canonical_url": info.canonical_url, "section": info.url_section or info.url_family,
                    "headline": headline})
    return out


def discover_day(con: sqlite3.Connection, client: PoliteClient, day: date, force: bool = False,
                 requery_sections: tuple[str, ...] | None = None,
                 always_sections: tuple[str, ...] | None = None) -> dict:
    """Discover one edition day. requery_sections (None = all) limits which capped sections get a
    dated full-list request; always_sections (None = config) are queried even when not capped."""
    task = f"archive:{day.isoformat()}"
    if not force and task_done(con, task) and requery_sections is None:
        return {"task": task, "skipped": True}
    url = f"{BASE}/archive/{day.isoformat()}"
    if not force and task_done(con, task):
        # archive page already parsed in an earlier run: only (re)query missing section listings
        return _requery_sections(con, client, day, task, requery_sections, always_sections, force)
    res = client.get(url)
    if not res.ok:
        log_task(con, task, "live_archive", "failed", res.status, None, res.attempts, res.error)
        con.commit()
        return {"task": task, "ok": False, "status": res.status, "error": res.error}
    if urlsplit(res.final_url).path.rstrip("/") != f"/archive/{day.isoformat()}":
        log_task(con, task, "live_archive", "failed", res.status, None, res.attempts,
                 f"unexpected redirect to {res.final_url}")
        con.commit()
        return {"task": task, "ok": False, "error": "redirect"}
    links = parse_listing(res.text, res.final_url)
    by_sec = defaultdict(list)
    for l in links:
        by_sec[l["section"]].append(l)
    for l in links:
        register_url(con, l["url"], "live_archive", task, listing_date=day.isoformat(),
                     listing_section=l["section"], listing_headline=l["headline"])
    capped = sorted(s for s, ls in by_sec.items() if len(ls) >= ARCHIVE_CAP and not s.startswith("today_"))
    detail = {s: len(v) for s, v in by_sec.items()}
    log_task(con, task, "live_archive", "done", res.status, len(links), res.attempts, "",
             f"sections={detail}; capped={capped}")
    con.commit()
    if requery_sections is not None:
        capped = [s for s in capped if s in requery_sections]
    sec_results = {}
    always = settings()["collection"].get("always_query_sections", []) if always_sections is None else list(always_sections)
    extra = [s for s in always if s not in capped]
    for sec in capped + extra:
        stask = f"section:{sec}:{day.isoformat()}"
        if not force and task_done(con, stask):
            continue
        su = f"{BASE}/{sec}?date={day.strftime('%d-%m-%Y')}"
        sr = client.get(su)
        if not sr.ok:
            log_task(con, stask, "dated_section_listing", "failed", sr.status, None, sr.attempts, sr.error)
            con.commit()
            sec_results[sec] = "failed"
            continue
        sl = [l for l in parse_listing(sr.text, sr.final_url) if l["section"] == sec]
        for l in sl:
            register_url(con, l["url"], "dated_section_listing", stask, listing_date=day.isoformat(),
                         listing_section=sec, listing_headline=l["headline"])
        log_task(con, stask, "dated_section_listing", "done", sr.status, len(sl), sr.attempts, "",
                 f"archive_page_count={len(by_sec.get(sec, []))}; reason={'capped' if sec in capped else 'always_query'}")
        con.commit()
        sec_results[sec] = len(sl)
    failed = [s for s, v in sec_results.items() if v == "failed"]
    out = {"task": task, "ok": not failed, "links": len(links), "sections": detail, "capped_listing_counts": sec_results}
    if failed:
        out["error"] = f"section listing failed: {failed}"   # day stays incomplete; retried on the next run
    return out


def _requery_sections(con, client, day, task, requery_sections, always_sections, force) -> dict:
    """Second-pass section queries for a day whose archive page was parsed earlier
    (e.g. by the Step 13 sample). Capped sections are read back from the task detail."""
    import ast
    row = con.execute("SELECT detail, n_links FROM discovery_log WHERE task=?", (task,)).fetchone()
    detail = row["detail"] if row else ""
    capped: list[str] = []
    if "capped=" in detail:
        try:
            capped = ast.literal_eval(detail.split("capped=", 1)[1].strip())
        except (ValueError, SyntaxError):
            capped = []
    capped = [s for s in capped if requery_sections is None or s in requery_sections]
    always = list(always_sections or ())
    sec_results = {}
    for sec in capped + [s for s in always if s not in capped]:
        stask = f"section:{sec}:{day.isoformat()}"
        if not force and task_done(con, stask):
            continue
        su = f"{BASE}/{sec}?date={day.strftime('%d-%m-%Y')}"
        sr = client.get(su)
        if not sr.ok:
            log_task(con, stask, "dated_section_listing", "failed", sr.status, None, sr.attempts, sr.error)
            con.commit()
            sec_results[sec] = "failed"
            continue
        sl = [l for l in parse_listing(sr.text, sr.final_url) if l["section"] == sec]
        for l in sl:
            register_url(con, l["url"], "dated_section_listing", stask, listing_date=day.isoformat(),
                         listing_section=sec, listing_headline=l["headline"])
        log_task(con, stask, "dated_section_listing", "done", sr.status, len(sl), sr.attempts, "",
                 f"reason={'capped' if sec in capped else 'always_query'}; second_pass")
        con.commit()
        sec_results[sec] = len(sl)
    failed = [s for s, v in sec_results.items() if v == "failed"]
    return {"task": task, "ok": not failed, "links": row["n_links"] if row else 0, "second_pass": True,
            "capped_listing_counts": sec_results, **({"error": f"section listing failed: {failed}"} if failed else {})}


def date_range(start: date, end: date):
    d = start
    while d <= end:
        yield d
        d += timedelta(days=1)


def sample_dates(start: date, end: date, per_year: int, seed: int = 20261215) -> list[date]:
    """Deterministic stratified sample: per_year dates spread across each year's months."""
    rng = random.Random(seed)
    out = []
    for y in range(start.year, end.year + 1):
        months = list(range(1, 13))
        rng.shuffle(months)
        for m in sorted(months[:per_year]) if per_year <= 12 else months:
            for _ in range(max(1, per_year // 12)):
                d = date(y, m, rng.randint(1, 28))
                if start <= d <= end:
                    out.append(d)
    return sorted(set(out))


def resolve_dates(mode: str, start: str | None, end: str | None, per_year: int | None) -> list[date]:
    cfg = settings()["collection"]
    if mode == "test":
        return [date.fromisoformat(d) for d in cfg["test_dates"]]
    s = date.fromisoformat(start or cfg["target_start_date"])
    e_raw = end or cfg["target_end_date"]
    e = date.today() - timedelta(days=1) if e_raw == "latest" else date.fromisoformat(e_raw)
    if mode == "sample":
        return sample_dates(s, e, per_year or 4)
    if mode == "full":
        return list(date_range(s, e))
    raise ValueError("mode must be test | sample | full")
