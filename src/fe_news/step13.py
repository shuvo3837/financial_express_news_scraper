"""Step 13 deliverables: consolidated CDX inventory, host / year coverage audit,
failed-request log and live-archive discovery export.

Year semantics are always explicit:
  capture_year       Wayback snapshot year. NEVER used as publication year.
  edition_year       year from the best non-page evidence (FE listing date >
                     legacy path date > URL-epoch estimate), labelled per row.
  publication_year   year of the publication_date extracted from the fetched
                     article page (only for articles already fetched).
"""

from __future__ import annotations

import csv
import gzip
import json
import sqlite3
import sys
from collections import Counter, defaultdict
from pathlib import Path

from .reports import _w, edition_year

csv.field_size_limit(min(sys.maxsize, 2**31 - 1))

CDX_SOURCES = ("wayback_cdx", "cdx_inventory_2012_2026_csv")
LIVE_SOURCES = ("live_archive", "dated_section_listing")
# Coverage gate (documented in coverage_decision.md). It judges whether a SOURCE
# can supply the year's business news, not how much has been inventoried so far
# (the inventory of slug-only 2012-2016 URLs grows with full discovery).
MIN_LIVE_DAYS_OK_SHARE = 0.75     # share of sampled live-archive days returning articles
MIN_BUSINESS_SECTIONS = 1         # stock-corporate or trade-market present in sampled listings
MIN_LISTING_RECALL = 0.80         # live listing recall vs CDX (only where measurable)
MIN_LEGACY_KEYS = 3000            # legacy Wayback article keys with an edition date in the year


def export_consolidated_cdx(con: sqlite3.Connection, out_csv: Path) -> dict:
    """One row per (original_url, capture_timestamp) CDX record, with provenance.

    Distinct captures are all kept; the export is deduplicated only on the
    (original_url, source, capture_timestamp) primary key of url_sightings.
    """
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    meta = {r["canonical_url"]: (r["host_key"], r["url_family"], r["article_key"], r["is_article_candidate"])
            for r in con.execute("SELECT canonical_url, host_key, url_family, article_key, is_article_candidate FROM urls")}
    n = 0
    with gzip.open(out_csv, "wt", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["original_url", "canonical_url", "host_key", "url_family", "article_key", "is_article_candidate",
                    "capture_timestamp", "capture_year_NOT_publication_year", "statuscode", "mimetype", "digest",
                    "source", "source_detail"])
        q = f"""SELECT original_url, canonical_url, capture_timestamp, statuscode, mimetype, digest, source, source_detail
                FROM url_sightings WHERE source IN ({','.join('?' * len(CDX_SOURCES))}) ORDER BY canonical_url, capture_timestamp"""
        for r in con.execute(q, CDX_SOURCES):
            m = meta.get(r["canonical_url"], ("", "", "", ""))
            w.writerow([r["original_url"], r["canonical_url"], m[0], m[1], m[2], m[3], r["capture_timestamp"],
                        (r["capture_timestamp"] or "")[:4], r["statuscode"], r["mimetype"], r["digest"],
                        r["source"], r["source_detail"]])
            n += 1
    return {"cdx_records": n, "path": str(out_csv)}


def _host_of_sightings(con):
    hk = {r[0]: r[1] for r in con.execute("SELECT canonical_url, host_key FROM urls")}
    return hk


