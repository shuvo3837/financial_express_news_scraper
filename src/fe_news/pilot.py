"""Step 14 pilot selection (~100 articles + URL-variant equivalence set).

Strata: publication-year proxy x host x URL family x section. The year proxy for
selection is (in order) the FE listing date, the legacy path date, or the URL
epoch shifted to the edition date; CDX capture year is never used.
"""

from __future__ import annotations

import csv
import random
import sqlite3
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

from bs4 import BeautifulSoup

from .httpclient import PoliteClient
from .inventory import register_url
from .urls import ONLINE

PILOT_SCHEMA = """CREATE TABLE IF NOT EXISTS pilot (canonical_url TEXT, pilot_round TEXT, stratum TEXT,
                  year_proxy TEXT, year_proxy_source TEXT, PRIMARY KEY (canonical_url, pilot_round))"""
EDITION_OFFSET_HOURS = 6.0   # provisional; replaced by the Step 12 estimate (see reports/step12)


def year_proxy(r: sqlite3.Row) -> tuple[str, str]:
    if r["listing_date"]:
        return r["listing_date"][:4], "fe_listing_date"
    if r["legacy_date"]:
        return r["legacy_date"][:4], "legacy_url_date"
    if r["url_epoch"]:
        d = datetime.fromtimestamp(r["url_epoch"], tz=timezone.utc) + timedelta(hours=6 + EDITION_OFFSET_HOURS)
        return str(d.year), "url_epoch_estimate"
    return "unknown", "none"


def _round_robin(rows: list, key, n: int, rng: random.Random) -> list:
    groups = defaultdict(list)
    for r in rows:
        groups[key(r)].append(r)
    for g in groups.values():
        rng.shuffle(g)
    out, keys = [], sorted(groups)
    rng.shuffle(keys)
    while len(out) < n and any(groups.values()):
        for k in keys:
            if groups[k] and len(out) < n:
                out.append(groups[k].pop())
    return out


def register_online_homepage(con: sqlite3.Connection, n: int = 8) -> int:
    client = PoliteClient()
    res = client.get(f"https://{ONLINE}/")
    if not res.ok:
        return 0
    soup = BeautifulSoup(res.text, "html.parser")
    added = 0
    for a in soup.find_all("a", href=True):
        href = a["href"]
        if href.startswith("/") and href.count("/") == 2 and "-" in href and not href.startswith(("/category", "/_next", "/reporter")):
            if register_url(con, f"https://{ONLINE}{href}", "online_homepage_pilot", "homepage"):
                added += 1
        if added >= n:
            break
    con.commit()
    return added


def select(con: sqlite3.Connection, round_name: str = "pilot_r1", today_per_year: int = 5, n_legacy: int = 15,
           n_online: int = 12, n_variant_keys: int = 15, n_company_slug: int = 15, seed: int = 20261215) -> dict:
    con.execute(PILOT_SCHEMA)
    rng = random.Random(seed)
    rows = con.execute("SELECT * FROM urls WHERE is_article_candidate=1").fetchall()
    chosen: list[tuple[sqlite3.Row, str, str, str]] = []
    today = [r for r in rows if r["host_key"] == "today" and r["url_family"] != "today_deep_path"]
    by_year = defaultdict(list)
    for r in today:
        y, src = year_proxy(r)
        by_year[y].append(r)
    for y in sorted(by_year):
        if y == "unknown":
            continue
        pick = _round_robin(by_year[y], lambda r: (r["url_family"], r["listing_section"] or r["url_section"] or ""),
                            today_per_year, rng)
        for r in pick:
            chosen.append((r, f"today:{y}", *year_proxy(r)))
    # legacy domain: both the /YYYY/MM/DD/<id> and the PHP (more.php?news_id=) generations, 2011+ only
    legacy = [r for r in rows if r["host_key"] in ("legacy", "legacy_print")
              and r["url_family"] in ("legacy_article", "legacy_php_article")
              and r["best_capture_status"] == "200" and (r["legacy_date"] or "") >= "2011"]
    for r in _round_robin(legacy, lambda r: (r["url_family"], (r["legacy_date"] or "")[:4]), n_legacy, rng):
        chosen.append((r, f"legacy:{r['url_family']}", *year_proxy(r)))
    # company stratum: panel-company alias in the slug (slug_tier 1), spread over years
    comp = [r for r in today if r["slug_tier"] == 1 and year_proxy(r)[0] != "unknown"]
    for r in _round_robin(comp, lambda r: year_proxy(r)[0], n_company_slug, rng):
        chosen.append((r, "company_slug", *year_proxy(r)))
    online = [r for r in rows if r["host_key"] == "online"]
    for r in _round_robin(online, lambda r: (r["first_source"], (r["best_capture_timestamp"] or "")[:4]), n_online, rng):
        chosen.append((r, "online", *year_proxy(r)))
    # URL-variant equivalence set: keys with >= 2 variant families
    fam_by_key = defaultdict(list)
    for r in today:
        fam_by_key[r["article_key"]].append(r)
    multi = [v for v in fam_by_key.values() if len({x["url_family"] for x in v}) >= 2]
    multi_pub = [v for v in multi if any(x["url_family"] in ("today_public_print", "today_public_section") for x in v)]
    pick_keys = _round_robin(multi_pub, lambda v: year_proxy(v[0])[0], n_variant_keys // 2 + 1, rng) + \
        _round_robin([v for v in multi if v not in multi_pub], lambda v: year_proxy(v[0])[0], n_variant_keys // 2, rng)
    for v in pick_keys:
        for r in v:
            chosen.append((r, "variant_equivalence", *year_proxy(r)))
    seen = set()
    for r, stratum, y, src in chosen:
        if r["canonical_url"] in seen:
            continue
        seen.add(r["canonical_url"])
        con.execute("INSERT OR IGNORE INTO pilot VALUES (?,?,?,?,?)", (r["canonical_url"], round_name, stratum, y, src))
    con.commit()
    counts = defaultdict(int)
    for r in con.execute("SELECT stratum FROM pilot WHERE pilot_round=?", (round_name,)):
        counts[r[0].split(":")[0]] += 1
    return {"round": round_name, "selected_urls": len(seen), "by_stratum": dict(counts),
            "variant_keys": len(pick_keys)}


def export_pilot_urls(con: sqlite3.Connection, round_name: str, out_csv: Path) -> int:
    cur = con.execute("""SELECT p.pilot_round, p.stratum, p.year_proxy, p.year_proxy_source, u.* FROM pilot p
                         JOIN urls u ON u.canonical_url = p.canonical_url WHERE p.pilot_round=? ORDER BY p.stratum, u.canonical_url""",
                      (round_name,))
    cols = [d[0] for d in cur.description]
    rows = cur.fetchall()
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    with open(out_csv, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh); w.writerow(cols); w.writerows([list(r) for r in rows])
    return len(rows)
