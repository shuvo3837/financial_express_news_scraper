"""Progressive, resumable full-scale crawl of the FE print-edition archive.

Why progressive: a polite crawl of every business article 2012-2026 needs
several days of wall-clock time (about 110k+ pages at ~3 s each). If it is
interrupted, the data collected so far must still be usable and unbiased in
time. Months are therefore processed in bit-reversal (van der Corput) order
over the whole 2012-01 .. end range, so after k months the collected data are
k COMPLETE calendar months spread evenly across all years, rather than the
first k months of 2012. Within a month every day is crawled.

Per day (today host = print edition):
  1. /archive/YYYY-MM-DD (all sections, at most 6 links each);
  2. dated section listings /<section>?date=DD-MM-YYYY for capped sections in
     REQUERY_SECTIONS plus ALWAYS_SECTIONS (complete day lists);
  3. collect raw HTML for that day's selected articles:
       * every article listed in FULL_SECTIONS (stock-corporate, trade-market);
       * articles from other sections whose URL slug (= headline words) names
         a panel company or carries market / sector / macro vocabulary
         (prefilter slug tier 1-2), excluding EXCLUDED_SECTIONS.
  4. the day is marked complete in table crawl_days only when discovery
     succeeded and every selected article was fetched or definitively failed.

Day status values: complete | discovery_failed | incomplete. A day that is not
in crawl_days was NOT CRAWLED -- it must never be read as "no news".
"""

from __future__ import annotations

import logging
import sqlite3
from datetime import date, timedelta

from .collect import fetch_one, select_pending
from .discovery import BASE, discover_day
from .httpclient import PoliteClient
from .registry import now

log = logging.getLogger("fe_news.crawl")

FULL_SECTIONS = ("stock-corporate", "trade-market")
REQUERY_SECTIONS = ("stock-corporate", "trade-market", "first-page", "last-page", "editorial",
                    "politics-policies", "trade-commodities", "economy")
ALWAYS_SECTIONS = ("trade-commodities",)
EXCLUDED_SECTIONS = ("sports", "world", "photo", "photos")
CRAWL_VERSION = "crawl-1.0"

SCHEMA = """
CREATE TABLE IF NOT EXISTS crawl_days (
    day TEXT PRIMARY KEY, worker TEXT, status TEXT, n_listed INTEGER, n_selected INTEGER,
    n_done INTEGER, n_failed INTEGER, detail TEXT, crawl_version TEXT, updated_at TEXT
);
"""


def month_list(start: str, end: str) -> list[str]:
    y, m = map(int, start.split("-")[:2])
    ey, em = map(int, end.split("-")[:2])
    out = []
    while (y, m) <= (ey, em):
        out.append(f"{y:04d}-{m:02d}")
        m += 1
        if m == 13:
            y, m = y + 1, 1
    return out


def van_der_corput_order(n: int) -> list[int]:
    """Permutation of range(n) in base-2 radical-inverse order: 0, n/2, n/4, 3n/4, ...
    Every prefix is spread approximately uniformly over [0, n)."""
    if n <= 0:
        return []
    bits = max(1, (n - 1).bit_length())
    seen, out = set(), []
    for i in range(1 << bits):
        r = int(format(i, f"0{bits}b")[::-1], 2)
        idx = r * n >> bits
        if idx not in seen:
            seen.add(idx)
            out.append(idx)
    out.extend(i for i in range(n) if i not in seen)  # safety; normally empty
    return out


def ordered_months(start: str, end: str) -> list[str]:
    ms = month_list(start, end)
    return [ms[i] for i in van_der_corput_order(len(ms))]


def days_of_month(ym: str, last_day: date) -> list[date]:
    y, m = map(int, ym.split("-"))
    d = date(y, m, 1)
    out = []
    while d.month == m and d <= last_day:
        out.append(d)
        d += timedelta(days=1)
    return out


def selection_where() -> str:
    full = ",".join(f"'{s}'" for s in FULL_SECTIONS)
    excl = ",".join(f"'{s}'" for s in EXCLUDED_SECTIONS)
    return (f"u.host_key = 'today' AND u.listing_date = ? AND "
            f"(COALESCE(u.listing_section, u.url_section) IN ({full}) OR "
            f"(COALESCE(u.slug_tier, 3) IN (1, 2) AND COALESCE(u.listing_section, u.url_section, '') NOT IN ({excl})))")


def is_selected(section: str | None, slug_tier: int | None) -> bool:
    """Python mirror of selection_where() for tests and reporting."""
    sec = (section or "").lower()
    if sec in FULL_SECTIONS:
        return True
    return (slug_tier in (1, 2)) and sec not in EXCLUDED_SECTIONS


def _definitive_failure(con: sqlite3.Connection, canonical_url: str) -> bool:
    r = con.execute("""SELECT f.http_status FROM fetch_state s JOIN fetches f ON f.fetch_id = s.last_fetch_id
                       WHERE s.canonical_url = ? AND s.status = 'failed'""", (canonical_url,)).fetchone()
    return bool(r and r[0] in (404, 410))


