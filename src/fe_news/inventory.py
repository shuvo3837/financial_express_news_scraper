"""Register discovered URLs (from any source) into the registry and export the
normalized URL inventory. The original URL string is always preserved in
url_sightings; canonicalisation never overwrites it."""

from __future__ import annotations

import csv
import logging
import sqlite3
from pathlib import Path

from . import project_path, settings
from .prefilter import priority_for, slug_tier
from .registry import URL_COLS, add_sighting, now, upsert_url
from .urls import parse_url

log = logging.getLogger("fe_news.inventory")


def register_url(con: sqlite3.Connection, original_url: str, source: str, source_detail: str = "",
                 capture_timestamp: str = "", statuscode: str = "", mimetype: str = "", digest: str = "",
                 listing_date: str | None = None, listing_section: str | None = None,
                 listing_headline: str | None = None) -> dict | None:
    info = parse_url(original_url)
    if not info.canonical_url:
        return None
    add_sighting(con, original_url, info.canonical_url, source, source_detail, capture_timestamp,
                 statuscode, mimetype, digest)
    if info.url_family in ("asset", "external", "epaper", "root", "utility", "archive", "listing", "legacy_day_index"):
        # recorded as a sighting only; not part of the article URL inventory
        return info.as_dict()
    tier = slug_tier(info.slug) if info.is_article_candidate else None
    section = listing_section or info.url_section
    row = {c: None for c in URL_COLS}
    row.update({
        "canonical_url": info.canonical_url, "article_key": info.article_key, "host_key": info.host_key,
        "host": info.host, "url_family": info.url_family, "url_section": info.url_section, "slug": info.slug,
        "url_epoch": info.url_epoch, "legacy_date": info.legacy_date or None, "legacy_id": info.legacy_id or None,
        "is_article_candidate": int(info.is_article_candidate), "candidate_reason": info.candidate_reason,
        "slug_tier": tier, "priority": priority_for(tier, section) if tier is not None else 9,
        "listing_date": listing_date, "listing_section": listing_section, "listing_headline": listing_headline,
        "best_capture_timestamp": capture_timestamp or None,
        "best_capture_status": statuscode or None,
        "best_capture_original": original_url if capture_timestamp else None,
        "first_source": source, "first_seen_at": now(),
    })
    upsert_url(con, row)
    return row


def import_legacy_cdx_csv(con: sqlite3.Connection, path: Path | None = None, batch: int = 5000) -> dict:
    """Import the pre-existing project CDX inventory (read-only; file never modified)."""
    path = path or project_path(settings()["paths"]["legacy_cdx_inventory"])
    n = n_reg = 0
    with open(path, encoding="utf-8-sig", newline="") as fh:
        for row in csv.DictReader(fh):
            n += 1
            r = register_url(con, row["original"], "cdx_inventory_2012_2026_csv", f"capture_year={row['capture_year']}",
                             row["capture_timestamp"], row["statuscode"], row["mimetype"])
            if r and r.get("canonical_url") and r.get("article_key") is not None:
                n_reg += 1
            if n % batch == 0:
                con.commit()
    con.commit()
    return {"rows_read": n, "rows_registered_as_url_inventory": n_reg}


def export_inventory(con: sqlite3.Connection, out_dir: Path | None = None) -> dict:
    out_dir = out_dir or project_path(settings()["paths"]["normalized_urls"])
    out_dir.mkdir(parents=True, exist_ok=True)
    counts = {}
    for name, sql in (("normalized_url_inventory.csv", f"SELECT {','.join(URL_COLS)} FROM urls ORDER BY host_key, canonical_url"),
                      ("url_sightings.csv", "SELECT * FROM url_sightings ORDER BY canonical_url, source")):
        cur = con.execute(sql)
        cols = [d[0] for d in cur.description]
        n = 0
        with open(out_dir / name, "w", newline="", encoding="utf-8-sig") as fh:
            w = csv.writer(fh)
            w.writerow(cols)
            for r in cur:
                w.writerow(list(r))
                n += 1
        counts[name] = n
    return counts


def reparse_families(con: sqlite3.Connection, families: tuple[str, ...]) -> dict:
    """Re-run URL parsing for sightings whose registered URL is in `families`
    (used after a parser fix, e.g. the 2007-2013 legacy PHP generation).

    Raw CDX files and sighting provenance are unchanged; only the derived
    canonical_url link and the urls index are rebuilt. URL rows left with no
    sighting are removed from the derived index (they are reproducible).
    """
    ph = ",".join("?" * len(families))
    olds = {r[0] for r in con.execute(f"SELECT canonical_url FROM urls WHERE url_family IN ({ph})", families)}
    moved, fam = 0, {}
    sightings = con.execute(f"""SELECT rowid, original_url, canonical_url, source, source_detail, capture_timestamp,
                                       statuscode, mimetype, digest FROM url_sightings
                                WHERE canonical_url IN (SELECT canonical_url FROM urls WHERE url_family IN ({ph}))""",
                            families).fetchall()
    for s in sightings:
        info = parse_url(s["original_url"])
        if not info.canonical_url or info.url_family in families:
            continue
        con.execute("UPDATE OR IGNORE url_sightings SET canonical_url=? WHERE rowid=?", (info.canonical_url, s["rowid"]))
        fam[info.url_family] = fam.get(info.url_family, 0) + 1
        if info.url_family in ("asset", "external", "epaper", "root", "utility", "archive", "listing", "legacy_day_index"):
            moved += 1
            continue
        tier = slug_tier(info.slug) if info.is_article_candidate else None
        row = {c: None for c in URL_COLS}
        row.update({
            "canonical_url": info.canonical_url, "article_key": info.article_key, "host_key": info.host_key,
            "host": info.host, "url_family": info.url_family, "url_section": info.url_section, "slug": info.slug,
            "url_epoch": info.url_epoch, "legacy_date": info.legacy_date or None, "legacy_id": info.legacy_id or None,
            "is_article_candidate": int(info.is_article_candidate), "candidate_reason": info.candidate_reason,
            "slug_tier": tier, "priority": priority_for(tier, info.url_section) if tier is not None else 9,
            "best_capture_timestamp": s["capture_timestamp"] or None, "best_capture_status": s["statuscode"] or None,
            "best_capture_original": s["original_url"] if s["capture_timestamp"] else None,
            "first_source": s["source"], "first_seen_at": now(),
        })
        upsert_url(con, row)
        # first valid date wins; fill if the first sighting had none
        if info.legacy_date:
            con.execute("UPDATE urls SET legacy_date=? WHERE canonical_url=? AND legacy_date IS NULL",
                        (info.legacy_date, info.canonical_url))
        moved += 1
    removed = 0
    for cu in olds:
        if not con.execute("SELECT 1 FROM url_sightings WHERE canonical_url=? LIMIT 1", (cu,)).fetchone():
            con.execute("DELETE FROM urls WHERE canonical_url=?", (cu,))
            removed += 1
    con.commit()
    return {"sightings_checked": len(sightings), "sightings_relinked": moved, "new_families": fam,
            "orphan_index_rows_removed": removed}
