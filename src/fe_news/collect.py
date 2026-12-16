"""Raw HTML retrieval with a processed-URL registry.

* Live hosts (today, online) are fetched directly; legacy hosts only through the
  Wayback Machine (id_ raw mode) using the best (HTTP 200 preferred) capture.
* If a live URL returns 404/410 and a Wayback capture is known, the capture is
  tried as a fallback and the provenance is recorded (via='wayback_fallback').
* One fetch per article_key by default: verified URL variants (print /
  public/print / public/section / section) are not re-downloaded; they are kept
  in the inventory and resolved in the duplicate map. --all-variants overrides.
* Raw HTML is gzip-stored under data/raw/html/<host_key>/<aa>/<sha1>.html.gz and
  NEVER overwritten: a re-fetch with different bytes gets a new timestamped file.
* Failures are recorded in fetch_state with status 'failed' and stay separate
  from successes; re-running retries them (up to --max-attempts).
"""

from __future__ import annotations

import gzip
import hashlib
import re
import logging
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from . import project_path, settings
from .httpclient import FetchResult, PoliteClient
from .registry import now
from .urls import wayback_url

log = logging.getLogger("fe_news.collect")
HTML_TYPES = ("text/html", "application/xhtml")


def raw_path_for(host_key: str, fetch_url: str, content: bytes) -> Path:
    root = project_path(settings()["paths"]["raw_html"])
    h = hashlib.sha1(fetch_url.encode("utf-8")).hexdigest()
    p = root / host_key / h[:2] / f"{h}.html.gz"
    if p.exists():
        with gzip.open(p, "rb") as fh:
            if fh.read() == content:
                return p
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
        p = root / host_key / h[:2] / f"{h}.{stamp}.html.gz"
    return p


def store_raw(host_key: str, fetch_url: str, content: bytes) -> tuple[Path, str]:
    p = raw_path_for(host_key, fetch_url, content)
    if not p.exists():
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp")
        with gzip.open(tmp, "wb") as fh:
            fh.write(content)
        tmp.replace(p)
    return p, hashlib.sha1(content).hexdigest()


def decode_html(data: bytes) -> str:
    """Decode raw bytes: valid UTF-8 first; otherwise the declared charset, with
    ISO-8859-1 treated as cp1252 (browsers do the same; legacy FE pages declare
    ISO-8859-1 but use cp1252 quotes). Last resort: UTF-8 with replacement."""
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        pass
    m = re.search(rb"charset\s*=\s*[\"']?([A-Za-z0-9_-]+)", data[:4096])
    cs = (m.group(1).decode("ascii", "ignore").lower() if m else "cp1252")
    if cs in ("iso-8859-1", "latin-1", "latin1", "us-ascii", "windows-1252"):
        cs = "cp1252"
    try:
        return data.decode(cs)
    except (LookupError, UnicodeDecodeError):
        return data.decode("utf-8", errors="replace")


def read_raw(path: str | Path) -> str:
    with gzip.open(path, "rb") as fh:
        data = fh.read()
    return decode_html(data)


def choose_fetch(row: sqlite3.Row) -> tuple[str, str, str]:
    """Return (fetch_url, via, capture_timestamp)."""
    if row["host_key"] in ("today", "online"):
        return row["canonical_url"], "live", ""
    ts = row["best_capture_timestamp"]
    if ts:
        return wayback_url(row["best_capture_original"] or row["canonical_url"], ts), "wayback", ts
    return "", "none", ""


