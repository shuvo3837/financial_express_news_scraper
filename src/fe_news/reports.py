"""Coverage and quality reporting (Steps 13 and 16).

Every count states its evidence type. In particular:
  capture_year        = Wayback snapshot year (NOT publication year)
  fe_listing_date     = edition date from FE's own archive/section listing
  legacy_path_date    = edition date embedded in legacy /YYYY/MM/DD/<id> URLs
  url_epoch_estimate  = URL epoch shifted to edition date (estimate, validated
                        against page dates in Step 12)
  page_date           = publication date extracted from the fetched article page
"""

from __future__ import annotations

import csv
import json
import sqlite3
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

csv.field_size_limit(min(sys.maxsize, 2**31 - 1))


def _w(path: Path, rows: list[dict], cols: list[str] | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    cols = cols or (list(rows[0].keys()) if rows else ["empty"])
    with open(path, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def edition_year(r: sqlite3.Row, offset_hours: float) -> tuple[str, str]:
    if r["listing_date"]:
        return r["listing_date"][:4], "fe_listing_date"
    if r["legacy_date"]:
        return r["legacy_date"][:4], "legacy_path_date"
    if r["url_epoch"]:
        d = datetime.fromtimestamp(r["url_epoch"], tz=timezone.utc) + timedelta(hours=6 + offset_hours)
        return str(d.year), "url_epoch_estimate"
    return "unknown", "unknown"


def inventory_coverage(con: sqlite3.Connection, out_dir: Path, offset_hours: float) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    # 1. raw sightings by source / capture year (explicitly NOT publication year)
    cap = defaultdict(Counter)
    for src, ts, cnt in con.execute("""SELECT source, substr(capture_timestamp,1,4), COUNT(*) FROM url_sightings
                                       GROUP BY 1,2"""):
        cap[src][ts or "n/a"] += cnt
    rows = [{"source": s, "capture_year_NOT_publication_year": y, "sightings": n} for s, c in cap.items() for y, n in sorted(c.items())]
    _w(out_dir / "sightings_by_source_and_capture_year.csv", rows)

    # 2. article inventory by host x family x evidence-year
    inv = defaultdict(lambda: {"canonical_urls": 0, "article_keys": set(), "slug_tier1": 0, "slug_tier2": 0, "slug_tier3": 0,
                               "with_epoch": 0, "from_live_listing": 0, "from_cdx": 0})
    sources = defaultdict(set)
    for cu, src in con.execute("SELECT canonical_url, source FROM url_sightings"):
        sources[cu].add(src)
    for r in con.execute("SELECT * FROM urls WHERE is_article_candidate=1"):
        y, ev = edition_year(r, offset_hours)
        k = (r["host_key"], y, ev)
        d = inv[k]
        d["canonical_urls"] += 1
        d["article_keys"].add(r["article_key"])
        if r["slug_tier"] in (1, 2, 3):
            d[f"slug_tier{r['slug_tier']}"] += 1
        d["with_epoch"] += r["url_epoch"] is not None
        s = sources.get(r["canonical_url"], set())
        d["from_live_listing"] += bool(s & {"live_archive", "dated_section_listing"})
        d["from_cdx"] += bool(s & {"wayback_cdx", "cdx_inventory_2012_2026_csv"})
    rows = []
    for (h, y, ev), d in sorted(inv.items()):
        rows.append({"host_key": h, "edition_year_estimate": y, "year_evidence": ev, "canonical_urls": d["canonical_urls"],
                     "unique_article_keys": len(d["article_keys"]), "slug_tier1_company": d["slug_tier1"],
                     "slug_tier2_financial": d["slug_tier2"], "slug_tier3_other": d["slug_tier3"],
                     "with_url_epoch": d["with_epoch"], "seen_in_live_listing": d["from_live_listing"],
                     "seen_in_cdx": d["from_cdx"]})
    _w(out_dir / "url_inventory_by_host_and_edition_year.csv", rows)

    # 3. live-listing density on sampled days + CDX capture rate for those days
    day_keys = defaultdict(set)
    for r in con.execute("""SELECT u.article_key, u.listing_date FROM urls u WHERE u.listing_date IS NOT NULL"""):
        day_keys[r["listing_date"]].add(r["article_key"])
    cdx_keys = {r[0] for r in con.execute("""SELECT DISTINCT u.article_key FROM urls u JOIN url_sightings s
                    ON s.canonical_url=u.canonical_url WHERE s.source IN ('wayback_cdx','cdx_inventory_2012_2026_csv')""")}
    tasks = {r["task"]: r for r in con.execute("SELECT * FROM discovery_log WHERE kind='live_archive'")}
    per_year = defaultdict(lambda: {"days_sampled": 0, "days_ok": 0, "days_empty": 0, "days_failed": 0,
                                    "articles_listed": 0, "articles_in_cdx": 0, "sections": Counter()})
    for task, t in tasks.items():
        day = task.split(":", 1)[1]
        y = day[:4]
        p = per_year[y]
        p["days_sampled"] += 1
        if t["status"] != "done":
            p["days_failed"] += 1
            continue
        keys = day_keys.get(day, set())
        if not keys:
            p["days_empty"] += 1
            continue
        p["days_ok"] += 1
        p["articles_listed"] += len(keys)
        p["articles_in_cdx"] += len(keys & cdx_keys)
    for r in con.execute("SELECT listing_date, listing_section FROM urls WHERE listing_date IS NOT NULL"):
        per_year[r[0][:4]]["sections"][r[1]] += 1
    rows = []
    for y, p in sorted(per_year.items()):
        rows.append({"year": y, "days_sampled": p["days_sampled"], "days_with_articles": p["days_ok"],
                     "days_empty_archive": p["days_empty"], "days_failed": p["days_failed"],
                     "mean_articles_per_listed_day": round(p["articles_listed"] / p["days_ok"], 1) if p["days_ok"] else "",
                     "share_of_listed_articles_also_in_cdx": round(p["articles_in_cdx"] / p["articles_listed"], 3) if p["articles_listed"] else "",
                     "has_stock_corporate_section": p["sections"].get("stock-corporate", 0) > 0,
                     "has_trade_market_section": p["sections"].get("trade-market", 0) > 0,
                     "top_sections": "; ".join(f"{k}:{v}" for k, v in p["sections"].most_common(8))})
    _w(out_dir / "live_archive_density_and_cdx_capture_rate.csv", rows)

    # 4. CDX batch status
    b = defaultdict(Counter)
    for r in con.execute("SELECT host, substr(period,1,4) y, status, rows FROM cdx_batches"):
        b[(r["host"], r["y"])][r["status"]] += 1
        b[(r["host"], r["y"])]["rows"] += r["rows"] or 0
    _w(out_dir / "cdx_batches_by_host_year.csv",
       [{"host": h, "year": y, "batches_done": c["done"], "batches_failed": c["failed"], "rows": c["rows"]} for (h, y), c in sorted(b.items())])
    return {"inventory_rows": len(inv), "years_with_live_sample": len(per_year)}


def article_quality(articles_csv: Path, out_dir: Path, dedup_csv: Path | None = None) -> dict:
    """Per publication year x host QA for extracted articles (Step 14 / 16)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    canon = {}
    if dedup_csv and dedup_csv.exists():
        with open(dedup_csv, encoding="utf-8-sig") as fh:
            for r in csv.DictReader(fh):
                canon[r["article_id"]] = r["is_canonical_record"] == "True"
    agg = defaultdict(lambda: Counter())
    lengths = defaultdict(list)
    sections = defaultdict(Counter)
    total = Counter()
    with open(articles_csv, encoding="utf-8-sig") as fh:
        for r in csv.DictReader(fh):
            y = (r["publication_date"] or "unknown")[:4]
            for key in ((y, r["host_key"]), (y, "ALL"), ("ALL", r["host_key"]), ("ALL", "ALL")):
                a = agg[key]
                a["records"] += 1
                a[f"extraction_{r['extraction_status'] or 'failed'}"] += 1
                a["has_publication_date"] += bool(r["publication_date"])
                a["has_publication_time"] += bool(r["publication_time"])
                a["body_ge_120_chars"] += int(r["article_text_length"] or 0) >= 120
                a["has_author"] += bool(r["author"])
                a["relevant"] += r["financial_relevance"] == "relevant"
                a["uncertain"] += r["financial_relevance"] == "uncertain"
                a["company_tagged"] += bool(r["company_tags"])
                a["sector_tagged"] += bool(r["sector_tags"])
                a["market_wide"] += r["market_wide"] == "True"
                a["needs_review"] += r["review_status"] == "needs_review"
                if canon:
                    a["unique_after_dedup"] += canon.get(r["article_id"], True)
            lengths[y].append(int(r["article_text_length"] or 0))
            sections[y][r["source_section"] or "unknown"] += 1
            total["rows"] += 1
    rows = []
    for (y, h), a in sorted(agg.items()):
        n = a["records"]
        ls = sorted(lengths[y]) if h == "ALL" and y != "ALL" else []
        rows.append({"publication_year": y, "host_key": h, **{k: a[k] for k in sorted(a)},
                     "date_success_rate": round(a["has_publication_date"] / n, 3),
                     "body_success_rate": round(a["body_ge_120_chars"] / n, 3),
                     "extraction_ok_rate": round(a["extraction_ok"] / n, 3),
                     "body_len_median": ls[len(ls) // 2] if ls else "",
                     "body_len_p10": ls[len(ls) // 10] if ls else "", "body_len_p90": ls[(9 * len(ls)) // 10] if ls else ""})
    cols = sorted({k for r in rows for k in r}, key=lambda c: (c not in ("publication_year", "host_key"), c))
    _w(out_dir / "yearly_coverage_by_host.csv", rows, cols)
    _w(out_dir / "section_distribution_by_year.csv",
       [{"publication_year": y, "section": s, "records": n} for y, c in sorted(sections.items()) for s, n in c.most_common()])
    return {"rows": total["rows"]}