def cdx_inventory_summary(con: sqlite3.Connection) -> list[dict]:
    """host_key x capture_year (capture year, explicitly not publication year)."""
    hk = _host_of_sightings(con)
    agg = defaultdict(lambda: {"captures": 0, "orig": set(), "canon": set(), "status": Counter(), "src": Counter()})
    q = f"SELECT original_url, canonical_url, capture_timestamp, statuscode, source FROM url_sightings WHERE source IN ({','.join('?' * len(CDX_SOURCES))})"
    for r in con.execute(q, CDX_SOURCES):
        h = hk.get(r["canonical_url"], "non_registered_family")
        a = agg[(h, (r["capture_timestamp"] or "")[:4] or "n/a")]
        a["captures"] += 1
        a["orig"].add(r["original_url"])
        a["canon"].add(r["canonical_url"])
        a["status"][(r["statuscode"] or "?")[:1] + "xx" if r["statuscode"] and r["statuscode"][0].isdigit() else "other"] += 1
        a["src"][r["source"]] += 1
    rows = []
    for (h, y), a in sorted(agg.items()):
        rows.append({"host_key": h, "capture_year_NOT_publication_year": y, "cdx_captures": a["captures"],
                     "unique_original_urls": len(a["orig"]), "unique_canonical_urls": len(a["canon"]),
                     "captures_per_canonical_url": round(a["captures"] / max(1, len(a["canon"])), 2),
                     "status_2xx": a["status"]["2xx"], "status_3xx": a["status"]["3xx"], "status_4xx": a["status"]["4xx"],
                     "status_5xx": a["status"]["5xx"], "status_other": a["status"]["other"],
                     "from_new_cdx_queries": a["src"]["wayback_cdx"], "from_legacy_csv": a["src"]["cdx_inventory_2012_2026_csv"]})
    return rows


def _page_dates(articles_csvs: list[Path]) -> dict:
    """canonical_url -> (publication_date, extraction_status) from any processed article CSV."""
    out = {}
    for p in articles_csvs:
        if not p.exists():
            continue
        with open(p, encoding="utf-8-sig") as fh:
            for r in csv.DictReader(fh):
                cu = r.get("canonical_url")
                if cu and (cu not in out or (r.get("publication_date") and not out[cu][0])):
                    out[cu] = (r.get("publication_date") or "", r.get("extraction_status") or "")
    return out


def listing_recall_vs_cdx(con: sqlite3.Connection, offset_hours: float) -> dict:
    """Per year: of the CDX-known today-host articles whose URL-epoch edition date is
    a sampled live-archive day, the share also found by live discovery."""
    from datetime import datetime, timedelta, timezone
    listed = defaultdict(set)
    for d, k in con.execute("SELECT listing_date, article_key FROM urls WHERE listing_date IS NOT NULL"):
        listed[d].add(k)
    cdx = defaultdict(set)
    q = f"""SELECT DISTINCT u.article_key, u.url_epoch FROM urls u JOIN url_sightings s ON s.canonical_url=u.canonical_url
            WHERE u.url_epoch IS NOT NULL AND u.is_article_candidate=1 AND s.source IN ({','.join('?' * len(CDX_SOURCES))})"""
    for k, e in con.execute(q, CDX_SOURCES):
        d = (datetime.fromtimestamp(e, tz=timezone.utc) + timedelta(hours=6 + offset_hours)).date().isoformat()
        if d in listed:
            cdx[d].add(k)
    out = defaultdict(lambda: [0, 0, 0])
    for d, keys in cdx.items():
        o = out[d[:4]]
        o[0] += 1; o[1] += len(keys); o[2] += len(keys & listed[d])
    return {y: {"days": a[0], "cdx_keys": a[1], "found": a[2], "recall": round(a[2] / a[1], 3) if a[1] else None}
            for y, a in out.items()}


