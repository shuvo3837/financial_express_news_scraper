"""SQLite registry: the single resumable state store for discovery, CDX batches,
downloads and the raw-HTML index. Nothing is kept only in RAM; every unit of
work is committed as it completes, so any interruption resumes cleanly.
"""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from . import project_path, settings

SCHEMA = """
CREATE TABLE IF NOT EXISTS urls (
    canonical_url TEXT PRIMARY KEY,
    article_key TEXT, host_key TEXT, host TEXT, url_family TEXT, url_section TEXT,
    slug TEXT, url_epoch INTEGER, legacy_date TEXT, legacy_id TEXT,
    is_article_candidate INTEGER, candidate_reason TEXT,
    slug_tier INTEGER, priority INTEGER,
    listing_date TEXT, listing_section TEXT, listing_headline TEXT,
    best_capture_timestamp TEXT, best_capture_status TEXT, best_capture_original TEXT,
    first_source TEXT, first_seen_at TEXT
);
CREATE INDEX IF NOT EXISTS ix_urls_key ON urls(article_key);
CREATE INDEX IF NOT EXISTS ix_urls_host ON urls(host_key, url_family);
CREATE TABLE IF NOT EXISTS url_sightings (
    original_url TEXT, canonical_url TEXT, source TEXT, source_detail TEXT,
    capture_timestamp TEXT, statuscode TEXT, mimetype TEXT, digest TEXT, seen_at TEXT,
    PRIMARY KEY (original_url, source, capture_timestamp)
);
CREATE INDEX IF NOT EXISTS ix_sight_canon ON url_sightings(canonical_url);
CREATE TABLE IF NOT EXISTS discovery_log (
    task TEXT PRIMARY KEY, kind TEXT, status TEXT, http_status INTEGER, n_links INTEGER,
    attempts INTEGER, error TEXT, detail TEXT, updated_at TEXT
);
CREATE TABLE IF NOT EXISTS cdx_batches (
    batch_id TEXT PRIMARY KEY, host TEXT, match_type TEXT, period TEXT, query_url TEXT,
    status TEXT, rows INTEGER, pages INTEGER, http_status INTEGER, attempts INTEGER,
    error TEXT, raw_path TEXT, queried_at TEXT
);
CREATE TABLE IF NOT EXISTS fetches (
    fetch_id INTEGER PRIMARY KEY AUTOINCREMENT,
    canonical_url TEXT, fetch_url TEXT, via TEXT, capture_timestamp TEXT,
    http_status INTEGER, final_url TEXT, content_type TEXT, n_bytes INTEGER,
    raw_path TEXT, content_sha1 TEXT, attempts INTEGER, error TEXT, fetched_at TEXT
);
CREATE INDEX IF NOT EXISTS ix_fetch_canon ON fetches(canonical_url);
CREATE TABLE IF NOT EXISTS fetch_state (
    canonical_url TEXT PRIMARY KEY, status TEXT, last_fetch_id INTEGER, n_attempts INTEGER,
    detail TEXT, updated_at TEXT
);
"""


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def db_path() -> Path:
    return project_path(settings()["paths"]["registry_db"])


def connect(path: Path | None = None) -> sqlite3.Connection:
    path = path or db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path, timeout=60)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA synchronous=NORMAL")
    con.executescript(SCHEMA)
    return con


@contextmanager
def transaction(con: sqlite3.Connection):
    try:
        yield con
        con.commit()
    except Exception:
        con.rollback()
        raise


URL_COLS = ["canonical_url", "article_key", "host_key", "host", "url_family", "url_section", "slug",
            "url_epoch", "legacy_date", "legacy_id", "is_article_candidate", "candidate_reason",
            "slug_tier", "priority", "listing_date", "listing_section", "listing_headline",
            "best_capture_timestamp", "best_capture_status", "best_capture_original", "first_source", "first_seen_at"]


def upsert_url(con: sqlite3.Connection, row: dict) -> None:
    """Insert a URL; on conflict fill empty listing/capture fields, keep first_source.
    Prefer an HTTP-200 capture as best_capture."""
    vals = [row.get(c) for c in URL_COLS]
    con.execute(f"""
        INSERT INTO urls ({",".join(URL_COLS)}) VALUES ({",".join("?" * len(URL_COLS))})
        ON CONFLICT(canonical_url) DO UPDATE SET
          listing_date = COALESCE(urls.listing_date, excluded.listing_date),
          legacy_date = COALESCE(urls.legacy_date, excluded.legacy_date),
          listing_section = COALESCE(urls.listing_section, excluded.listing_section),
          listing_headline = COALESCE(urls.listing_headline, excluded.listing_headline),
          priority = MIN(COALESCE(urls.priority, 9), COALESCE(excluded.priority, 9)),
          best_capture_timestamp = CASE
              WHEN urls.best_capture_timestamp IS NULL THEN excluded.best_capture_timestamp
              WHEN urls.best_capture_status != '200' AND excluded.best_capture_status = '200' THEN excluded.best_capture_timestamp
              ELSE urls.best_capture_timestamp END,
          best_capture_original = CASE
              WHEN urls.best_capture_timestamp IS NULL THEN excluded.best_capture_original
              WHEN urls.best_capture_status != '200' AND excluded.best_capture_status = '200' THEN excluded.best_capture_original
              ELSE urls.best_capture_original END,
          best_capture_status = CASE
              WHEN urls.best_capture_status IS NULL THEN excluded.best_capture_status
              WHEN excluded.best_capture_status = '200' THEN '200'
              ELSE urls.best_capture_status END
    """, vals)


def add_sighting(con: sqlite3.Connection, original_url: str, canonical_url: str, source: str,
                 source_detail: str = "", capture_timestamp: str = "", statuscode: str = "",
                 mimetype: str = "", digest: str = "") -> None:
    con.execute("""INSERT OR IGNORE INTO url_sightings VALUES (?,?,?,?,?,?,?,?,?)""",
                (original_url, canonical_url, source, source_detail, capture_timestamp or "",
                 statuscode, mimetype, digest, now()))


def log_task(con: sqlite3.Connection, task: str, kind: str, status: str, http_status: int | None = None,
             n_links: int | None = None, attempts: int = 0, error: str = "", detail: str = "") -> None:
    con.execute("""INSERT INTO discovery_log VALUES (?,?,?,?,?,?,?,?,?)
                   ON CONFLICT(task) DO UPDATE SET status=excluded.status, http_status=excluded.http_status,
                   n_links=excluded.n_links, attempts=discovery_log.attempts+excluded.attempts,
                   error=excluded.error, detail=excluded.detail, updated_at=excluded.updated_at""",
                (task, kind, status, http_status, n_links, attempts, error[:1000], detail[:2000], now()))


def task_done(con: sqlite3.Connection, task: str) -> bool:
    r = con.execute("SELECT status FROM discovery_log WHERE task=?", (task,)).fetchone()
    return bool(r and r["status"] == "done")