def _record(con, canonical_url, fetch_url, via, ts, res: FetchResult | None, raw_path="", sha1="", error=""):
    cur = con.execute("""INSERT INTO fetches (canonical_url, fetch_url, via, capture_timestamp, http_status, final_url,
                         content_type, n_bytes, raw_path, content_sha1, attempts, error, fetched_at)
                         VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                      (canonical_url, fetch_url, via, ts, res.status if res else None, res.final_url if res else "",
                       res.content_type if res else "", len(res.content) if res else 0, str(raw_path), sha1,
                       res.attempts if res else 0, error or (res.error if res else ""), now()))
    return cur.lastrowid


def _set_state(con, canonical_url, status, fetch_id, detail):
    con.execute("""INSERT INTO fetch_state VALUES (?,?,?,1,?,?)
                   ON CONFLICT(canonical_url) DO UPDATE SET status=excluded.status, last_fetch_id=excluded.last_fetch_id,
                   n_attempts=fetch_state.n_attempts+1, detail=excluded.detail, updated_at=excluded.updated_at""",
                (canonical_url, status, fetch_id, detail[:500], now()))


MAX_ALT_CAPTURES = 2


def alternate_captures(con: sqlite3.Connection, canonical_url: str, exclude_ts: set[str] = frozenset(),
                       exclude_digests: set[str] = frozenset(), limit: int = 2) -> list[tuple[str, str]]:
    """Other HTTP-200 Wayback captures of the same canonical URL (from the CDX
    sightings), one per distinct content digest, newest first. Capture
    timestamps are retrieval provenance only, never publication dates."""
    rows = con.execute("""SELECT original_url, capture_timestamp, digest FROM url_sightings
                          WHERE canonical_url = ? AND (source LIKE 'cdx%' OR source = 'wayback_cdx') AND statuscode = '200'
                            AND capture_timestamp <> '' ORDER BY capture_timestamp DESC""",
                       (canonical_url,)).fetchall()
    out, seen = [], set(exclude_digests)
    for orig, ts, dg in rows:
        if ts in exclude_ts or (dg and dg in seen):
            continue
        seen.add(dg)
        out.append((orig, ts))
        if len(out) >= limit:
            break
    return out


def refetch_alternate(con: sqlite3.Connection, canonical_urls: list[str], max_alt: int = MAX_ALT_CAPTURES) -> dict:
    """For URLs whose stored Wayback capture held no article (e.g. a placeholder
    or homepage snapshot found at extraction), fetch a different capture.
    The earlier raw file and fetch row are kept; fetch_state points to the new
    fetch only if it succeeds."""
    client = PoliteClient("wayback_delay_seconds")
    stats = {"tried": 0, "replaced": 0, "no_alternate": 0, "failed": 0}
    for cu in canonical_urls:
        prev = con.execute("""SELECT f.capture_timestamp, f.content_sha1 FROM fetch_state s
                              JOIN fetches f ON f.fetch_id = s.last_fetch_id WHERE s.canonical_url = ?""", (cu,)).fetchone()
        tried = {r[0] for r in con.execute("SELECT capture_timestamp FROM fetches WHERE canonical_url = ?", (cu,))}
        tried_digests = {r[0] for r in con.execute(
            """SELECT u.digest FROM url_sightings u JOIN fetches f ON f.canonical_url = u.canonical_url
               AND f.capture_timestamp = u.capture_timestamp WHERE u.canonical_url = ?""", (cu,)) if r[0]}
        alts = alternate_captures(con, cu, exclude_ts=tried, exclude_digests=tried_digests, limit=max_alt)
        if not alts:
            stats["no_alternate"] += 1
            continue
        host = con.execute("SELECT host_key FROM urls WHERE canonical_url = ?", (cu,)).fetchone()
        host_key = host[0] if host else "unknown"
        ok = False
        for orig, ts in alts:
            stats["tried"] += 1
            url = wayback_url(orig, ts)
            res = client.get(url, check_robots=False)
            ctype_ok = any(t in (res.content_type or "").lower() for t in HTML_TYPES)
            if res.ok and ctype_ok and res.content and (not prev or hashlib.sha1(res.content).hexdigest() != prev[1]):
                path, sha1 = store_raw(host_key, url, res.content)
                fid = _record(con, cu, url, "wayback_alt", ts, res, path, sha1)
                _set_state(con, cu, "done", fid, "wayback_alt:previous_capture_empty")
                ok = True
                break
            _record(con, cu, url, "wayback_alt", ts, res, error=res.error or "alternate_capture_unusable")
        stats["replaced" if ok else "failed"] += 1
        con.commit()
    return stats


def fetch_one(con: sqlite3.Connection, clients: dict[str, PoliteClient], row: sqlite3.Row) -> str:
    fetch_url, via, ts = choose_fetch(row)
    cu = row["canonical_url"]
    if not fetch_url:
        fid = _record(con, cu, "", "none", "", None, error="no_live_host_and_no_wayback_capture")
        _set_state(con, cu, "failed", fid, "no_live_host_and_no_wayback_capture")
        return "failed"
    client = clients["live"] if via == "live" else clients["wayback"]
    res = client.get(fetch_url, check_robots=(via == "live"))
    if via == "live" and res.status in (404, 410) and row["best_capture_timestamp"]:
        _record(con, cu, fetch_url, via, "", res, error=f"live HTTP {res.status}; trying wayback")
        fetch_url, via, ts = wayback_url(row["best_capture_original"] or cu, row["best_capture_timestamp"]), \
            "wayback_fallback", row["best_capture_timestamp"]
        res = clients["wayback"].get(fetch_url, check_robots=False)
    ctype_ok = any(t in (res.content_type or "").lower() for t in HTML_TYPES)
    if via.startswith("wayback") and not (res.ok and ctype_ok and res.content):
        # alternative captures: a failed Wayback request is NOT zero coverage
        for orig, alt_ts in alternate_captures(con, cu, exclude_ts={ts}, limit=MAX_ALT_CAPTURES):
            _record(con, cu, fetch_url, via, ts, res, error=(res.error or f"HTTP {res.status}") + "; trying alternate capture")
            fetch_url, via, ts = wayback_url(orig, alt_ts), "wayback_alt", alt_ts
            res = clients["wayback"].get(fetch_url, check_robots=False)
            ctype_ok = any(t in (res.content_type or "").lower() for t in HTML_TYPES)
            if res.ok and ctype_ok and res.content:
                break
    if res.ok and ctype_ok and res.content:
        path, sha1 = store_raw(row["host_key"], fetch_url, res.content)
        fid = _record(con, cu, fetch_url, via, ts, res, path, sha1)
        _set_state(con, cu, "done", fid, via)
        return "done"
    err = res.error or ("non_html_content_type:" + (res.content_type or "none") if res.ok else "unknown")
    fid = _record(con, cu, fetch_url, via, ts, res, error=err)
    _set_state(con, cu, "failed", fid, err)
    return "failed"


def select_pending(con: sqlite3.Connection, where: str = "", params: tuple = (), limit: int | None = None,
                   max_attempts: int = 3, all_variants: bool = False, max_priority: int = 3):
    """Pending article candidates, one per article_key unless all_variants."""
    sql = f"""
        SELECT u.* FROM urls u LEFT JOIN fetch_state s ON s.canonical_url = u.canonical_url
        WHERE u.is_article_candidate = 1 AND COALESCE(u.priority, 9) <= ?
          AND (s.status IS NULL OR (s.status = 'failed' AND s.n_attempts < ?))
          {('AND ' + where) if where else ''}
        ORDER BY u.priority, u.host_key, u.listing_date, u.canonical_url
    """
    cur = con.execute(sql, (max_priority, max_attempts, *params))
    done_keys = set() if all_variants else {r[0] for r in con.execute(
        "SELECT DISTINCT u.article_key FROM urls u JOIN fetch_state s ON s.canonical_url=u.canonical_url WHERE s.status='done'")}
    seen = set()
    n = 0
    family_rank = {"today_section_article": 0, "today_special_issue": 0, "online_article": 0, "legacy_article": 0,
                   "today_public_section": 1, "today_print": 2, "today_public_print": 3,
                   "legacy_php_article": 0, "legacy_ref_article": 0,
                   "legacy_article_print": 4, "legacy_php_print": 4, "legacy_ref_print": 4}
    # group so the best variant of each key is attempted first
    rows = sorted(cur.fetchall(), key=lambda r: (r["priority"] or 9, family_rank.get(r["url_family"], 5)))
    for r in rows:
        k = r["article_key"] or r["canonical_url"]
        if not all_variants and (k in done_keys or k in seen):
            continue
        seen.add(k)
        yield r
        n += 1
        if limit and n >= limit:
            return


def collect(con: sqlite3.Connection, where: str = "", params: tuple = (), limit: int | None = None,
            max_attempts: int = 3, all_variants: bool = False, max_priority: int = 3, progress_every: int = 25) -> dict:
    clients = {"live": PoliteClient("live_site_delay_seconds"), "wayback": PoliteClient("wayback_delay_seconds")}
    pending = list(select_pending(con, where, params, limit, max_attempts, all_variants, max_priority))
    stats = {"selected": len(pending), "done": 0, "failed": 0}
    for i, row in enumerate(pending, 1):
        try:
            st = fetch_one(con, clients, row)
        except Exception as exc:  # recorded, never swallowed silently
            log.exception("unexpected error on %s", row["canonical_url"])
            fid = _record(con, row["canonical_url"], "", "error", "", None, error=f"{type(exc).__name__}: {exc}")
            _set_state(con, row["canonical_url"], "failed", fid, f"exception:{type(exc).__name__}")
            st = "failed"
        stats[st] += 1
        con.commit()
        if i % progress_every == 0:
            log.info("collect progress %d/%d done=%d failed=%d", i, len(pending), stats["done"], stats["failed"])
    return stats