def coverage_audit(con: sqlite3.Connection, offset_hours: float, articles_csvs: list[Path]) -> tuple[list[dict], list[dict]]:
    pages = _page_dates(articles_csvs)
    sources = defaultdict(set)
    for cu, src in con.execute("SELECT canonical_url, source FROM url_sightings"):
        sources[cu].add(src)
    fetch = {r[0]: r[1] for r in con.execute("SELECT canonical_url, status FROM fetch_state")}

    year = defaultdict(lambda: {"keys": set(), "canon": 0, "ev": Counter(), "live": 0, "cdx": 0, "pub_dates": 0,
                                "pub_date_year_match": 0, "fetch_ok": 0, "fetch_failed": 0, "hosts": Counter(),
                                "families": Counter()})
    host = defaultdict(lambda: {"canon": 0, "keys": set(), "epoch": 0, "legacy_date": 0, "listing": 0, "years": Counter(),
                                "fetch_ok": 0, "fetch_failed": 0, "pub_dates": 0, "families": Counter()})
    for r in con.execute("SELECT * FROM urls WHERE is_article_candidate=1"):
        cu = r["canonical_url"]
        pd_, st = pages.get(cu, ("", ""))
        y_ev, ev = edition_year(r, offset_hours)
        y = pd_[:4] if pd_ else y_ev
        ev = "page_publication_date" if pd_ else ev
        a = year[y]
        a["keys"].add(r["article_key"]); a["canon"] += 1; a["ev"][ev] += 1
        a["hosts"][r["host_key"]] += 1; a["families"][r["url_family"]] += 1
        s = sources.get(cu, set())
        a["live"] += bool(s & set(LIVE_SOURCES)); a["cdx"] += bool(s & set(CDX_SOURCES))
        if pd_:
            a["pub_dates"] += 1
            a["pub_date_year_match"] += (y_ev == pd_[:4])
        f = fetch.get(cu)
        a["fetch_ok"] += f == "done"; a["fetch_failed"] += f == "failed"
        h = host[r["host_key"]]
        h["canon"] += 1; h["keys"].add(r["article_key"]); h["epoch"] += r["url_epoch"] is not None
        h["legacy_date"] += bool(r["legacy_date"]); h["listing"] += bool(r["listing_date"]); h["years"][y] += 1
        h["fetch_ok"] += f == "done"; h["fetch_failed"] += f == "failed"; h["pub_dates"] += bool(pd_)
        h["families"][r["url_family"]] += 1

    # live archive sample per year
    live = defaultdict(lambda: Counter())
    listed_days = defaultdict(set)
    for d, k in con.execute("SELECT listing_date, article_key FROM urls WHERE listing_date IS NOT NULL"):
        listed_days[d].add(k)
    secs = defaultdict(Counter)
    for d, s in con.execute("SELECT listing_date, listing_section FROM urls WHERE listing_date IS NOT NULL"):
        secs[d[:4]][s] += 1
    for task, status in con.execute("SELECT task, status FROM discovery_log WHERE kind='live_archive'"):
        day = task.split(":", 1)[1]
        c = live[day[:4]]
        c["sampled"] += 1
        c["ok"] += status == "done" and bool(listed_days.get(day))
        c["failed"] += status != "done"
    # CDX batches per year (by queried period, which is a CAPTURE period)
    cdxb = defaultdict(Counter)
    for p, st in con.execute("SELECT period, status FROM cdx_batches"):
        cdxb[p[:4]][st] += 1

    recall = listing_recall_vs_cdx(con, offset_hours)
    legacy_keys = defaultdict(set)
    for d, k in con.execute("SELECT legacy_date, article_key FROM urls WHERE host_key='legacy' AND is_article_candidate=1 AND legacy_date IS NOT NULL"):
        legacy_keys[d[:4]].add(k)
    yrows = []
    for y in sorted(year):
        a, lv = year[y], live.get(y, Counter())
        keys = len(a["keys"])
        biz = sum(secs[y].get(s, 0) > 0 for s in ("stock-corporate", "trade-market"))
        ok_share = lv["ok"] / lv["sampled"] if lv["sampled"] else None
        rc = recall.get(y, {})
        live_ok = ok_share is not None and ok_share >= MIN_LIVE_DAYS_OK_SHARE
        live_biz = live_ok and biz >= MIN_BUSINESS_SECTIONS
        recall_ok = rc.get("recall") is None or rc["recall"] >= MIN_LISTING_RECALL
        legacy_ok = len(legacy_keys.get(y, ())) >= MIN_LEGACY_KEYS
        reasons = []
        if y == "unknown":
            status = "n/a"
        elif live_biz and recall_ok:
            status = "PASS" if rc.get("recall") is not None else "PASS_RECALL_UNMEASURED"
        elif live_biz:
            status = "PASS_WITH_LIMITATION"
            reasons.append(f"live listing recall vs CDX {rc['recall']:.0%} (< {MIN_LISTING_RECALL:.0%})")
        elif legacy_ok:
            status = "PASS_LEGACY_WAYBACK_ONLY"
            reasons.append("business news only via legacy-domain Wayback captures")
        else:
            status = "FAIL" if (ok_share is not None or y < "2012") else "NO_EVIDENCE"
            if ok_share is None:
                reasons.append("no live-archive sample")
            elif not live_ok:
                reasons.append(f"live archive days with articles {ok_share:.0%}")
            elif not live_biz:
                reasons.append("live archive has no stock-corporate/trade-market section")
            reasons.append(f"legacy Wayback article keys {len(legacy_keys.get(y, ()))} (< {MIN_LEGACY_KEYS})")
        if y < "2012" and y != "unknown":
            status, reasons = "OUT_OF_SCOPE", ["before the 2012 collection start"]
        yrows.append({
            "year": y, "year_basis": "page publication_date where fetched, else edition evidence (never capture year)",
            "coverage_gate": status, "gate_reasons": "; ".join(reasons),
            "inventoried_article_keys_so_far": keys, "canonical_article_urls": a["canon"],
            "duplicate_url_rate": round(1 - keys / a["canon"], 3) if a["canon"] else "",
            "evidence_page_date": a["ev"]["page_publication_date"], "evidence_fe_listing_date": a["ev"]["fe_listing_date"],
            "evidence_legacy_path_or_query_date": a["ev"]["legacy_path_date"], "evidence_url_epoch_estimate": a["ev"]["url_epoch_estimate"],
            "seen_in_live_listing": a["live"], "seen_in_cdx": a["cdx"],
            "legacy_wayback_article_keys": len(legacy_keys.get(y, ())),
            "fetched_ok": a["fetch_ok"], "fetch_failed": a["fetch_failed"],
            "page_publication_dates_available": a["pub_dates"],
            "page_year_matches_url_evidence": a["pub_date_year_match"],
            "live_days_sampled": lv["sampled"], "live_days_with_articles": lv["ok"], "live_days_failed": lv["failed"],
            "business_sections_in_listings": biz,
            "listing_recall_days": rc.get("days", ""), "listing_recall_cdx_keys": rc.get("cdx_keys", ""),
            "listing_recall_vs_cdx": rc.get("recall", ""),
            "cdx_batches_done_capture_year": cdxb[y]["done"], "cdx_batches_failed_capture_year": cdxb[y]["failed"],
            "hosts": "; ".join(f"{k}:{v}" for k, v in a["hosts"].most_common()),
            "url_families": "; ".join(f"{k}:{v}" for k, v in a["families"].most_common(6))})

    hrows = []
    for h in sorted(host):
        a = host[h]
        yrs = sorted(k for k in a["years"] if k != "unknown")
        hrows.append({"host_key": h, "canonical_article_urls": a["canon"], "unique_article_keys": len(a["keys"]),
                      "duplicate_url_rate": round(1 - len(a["keys"]) / a["canon"], 3) if a["canon"] else "",
                      "with_url_epoch": a["epoch"], "with_legacy_path_date": a["legacy_date"],
                      "with_fe_listing_date": a["listing"], "unknown_year": a["years"]["unknown"],
                      "first_year": yrs[0] if yrs else "", "last_year": yrs[-1] if yrs else "",
                      "fetched_ok": a["fetch_ok"], "fetch_failed": a["fetch_failed"],
                      "page_publication_dates_available": a["pub_dates"],
                      "url_families": "; ".join(f"{k}:{v}" for k, v in a["families"].most_common())})
    # CDX batch status per queried host (independent of url host_key)
    for hq, st, n, rows_ in con.execute("SELECT host, status, COUNT(*), SUM(rows) FROM cdx_batches GROUP BY 1,2"):
        hrows.append({"host_key": f"CDX_QUERY:{hq}", "url_families": f"batches_{st}={n}; rows={rows_ or 0}"})
    return yrows, hrows


