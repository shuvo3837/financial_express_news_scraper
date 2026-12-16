"""Archive coverage inventory (data/archive_inventory/*) from the registry.

Every count is labelled with what it measures:
  * cdx_captures_by_capture_month: Wayback capture rows, by CAPTURE month (not publication);
  * article_urls_by_edition_month: distinct article keys whose EDITION month is known from
    page-independent evidence (FE listing date, legacy URL date, or URL-epoch -> Dhaka date);
  * crawl_days_*: days of the live FE archive actually crawled (fe_news.crawl);
  * fetched_* / with_page_date: retrieved pages and pages whose own publication date was extracted.
Never: capture time as publication time, or a failed request as zero coverage.
"""

from __future__ import annotations

import csv
import sqlite3
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

DHAKA = timezone(timedelta(hours=6))
CDX_SOURCES = ("wayback_cdx", "cdx_inventory_2012_2026_csv")


def _blank(v) -> bool:
    return v is None or (isinstance(v, float) and v != v) or str(v).strip() in ("", "nan", "None")


def _edition_date(listing_date, legacy_date, url_epoch) -> tuple[str, str]:
    # pandas gives NaN (truthy!) for SQL NULL: normalise first (bug fixed 2026-12-16: every
    # legacy URL had been dated NaN and dropped from the per-month counts)
    listing_date, legacy_date, url_epoch = ("" if _blank(v) else v for v in (listing_date, legacy_date, url_epoch))
    if listing_date:
        return listing_date, "fe_listing_date"
    if legacy_date:
        return legacy_date, "legacy_url_date"
    if url_epoch:
        try:
            return datetime.fromtimestamp(int(url_epoch), DHAKA).date().isoformat(), "url_epoch_upload_time"
        except (ValueError, OverflowError, OSError):
            pass
    return "", "unknown"


def article_url_table(con: sqlite3.Connection) -> pd.DataFrame:
    q = f"""SELECT u.canonical_url, u.article_key, u.host_key, u.url_family, u.listing_date, u.legacy_date, u.url_epoch,
                   u.listing_section, u.url_section,
                   COUNT(s.capture_timestamp) AS n_captures, MIN(NULLIF(s.capture_timestamp,'')) AS first_capture,
                   MAX(NULLIF(s.capture_timestamp,'')) AS last_capture,
                   SUM(CASE WHEN s.statuscode='200' THEN 1 ELSE 0 END) AS n_captures_200,
                   SUM(CASE WHEN s.statuscode LIKE '3%' THEN 1 ELSE 0 END) AS n_captures_3xx,
                   SUM(CASE WHEN s.statuscode LIKE '4%' OR s.statuscode LIKE '5%' THEN 1 ELSE 0 END) AS n_captures_err,
                   COUNT(DISTINCT NULLIF(s.digest,'')) AS n_distinct_digests,
                   fs.status AS fetch_status
            FROM urls u JOIN url_sightings s ON s.canonical_url = u.canonical_url AND s.source IN {CDX_SOURCES}
            LEFT JOIN fetch_state fs ON fs.canonical_url = u.canonical_url
            WHERE u.is_article_candidate = 1
            GROUP BY u.canonical_url"""
    df = pd.read_sql_query(q, con)
    ed = df.apply(lambda r: _edition_date(r.listing_date, r.legacy_date, r.url_epoch), axis=1, result_type="expand")
    df["edition_date"], df["edition_date_source"] = ed[0], ed[1]
    df["duplicate_captures"] = (df.n_captures - 1).clip(lower=0)
    return df


