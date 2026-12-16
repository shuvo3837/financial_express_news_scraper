"""Step 12: URL structure and timestamp validation across hosts and eras.

Produces reports/step12/url_era_validation.csv with, per test URL: host, URL
generation, HTTP status, redirect destination, extracted publication date/time,
timestamp source, extraction status and failure reason. Raw responses are kept
under data/raw/html/validation/.
"""

from __future__ import annotations

import csv
from pathlib import Path

from .collect import store_raw
from .extract import extract_article
from .httpclient import PoliteClient
from .urls import parse_url, wayback_url

T = "today.thefinancialexpress.com.bd"
KNOWN = [  # (label, url, expected publication date or "")
    ("known_2014_print_slug_only", f"https://{T}/print/speaker-nominates-panel-of-chairmen", "2014-01-29"),
    ("known_2016_section_slug_only", f"https://{T}/stock-corporate/stocks-edge-higher-for-2nd-straight-week-of-2016", "2016-01-16"),
    ("known_2016_print_slug_only", f"https://{T}/print/stocks-edge-higher-for-2nd-straight-week-of-2016", "2016-01-16"),
    ("known_2017_print_epoch", f"https://{T}/print/turkish-pm-seeks-global-support-for-rohingyas-1513791059", "2017-12-21"),
    ("variant_http_port80", f"http://{T}:80/print/turkish-pm-seeks-global-support-for-rohingyas-1513791059", "2017-12-21"),
    ("variant_public_print", f"https://{T}/public/print/turkish-pm-seeks-global-support-for-rohingyas-1513791059", "2017-12-21"),
    ("variant_www_today", f"https://www.{T}/print/turkish-pm-seeks-global-support-for-rohingyas-1513791059", "2017-12-21"),
    ("known_2018_public_print", f"https://{T}/public/print/dse-submits-revised-proposal-to-bsec-1525111129", ""),
    ("known_2019_public_section", f"https://{T}/public/trade-market/local-car-manufacturing-to-get-fiscal-support-1555611652", ""),
    ("known_2022_section_epoch", f"https://{T}/stock-corporate/ten-most-traded-cos-account-for-40pc-of-dse-turnover-1669391390", "2022-11-26"),
    ("known_2022_section_trailing_query", f"https://{T}/stock-corporate/ten-most-traded-cos-account-for-40pc-of-dse-turnover-1669391390/?date=26-11-2022", "2022-11-26"),
    ("known_2024_section_epoch", f"https://{T}/stock-corporate/seeds-sown-in-2024-are-expected-to-bear-fruit-in-2025-1735581777", "2024-12-31"),
    ("host_online_root", "https://thefinancialexpress.com.bd/", ""),
    ("host_online_www", "https://www.thefinancialexpress.com.bd/", ""),
    ("host_online_http", "http://thefinancialexpress.com.bd/", ""),
    ("host_today_http_root", f"http://{T}/", ""),
    ("online_article_2026", "https://thefinancialexpress.com.bd/stock/bsec-tightens-block-trade-rules-halves-circuit-breaker-range", "2026-12-09"),
    ("legacy_live_article_2013", "http://www.thefinancialexpress-bd.com/2013/11/06/2482", "2013-11-06"),
    ("legacy_live_root", "http://www.thefinancialexpress-bd.com/", ""),
]
WAYBACK = [
    ("legacy_wayback_2013_views", "http://www.thefinancialexpress-bd.com/2013/11/06/2482", "20151023001505", "2013-11-06"),
]
COLS = ["label", "test_url", "host", "host_key", "url_generation", "url_epoch", "url_epoch_dhaka", "fetch_via",
        "http_status", "attempts", "redirect_destination", "redirected_to_different_path", "layout",
        "headline", "publication_date", "expected_publication_date", "date_matches_expected",
        "publication_time", "date_source", "time_source", "date_raw", "epoch_minus_pubdate_hours",
        "archive_capture_datetime", "extraction_status", "failure_reason", "raw_path"]


def _row(label, url, fetch_url, via, res, expected, capture_ts, client_cls=None):
    info = parse_url(url)
    row = {c: "" for c in COLS}
    row.update({"label": label, "test_url": url, "host": info.host_raw, "host_key": info.host_key,
                "url_generation": info.url_family, "url_epoch": info.url_epoch or "", "fetch_via": via,
                "http_status": res.status, "attempts": res.attempts, "redirect_destination": res.final_url,
                "expected_publication_date": expected})
    from .urls import epoch_to_iso
    row["url_epoch_dhaka"] = epoch_to_iso(info.url_epoch)[1]
    final = parse_url(res.final_url) if res.final_url else None
    row["redirected_to_different_path"] = bool(final and final.path.rstrip("/") != parse_url(fetch_url if via == "live" else url).path.rstrip("/")
                                               and via == "live")
    if not res.ok:
        row["failure_reason"] = res.error
        return row
    raw, _ = store_raw("validation_" + info.host_key, fetch_url, res.content)
    row["raw_path"] = str(raw)
    rec = extract_article(res.text, info, res.status, capture_ts, res.final_url)
    for k in ("layout", "headline", "publication_date", "publication_time", "date_source", "time_source", "date_raw",
              "archive_capture_datetime", "extraction_status"):
        row[k] = rec[k]
    row["failure_reason"] = rec["extraction_error"]
    if expected:
        row["date_matches_expected"] = rec["publication_date"] == expected
    if rec["publication_date"] and info.url_epoch:
        from datetime import datetime
        mid = datetime.fromisoformat(rec["publication_date"] + "T00:00:00+06:00").timestamp()
        row["epoch_minus_pubdate_hours"] = round((info.url_epoch - mid) / 3600, 2)
    if label.startswith("host_") or label == "legacy_live_root":
        row["extraction_status"] = "n/a (host/root test)"
        row["failure_reason"] = ""
    if label == "legacy_live_article_2013" and row["redirected_to_different_path"]:
        row["failure_reason"] = "legacy domain redirects article URLs to the online homepage: article not served live"
    return row


def run(out_csv: Path) -> dict:
    live, wb = PoliteClient("live_site_delay_seconds"), PoliteClient("wayback_delay_seconds")
    rows = []
    for label, url, expected in KNOWN:
        res = live.get(url)
        rows.append(_row(label, url, url, "live", res, expected, ""))
    for label, url, ts, expected in WAYBACK:
        fu = wayback_url(url, ts)
        res = wb.get(fu, check_robots=False)
        rows.append(_row(label, url, fu, "wayback", res, expected, ts))
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    with open(out_csv, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=COLS); w.writeheader(); w.writerows(rows)
    checked = [r for r in rows if r["expected_publication_date"] and r["publication_date"]]
    return {"tests": len(rows), "http_ok": sum(1 for r in rows if r["http_status"] == 200),
            "dates_checked": len(checked), "dates_matching": sum(1 for r in checked if r["date_matches_expected"] is True)}
