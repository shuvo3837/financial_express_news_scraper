"""Extraction + tagging over the raw HTML store -> article-level CSV.

Deterministic and re-runnable: the output is rebuilt from raw HTML + registry +
configuration only. Rows are streamed (no corpus held in memory). Every fetched
record produces exactly one row, including failed extractions, so no row is
silently dropped.
"""

from __future__ import annotations

import csv
import hashlib
import json
import logging
import sqlite3
from datetime import date, datetime
from pathlib import Path

from . import PIPELINE_VERSION
from .collect import read_raw
from .extract import extract_article
from .classify import classify
from .tagging import get_tagger
from .urls import parse_url

log = logging.getLogger("fe_news.process")

ARTICLE_COLUMNS = [
    "article_id", "original_url", "n_original_url_variants", "canonical_url", "article_key", "source_host", "host_key",
    "url_family", "source_section", "section_source", "url_section", "listing_date", "listing_headline",
    "headline", "kicker", "publication_date", "publication_time", "publication_datetime", "publication_datetime_utc",
    "date_source", "time_source", "date_raw", "date_format", "weekday_mismatch", "raw_byline", "author", "author_source",
    "full_article_text", "article_text_length", "paragraph_count",
    "url_timestamp", "url_timestamp_datetime_utc", "url_timestamp_datetime_dhaka", "epoch_minus_pubdate_hours",
    "archive_capture_timestamp", "archive_capture_datetime", "listing_minus_pubdate_days", "date_conflict",
    "fetch_via", "fetch_url", "http_status", "final_url", "content_type", "raw_html_path", "raw_sha1", "body_sha1",
    "layout", "extraction_status", "extraction_error", "collection_timestamp",
    "company_tags", "company_tag_detail", "sector_tags", "sector_evidence", "market_wide", "market_reason",
    "macro_flag", "non_panel_entities", "review_flags", "financial_relevance", "relevance_score",
    "relevance_reasons", "news_type", "classification_confidence",
    "article_type", "article_type_label", "article_type_evidence", "news_level", "is_stock_news", "is_sector_news",
    "is_market_news", "is_macro_news", "tickers", "company_names", "sectors", "relevance_confidence",
    "classification_reason", "classify_version", "review_status", "later_edit_risk",
    "dictionary_version", "extractor_version", "pipeline_version",
]


def article_id(canonical_url: str) -> str:
    return "fe_" + hashlib.sha1(canonical_url.encode("utf-8")).hexdigest()[:16]


def _confidence(tags: dict) -> str:
    if any(d["strength"] == "strong" and d["confidence"] == "high" for d in tags["company_detail"]) or tags["market_wide"] \
            or any(v.get("confidence") == "high" for k, v in tags["sector_evidence"].items() if k in tags["sector_tags"]):
        return "high"
    if tags["company_tags"] or any(v.get("confidence") == "medium" for k, v in tags["sector_evidence"].items()
                                   if k in tags["sector_tags"]):
        return "medium"
    return "low"


def _later_edit_risk(via: str, rec: dict) -> str:
    if via == "live":
        risk = "live_fetch_current_version"
        mod, pub = rec.get("page_modified_datetime"), rec.get("publication_datetime_utc")
        if mod and pub and mod[:19] != pub[:19]:
            risk += ";modified_after_publication"
        return risk
    cap, pub = rec.get("archive_capture_datetime", ""), rec.get("publication_date", "")
    if cap and pub:
        gap = (date.fromisoformat(cap[:10]) - date.fromisoformat(pub)).days
        return f"wayback_capture_{gap}d_after_publication"
    return "unknown"


def build_row(r: sqlite3.Row, originals: list[str]) -> dict:
    info = parse_url(r["canonical_url"])
    html = read_raw(r["raw_path"])
    rec = extract_article(html, info, r["http_status"], r["capture_timestamp"] or "", r["final_url"] or "")
    tags = get_tagger().tag(rec["headline"], rec["full_article_text"], rec["page_section"])
    row = {c: "" for c in ARTICLE_COLUMNS}
    row.update({k: rec.get(k, "") for k in ARTICLE_COLUMNS if k in rec})
    gap_h = ""
    if rec["publication_date"] and info.url_epoch:
        pub_mid = datetime.fromisoformat(rec["publication_date"] + "T00:00:00+06:00")
        gap_h = round((info.url_epoch - pub_mid.timestamp()) / 3600, 2)
    lgap = ""
    if rec["publication_date"] and r["listing_date"]:
        lgap = (date.fromisoformat(r["listing_date"]) - date.fromisoformat(rec["publication_date"])).days
    row.update({
        "article_id": article_id(r["canonical_url"]),
        "original_url": originals[0] if originals else r["canonical_url"],
        "n_original_url_variants": len(originals),
        "canonical_url": r["canonical_url"], "article_key": r["article_key"], "source_host": r["host"],
        "host_key": r["host_key"], "url_family": r["url_family"],
        "source_section": rec["page_section"], "section_source": rec["section_source"],
        "url_section": r["url_section"] or "", "listing_date": r["listing_date"] or "",
        "listing_headline": r["listing_headline"] or "",
        "epoch_minus_pubdate_hours": gap_h, "listing_minus_pubdate_days": lgap,
        "fetch_via": r["via"], "fetch_url": r["fetch_url"], "content_type": r["content_type"],
        "raw_html_path": r["raw_path"], "raw_sha1": r["content_sha1"], "collection_timestamp": r["fetched_at"],
        "company_tags": ";".join(tags["company_tags"]),
        "company_tag_detail": json.dumps(tags["company_detail"], ensure_ascii=False),
        "sector_tags": ";".join(tags["sector_tags"]),
        "sector_evidence": json.dumps(tags["sector_evidence"], ensure_ascii=False),
        "market_wide": tags["market_wide"], "market_reason": tags["market_reason"] or "",
        "macro_flag": tags["macro_flag"],
        "non_panel_entities": ";".join(sorted({n["entity"] for n in tags["non_panel_entities"]})),
        "review_flags": ";".join(tags["review_flags"]),
        "financial_relevance": tags["financial_relevance"], "relevance_score": tags["relevance_score"],
        "relevance_reasons": ";".join(tags["relevance_reasons"]), "news_type": tags["news_type"],
        "classification_confidence": _confidence(tags),
        "later_edit_risk": _later_edit_risk(r["via"], rec),
        "dictionary_version": tags["dictionary_version"], "pipeline_version": PIPELINE_VERSION,
    })
    row.update(classify(tags, rec["headline"], rec["full_article_text"]))
    needs = rec["extraction_status"] != "ok" or tags["financial_relevance"] == "uncertain" or tags["review_flags"] \
        or rec.get("weekday_mismatch")
    # Step 14 pilot: slug-only URLs (2012-2016) with generic slugs ("sports-digest", "prayer-timings")
    # resolve to ONE page, often from another year. If the FE listing date and the page date disagree
    # by more than a day, the fetched page is not the listed article: flag it so it is excluded.
    if lgap != "" and abs(lgap) > 1:
        row["date_conflict"] = "listing_vs_page_date_gt_1d:slug_collision_suspected"
        needs = True
    row["review_status"] = "needs_review" if needs else "auto_unreviewed"
    return row