def failed_requests(con: sqlite3.Connection) -> list[dict]:
    rows = []
    for r in con.execute("SELECT * FROM cdx_batches WHERE status!='done'"):
        rows.append({"request_type": "cdx_batch", "target": r["batch_id"], "url": r["query_url"], "http_status": r["http_status"],
                     "attempts": r["attempts"], "error": r["error"], "when": r["queried_at"],
                     "note": "failed query - NOT zero coverage; rerun `fe_pipeline.py cdx` to retry"})
    for r in con.execute("SELECT * FROM discovery_log WHERE status!='done'"):
        rows.append({"request_type": f"discovery:{r['kind']}", "target": r["task"], "url": "", "http_status": r["http_status"],
                     "attempts": r["attempts"], "error": r["error"], "when": r["updated_at"], "note": "rerun discover to retry"})
    for r in con.execute("""SELECT s.canonical_url, s.status, s.n_attempts, s.detail, s.updated_at, f.fetch_url, f.http_status, f.error
                            FROM fetch_state s LEFT JOIN fetches f ON f.fetch_id=s.last_fetch_id WHERE s.status!='done'"""):
        rows.append({"request_type": "article_fetch", "target": r["canonical_url"], "url": r["fetch_url"], "http_status": r["http_status"],
                     "attempts": r["n_attempts"], "error": r["error"] or r["detail"], "when": r["updated_at"], "note": r["status"]})
    return rows