def build(con: sqlite3.Connection, out_dir: Path, start: date, end: date) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    # 1. CDX article URLs
    au = article_url_table(con)
    au.to_csv(out_dir / "cdx_article_urls.csv", index=False, encoding="utf-8-sig")

    # 2. capture rows by capture month and resource class
    cap = pd.read_sql_query(f"""SELECT substr(s.capture_timestamp,1,6) AS ym, COALESCE(u.host_key, 'non_article') AS host_key,
                                    CASE WHEN u.is_article_candidate = 1 THEN 'article' ELSE 'other_or_resource' END AS kind,
                                    COUNT(*) AS n
                                FROM url_sightings s LEFT JOIN urls u ON u.canonical_url = s.canonical_url
                                WHERE s.source IN {CDX_SOURCES} AND s.capture_timestamp <> ''
                                GROUP BY 1,2,3""", con)

    # 3. crawl days
    con.execute("""CREATE TABLE IF NOT EXISTS crawl_days (day TEXT PRIMARY KEY, worker TEXT, status TEXT, n_listed INTEGER,
                   n_selected INTEGER, n_done INTEGER, n_failed INTEGER, detail TEXT, crawl_version TEXT, updated_at TEXT)""")
    cd = pd.read_sql_query("SELECT * FROM crawl_days", con)
    disc = pd.read_sql_query("""SELECT substr(task, 9) AS day, status, http_status, n_links, attempts, error
                                FROM discovery_log WHERE task LIKE 'archive:%'""", con)

    # 4. fetches with page dates: from the latest processed snapshot (optional)
    fetched = pd.read_sql_query("""SELECT u.host_key, u.listing_date, u.legacy_date, u.url_epoch, s.status, f.http_status
                                   FROM fetch_state s JOIN urls u ON u.canonical_url = s.canonical_url
                                   JOIN fetches f ON f.fetch_id = s.last_fetch_id""", con)
    fed = fetched.apply(lambda r: _edition_date(r.listing_date, r.legacy_date, r.url_epoch)[0], axis=1) if len(fetched) else []
    fetched["ym"] = pd.Series(fed, dtype=str).str[:7] if len(fetched) else ""

    # missing / status per date
    days, d = [], start
    cd_idx = cd.set_index("day") if len(cd) else pd.DataFrame()
    disc_idx = disc.drop_duplicates("day").set_index("day") if len(disc) else pd.DataFrame()
    cdx_days = au[au.edition_date != ""].groupby(["edition_date", "host_key"]).size().unstack(fill_value=0)
    while d <= end:
        k = d.isoformat()
        st = cd_idx.status.get(k) if len(cd_idx) else None
        ds = disc_idx.status.get(k) if len(disc_idx) else None
        nl = disc_idx.n_links.get(k) if len(disc_idx) else None
        if st == "complete":
            status = "collected_complete" if (nl or 0) > 0 else "archive_day_empty"
        elif st:
            status = f"collection_{st}"
        elif ds == "done":
            status = "discovered_not_collected" if (nl or 0) > 0 else "archive_day_empty"
        elif ds == "failed":
            status = "discovery_failed"
        else:
            status = "not_crawled"
        row = {"date": k, "weekday": d.strftime("%a"), "status": status,
               "archive_links": "" if nl is None or pd.isna(nl) else int(nl),
               "articles_selected": "" if st is None else cd_idx.n_selected.get(k),
               "articles_fetched": "" if st is None else cd_idx.n_done.get(k),
               "articles_failed": "" if st is None else cd_idx.n_failed.get(k)}
        for h in ("today", "legacy", "online"):
            row[f"cdx_article_urls_{h}"] = int(cdx_days.at[k, h]) if (k in cdx_days.index and h in cdx_days.columns) else 0
        days.append(row)
        d += timedelta(days=1)
    md = pd.DataFrame(days)
    md[md.status != "collected_complete"].to_csv(out_dir / "missing_dates.csv", index=False, encoding="utf-8-sig")

    # monthly coverage
    months = sorted({r["date"][:7] for r in days})
    au_m = au[au.edition_date != ""].assign(ym=au.edition_date.str[:7]).groupby(["ym", "host_key"]).article_key.nunique().unstack(fill_value=0)
    cap_m = cap.assign(ym=cap.ym.str[:4] + "-" + cap.ym.str[4:6]).groupby(["ym", "kind"]).n.sum().unstack(fill_value=0)
    fe_m = fetched.groupby(["ym", "status"]).size().unstack(fill_value=0) if len(fetched) else pd.DataFrame()
    rows = []
    for ym in months:
        mdm = md[md.date.str[:7] == ym]
        r = {"year": ym[:4], "month": ym, "calendar_days": len(mdm),
             "days_collected_complete": int((mdm.status == "collected_complete").sum()),
             "days_archive_empty": int((mdm.status == "archive_day_empty").sum()),
             "days_discovery_failed": int((mdm.status == "discovery_failed").sum()),
             "days_not_crawled": int((mdm.status == "not_crawled").sum())}
        for h in ("today", "legacy", "online"):
            r[f"article_urls_by_edition_month_{h}"] = int(au_m.at[ym, h]) if (ym in au_m.index and h in au_m.columns) else 0
        r["cdx_capture_rows_by_capture_month_article"] = int(cap_m.at[ym, "article"]) if (ym in cap_m.index and "article" in cap_m.columns) else 0
        r["cdx_capture_rows_by_capture_month_other"] = int(cap_m.at[ym, "other_or_resource"]) if (ym in cap_m.index and "other_or_resource" in cap_m.columns) else 0
        r["pages_fetched_ok"] = int(fe_m.at[ym, "done"]) if (len(fe_m) and ym in fe_m.index and "done" in fe_m.columns) else 0
        r["pages_fetch_failed"] = int(fe_m.at[ym, "failed"]) if (len(fe_m) and ym in fe_m.index and "failed" in fe_m.columns) else 0
        rows.append(r)
    cov = pd.DataFrame(rows)
    cov.to_csv(out_dir / "archive_coverage.csv", index=False, encoding="utf-8-sig")

    # errors
    errs = []
    for r in con.execute("SELECT batch_id, query_url, http_status, attempts, error, queried_at FROM cdx_batches WHERE status != 'done'"):
        errs.append({"request_type": "cdx_batch", "target": r[0], "url": r[1], "http_status": r[2], "attempts": r[3],
                     "error": r[4], "when": r[5], "interpretation": "request failed - NOT evidence of zero captures; retried on next run"})
    for r in con.execute("SELECT task, kind, http_status, attempts, error, updated_at FROM discovery_log WHERE status != 'done'"):
        errs.append({"request_type": r[1], "target": r[0], "url": "", "http_status": r[2], "attempts": r[3],
                     "error": r[4], "when": r[5], "interpretation": "listing request failed - day not counted as empty"})
    for r in con.execute("""SELECT s.canonical_url, f.fetch_url, f.http_status, s.n_attempts, f.error, f.fetched_at, f.via
                            FROM fetch_state s JOIN fetches f ON f.fetch_id = s.last_fetch_id WHERE s.status = 'failed'"""):
        definitive = r[2] in (404, 410)
        errs.append({"request_type": f"article_fetch_{r[6]}", "target": r[0], "url": r[1], "http_status": r[2],
                     "attempts": r[3], "error": r[4], "when": r[5],
                     "interpretation": "page no longer exists at source (definitive)" if definitive else "transient - retried on next run"})
    pd.DataFrame(errs, columns=["request_type", "target", "url", "http_status", "attempts", "error", "when", "interpretation"]) \
        .to_csv(out_dir / "archive_errors.csv", index=False, encoding="utf-8-sig")
    return {"cdx_article_urls": len(au), "cdx_article_keys": int(au.article_key.nunique()), "months": len(cov),
            "dates": len(md), "dates_not_complete": int((md.status != "collected_complete").sum()), "errors": len(errs),
            "status_counts": md.status.value_counts().to_dict()}