def crawl_day(con: sqlite3.Connection, client: PoliteClient, wayback: PoliteClient, day: date,
              worker: str, max_attempts: int = 3) -> dict:
    d = day.isoformat()
    prev = con.execute("SELECT status FROM crawl_days WHERE day=?", (d,)).fetchone()
    if prev and prev[0] == "complete":
        return {"day": d, "skipped": True}
    r = discover_day(con, client, day, requery_sections=REQUERY_SECTIONS, always_sections=ALWAYS_SECTIONS)
    if not r.get("ok") and not r.get("skipped"):
        con.execute("INSERT OR REPLACE INTO crawl_days VALUES (?,?,?,?,?,?,?,?,?,?)",
                    (d, worker, "discovery_failed", None, None, None, None, str(r.get("error", ""))[:500],
                     CRAWL_VERSION, now()))
        con.commit()
        return {"day": d, "ok": False, "error": r.get("error")}
    n_listed = con.execute("SELECT COUNT(DISTINCT article_key) FROM urls WHERE host_key='today' AND listing_date=?",
                           (d,)).fetchone()[0]
    pending = [r for r in select_pending(con, selection_where(), (d,), None, max_attempts, False, 9)
               if not _definitive_failure(con, r["canonical_url"])]
    stats = {"done": 0, "failed": 0}
    clients = {"live": client, "wayback": wayback}
    for row in pending:
        try:
            st = fetch_one(con, clients, row)
        except Exception as exc:  # recorded, never swallowed silently
            log.exception("unexpected error on %s", row["canonical_url"])
            from .collect import _record, _set_state
            fid = _record(con, row["canonical_url"], "", "error", "", None, error=f"{type(exc).__name__}: {exc}")
            _set_state(con, row["canonical_url"], "failed", fid, f"exception:{type(exc).__name__}")
            st = "failed"
        stats[st] += 1
        con.commit()
    # totals over the whole selection (including articles fetched in earlier runs)
    sel = con.execute(f"""SELECT COUNT(DISTINCT u.article_key),
                                 COUNT(DISTINCT CASE WHEN s.status='done' THEN u.article_key END)
                          FROM urls u LEFT JOIN fetch_state s ON s.canonical_url = u.canonical_url
                          WHERE u.is_article_candidate = 1 AND {selection_where()}""", (d,)).fetchone()
    n_sel, n_done = sel[0], sel[1]
    # HTTP 404/410 is a definitive answer (the page no longer exists); only transient failures are retried
    still_pending = [r for r in select_pending(con, selection_where(), (d,), None, max_attempts, False, 9)
                     if not _definitive_failure(con, r["canonical_url"])]
    status = "complete" if not still_pending else "incomplete"
    con.execute("INSERT OR REPLACE INTO crawl_days VALUES (?,?,?,?,?,?,?,?,?,?)",
                (d, worker, status, n_listed, n_sel, n_done, n_sel - n_done,
                 f"fetched_this_run={stats}", CRAWL_VERSION, now()))
    con.commit()
    return {"day": d, "ok": True, "listed": n_listed, "selected": n_sel, "done": n_done, **stats}


def run_worker(con: sqlite3.Connection, worker: int, workers: int, start: str, end_day: date,
               max_months: int | None = None, delay_key: str = "crawl_live_delay_seconds") -> dict:
    con.executescript(SCHEMA)
    months = ordered_months(start, end_day.strftime("%Y-%m"))
    mine = [m for i, m in enumerate(months) if i % workers == worker]
    if max_months:
        mine = mine[:max_months]
    client = PoliteClient(delay_key)
    wayback = PoliteClient("wayback_delay_seconds")
    out = {"worker": f"{worker}/{workers}", "months_planned": len(mine), "months_done": 0, "days": 0,
           "days_failed": 0, "articles_done": 0, "articles_failed": 0}
    for ym in mine:
        for day in days_of_month(ym, end_day):
            r = crawl_day(con, client, wayback, day, f"{worker}/{workers}")
            if r.get("skipped"):
                continue
            out["days"] += 1
            if not r.get("ok"):
                out["days_failed"] += 1
            out["articles_done"] += r.get("done", 0) if not r.get("skipped") else 0
            out["articles_failed"] += r.get("failed", 0)
            log.info("crawl %s %s", ym, r)
        out["months_done"] += 1
        log.info("worker %d/%d finished month %s (%d/%d)", worker, workers, ym, out["months_done"], len(mine))
    return out


def crawl_status(con: sqlite3.Connection) -> list[dict]:
    con.executescript(SCHEMA)
    rows = con.execute("""SELECT substr(day,1,7) AS ym, status, COUNT(*), SUM(n_selected), SUM(n_done), SUM(n_failed)
                          FROM crawl_days GROUP BY 1,2 ORDER BY 1,2""").fetchall()
    return [{"month": r[0], "status": r[1], "days": r[2], "selected": r[3], "done": r[4], "failed": r[5]} for r in rows]


__all__ = ["BASE", "run_worker", "crawl_day", "ordered_months", "van_der_corput_order", "is_selected",
           "selection_where", "crawl_status", "FULL_SECTIONS"]