def _safe_build(item: tuple) -> tuple[dict, str]:
    """Worker for the parallel pool: (row-dict, originals) -> (row, error). Module-level so it pickles on Windows."""
    r, originals = item
    try:
        return build_row(r, originals), ""
    except Exception as exc:  # noqa: BLE001 - recorded in the row, as in the serial path
        row = {c: "" for c in ARTICLE_COLUMNS}
        row.update({"article_id": article_id(r["canonical_url"]), "canonical_url": r["canonical_url"],
                    "raw_html_path": r["raw_path"], "extraction_status": "failed",
                    "extraction_error": f"exception:{type(exc).__name__}:{exc}", "review_status": "needs_review",
                    "pipeline_version": PIPELINE_VERSION})
        return row, f"{type(exc).__name__}: {exc}"


def process(con: sqlite3.Connection, out_csv: Path, log_csv: Path, where: str = "", params: tuple = (),
            workers: int | None = None) -> dict:
    """Extract every fetched page. workers > 1 uses an ORDERED process pool (imap), so the output rows and their
    order are identical to the serial run; only wall-clock time changes. Default: cpu_count - 2."""
    import os
    if workers is None:
        workers = max(1, (os.cpu_count() or 2) - 2)
    sql = f"""SELECT u.*, f.fetch_url, f.via, f.capture_timestamp, f.http_status, f.final_url, f.content_type,
                     f.raw_path, f.content_sha1, f.fetched_at
              FROM fetch_state s JOIN fetches f ON f.fetch_id = s.last_fetch_id
              JOIN urls u ON u.canonical_url = s.canonical_url
              WHERE s.status = 'done' {('AND ' + where) if where else ''}
              ORDER BY u.canonical_url"""
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    log_csv.parent.mkdir(parents=True, exist_ok=True)
    stats = {"rows_read": 0, "rows_written": 0, "extraction_ok": 0, "extraction_partial": 0, "extraction_failed": 0,
             "exceptions": 0}
    with open(out_csv, "w", newline="", encoding="utf-8-sig") as fo, open(log_csv, "w", newline="", encoding="utf-8-sig") as fl:
        w = csv.DictWriter(fo, fieldnames=ARTICLE_COLUMNS)
        w.writeheader()
        lw = csv.writer(fl)
        lw.writerow(["article_id", "canonical_url", "raw_html_path", "layout", "extraction_status", "extraction_error",
                     "publication_date", "date_source", "time_source", "article_text_length", "logged_at"])
        def items():
            for r in con.execute(sql, params).fetchall():
                originals = [x[0] for x in con.execute(
                    "SELECT original_url FROM url_sightings WHERE canonical_url=? ORDER BY seen_at, original_url",
                    (r["canonical_url"],))]
                yield dict(r), originals

        if workers > 1:
            import multiprocessing as mp
            pool = mp.get_context("spawn").Pool(workers)
            results = pool.imap(_safe_build, list(items()), chunksize=32)  # list: sqlite must stay on this thread
        else:
            pool, results = None, map(_safe_build, items())
        try:
          for row, err in results:
            stats["rows_read"] += 1
            if err:
                log.error("processing failed for %s: %s", row["canonical_url"], err)
                stats["exceptions"] += 1
            if stats["rows_read"] % 5000 == 0:
                log.info("process: %d rows", stats["rows_read"])
            w.writerow(row)
            stats["rows_written"] += 1
            stats[f"extraction_{row['extraction_status'] or 'failed'}"] = stats.get(f"extraction_{row['extraction_status'] or 'failed'}", 0) + 1
            lw.writerow([row["article_id"], row["canonical_url"], row["raw_html_path"], row["layout"],
                         row["extraction_status"], row["extraction_error"], row["publication_date"],
                         row["date_source"], row["time_source"], row["article_text_length"],
                         datetime.now().isoformat(timespec="seconds")])
        finally:
            if pool is not None:
                pool.close()
                pool.join()
    return stats