def live_discovery_export(con: sqlite3.Connection) -> tuple[list[dict], list[dict]]:
    urls = []
    q = """SELECT u.listing_date, u.listing_section, u.canonical_url, u.host_key, u.article_key, u.url_family, u.url_epoch,
                  u.listing_headline, GROUP_CONCAT(DISTINCT s.source) srcs, MIN(s.original_url) orig
           FROM urls u JOIN url_sightings s ON s.canonical_url=u.canonical_url
           WHERE s.source IN ('live_archive','dated_section_listing') GROUP BY u.canonical_url ORDER BY u.listing_date, u.listing_section"""
    for r in con.execute(q):
        urls.append({"listing_date": r["listing_date"], "section": r["listing_section"], "original_url": r["orig"],
                     "canonical_url": r["canonical_url"], "host_key": r["host_key"], "article_key": r["article_key"],
                     "url_family": r["url_family"], "url_epoch": r["url_epoch"], "listing_headline": r["listing_headline"],
                     "discovery_sources": r["srcs"]})
    tasks = []
    for r in con.execute("SELECT * FROM discovery_log ORDER BY task"):
        det = r["detail"] or ""
        tasks.append({"task": r["task"], "kind": r["kind"], "status": r["status"], "http_status": r["http_status"],
                      "n_links": r["n_links"], "attempts": r["attempts"], "error": r["error"], "detail": det[:600],
                      "updated_at": r["updated_at"]})
    return urls, tasks


def run(con: sqlite3.Connection, out_dir: Path, offset_hours: float, articles_csvs: list[Path], cdx_export: Path) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    res = export_consolidated_cdx(con, cdx_export)
    summ = cdx_inventory_summary(con)
    _w(out_dir / "cdx_inventory_summary.csv", summ)
    yrows, hrows = coverage_audit(con, offset_hours, articles_csvs)
    _w(out_dir / "yearly_coverage_audit.csv", yrows)
    hcols = sorted({k for r in hrows for k in r}, key=lambda c: (c != "host_key", c))
    _w(out_dir / "host_coverage_audit.csv", hrows, hcols)
    fr = failed_requests(con)
    _w(out_dir / "failed_requests.csv", fr, ["request_type", "target", "url", "http_status", "attempts", "error", "when", "note"])
    lu, lt = live_discovery_export(con)
    _w(out_dir / "live_archive_discovery.csv", lu)
    _w(out_dir / "live_archive_discovery_tasks.csv", lt)
    return {**res, "summary_rows": len(summ), "years": {r["year"]: r["coverage_gate"] for r in yrows},
            "failed_requests": len(fr), "live_discovered_urls": len(lu), "discovery_tasks": len(lt)}
