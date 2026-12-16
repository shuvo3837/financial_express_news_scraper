"""Five-level de-duplication with a full mapping table. Nothing is deleted.

Level 1  exact canonical URL (same page fetched more than once)
Level 2  verified URL variants of one article (article_key: print / public/print /
         public/section / section; http/https, :80, www/root, trailing slash and
         query noise are already folded into canonical_url)
Level 3  identical folded headline + identical publication date across different
         article keys (e.g. legacy-domain ID URL vs today-host slug URL)
Level 4  normalised headline similarity >= 0.90 within +/-1 day
Level 5  article-body shingle similarity within +/-1 day

Merge rule: a candidate pair is MERGED only when body evidence agrees
(identical body hash, or 5-word-shingle Jaccard >= threshold). Headline
similarity alone never merges; pairs with similar headlines but different
bodies, or different dates, are recorded as review candidates and kept as
separate articles. Records without a usable body are never merged on
headline evidence (they are listed for review).
"""

from __future__ import annotations

import csv
import hashlib
import logging
import re
import sys
from collections import defaultdict
from datetime import date, timedelta
from difflib import SequenceMatcher
from pathlib import Path

from .textnorm import fold

log = logging.getLogger("fe_news.dedup")
csv.field_size_limit(min(sys.maxsize, 2**31 - 1))

BODY_MERGE = 0.80          # shingle Jaccard needed to merge across different URLs
VARIANT_BODY_MERGE = 0.70  # same article_key: lower bar (same slug on the same site)
HEADLINE_SIM = 0.90
L5_BODY_CANDIDATE = 0.60

FAMILY_PREF = {"today_section_article": 6, "today_special_issue": 6, "online_article": 5,
               "today_public_section": 4, "today_print": 3, "today_public_print": 2, "legacy_article": 1}


def shingles(text: str, k: int = 5) -> set[str]:
    words = fold(text).split()
    if len(words) < k:
        return {" ".join(words)} if words else set()
    return {hashlib.md5(" ".join(words[i:i + k]).encode()).hexdigest()[:12] for i in range(len(words) - k + 1)}


def jaccard(a: set, b: set) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


class UnionFind:
    def __init__(self):
        self.p = {}

    def find(self, x):
        self.p.setdefault(x, x)
        while self.p[x] != x:
            self.p[x] = self.p[self.p[x]]
            x = self.p[x]
        return x

    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.p[max(ra, rb)] = min(ra, rb)


def _quality(r: dict) -> tuple:
    return (r["extraction_status"] == "ok", bool(r.get("publication_date")), bool(r.get("publication_time")),
            r.get("section_source") in ("breadcrumb", "jsonld_articleSection", "title"),
            FAMILY_PREF.get(r.get("url_family", ""), 0), int(r.get("article_text_length") or 0), r["article_id"])


def _d(s: str) -> date | None:
    try:
        return date.fromisoformat(s[:10]) if s else None
    except ValueError:
        return None


def deduplicate(in_csv: Path, out_csv: Path, map_csv: Path, review_csv: Path) -> dict:
    rows = []
    with open(in_csv, encoding="utf-8-sig", newline="") as fh:
        for r in csv.DictReader(fh):
            rows.append(r)
    by_id = {r["article_id"]: r for r in rows}
    sh = {r["article_id"]: shingles(r.get("full_article_text", "")) for r in rows}
    uf = UnionFind()
    edges: dict[tuple[str, str], tuple[str, float, str]] = {}   # (a,b) -> (reason, score, decision)

    def consider(a: str, b: str, reason: str, score_hint: float | None, body_needed: float):
        if a == b:
            return
        key = tuple(sorted((a, b)))
        if key in edges and edges[key][2] == "merge":
            return
        ra, rb = by_id[a], by_id[b]
        same_hash = ra.get("body_sha1") and ra.get("body_sha1") == rb.get("body_sha1")
        sim = 1.0 if same_hash else jaccard(sh[a], sh[b])
        da, db = _d(ra.get("publication_date", "")), _d(rb.get("publication_date", ""))
        date_conflict = da and db and abs((da - db).days) > 1
        if not sh[a] or not sh[b]:
            decision = "review"
            reason += ":no_body_evidence"
        elif date_conflict and not same_hash:
            decision = "keep_separate"
            reason += ":publication_dates_differ"
        elif sim >= body_needed:
            decision = "merge"
        else:
            hint = score_hint or 0
            needs_look = (reason.startswith(("L2", "L3")) or (reason.startswith("L4") and hint >= 0.95)
                          or (reason.startswith("L5") and sim >= 0.70))
            decision = "review" if needs_look else "keep_separate"
        edges[key] = (reason, round(score_hint if score_hint is not None and decision != "merge" else sim, 4), decision)
        if decision == "merge":
            uf.union(a, b)

    # L1 + L2
    by_canon, by_key = defaultdict(list), defaultdict(list)
    for r in rows:
        by_canon[r["canonical_url"]].append(r["article_id"])
        by_key[r.get("article_key") or r["canonical_url"]].append(r["article_id"])
    for ids in by_canon.values():
        for x in ids[1:]:
            uf.union(ids[0], x)
            edges[tuple(sorted((ids[0], x)))] = ("L1_exact_canonical_url", 1.0, "merge")
    for ids in by_key.values():
        for i in range(len(ids)):
            for j in range(i + 1, len(ids)):
                if by_id[ids[i]]["canonical_url"] != by_id[ids[j]]["canonical_url"]:
                    consider(ids[i], ids[j], "L2_url_variant_same_article_key", None, VARIANT_BODY_MERGE)

    # date blocks for L3-L5
    by_date = defaultdict(list)
    for r in rows:
        d = _d(r.get("publication_date", ""))
        if d:
            by_date[d].append(r["article_id"])
    folded = {r["article_id"]: fold(r.get("headline", "")) for r in rows}
    for d, ids in by_date.items():
        same_day_ids = set(ids)
        neighbours = ids + by_date.get(d + timedelta(days=1), [])
        for a in ids:
            for b in neighbours:
                if b <= a and b in same_day_ids:
                    continue
                if by_id[a].get("article_key") == by_id[b].get("article_key"):
                    continue
                ha, hb = folded[a], folded[b]
                same_day = by_id[a].get("publication_date") == by_id[b].get("publication_date")
                if ha and ha == hb and same_day and len(ha) > 3:
                    consider(a, b, "L3_same_headline_same_date", 1.0, BODY_MERGE)
                    continue
                if ha and hb and abs(len(ha) - len(hb)) < 0.3 * max(len(ha), len(hb)):
                    hs = SequenceMatcher(None, ha, hb).ratio()
                    if hs >= HEADLINE_SIM:
                        consider(a, b, "L4_similar_headline", hs, BODY_MERGE)
                        continue
                if sh[a] and sh[b]:
                    js = jaccard(sh[a], sh[b])
                    if js >= L5_BODY_CANDIDATE:
                        consider(a, b, "L5_similar_body", js, BODY_MERGE)

    groups = defaultdict(list)
    for r in rows:
        groups[uf.find(r["article_id"])].append(r["article_id"])
    canonical_of, group_of = {}, {}
    for root, ids in groups.items():
        best = max(ids, key=lambda x: _quality(by_id[x]))
        gid = "dg_" + hashlib.sha1("|".join(sorted(ids)).encode()).hexdigest()[:12] if len(ids) > 1 else ""
        for x in ids:
            canonical_of[x], group_of[x] = best, gid

    reasons = defaultdict(list)
    for (a, b), (reason, score, decision) in edges.items():
        reasons[a].append((reason, score, decision, b))
        reasons[b].append((reason, score, decision, a))

    map_cols = ["article_id", "duplicate_group_id", "canonical_record_id", "duplicate_reason", "similarity_score",
                "merge_decision", "review_status", "related_article_id", "canonical_url", "headline", "publication_date"]
    n_merged = n_review = 0
    with open(map_csv, "w", newline="", encoding="utf-8-sig") as fm, open(review_csv, "w", newline="", encoding="utf-8-sig") as fr:
        wm, wr = csv.DictWriter(fm, fieldnames=map_cols), csv.DictWriter(fr, fieldnames=map_cols)
        wm.writeheader(); wr.writeheader()
        for r in rows:
            aid = r["article_id"]
            canon = canonical_of[aid]
            merged = [x for x in reasons[aid] if x[2] == "merge"]
            review = [x for x in reasons[aid] if x[2] == "review"]
            if aid != canon:
                best = max(merged, key=lambda x: x[1]) if merged else ("transitive_group_member", 0.0, "merge", canon)
                decision, rs = "merged_duplicate", "auto_merged"
                reason, score, rel = best[0], best[1], best[3]
                n_merged += 1
            elif group_of[aid]:
                decision, rs, reason, score, rel = "canonical", "auto_merged", "group_canonical_record", "", ""
            else:
                decision, rs, reason, score, rel = "unique", "auto", "", "", ""
            if review:
                rs = "needs_review"
                n_review += 1
            row = {"article_id": aid, "duplicate_group_id": group_of[aid], "canonical_record_id": canon,
                   "duplicate_reason": reason, "similarity_score": score, "merge_decision": decision,
                   "review_status": rs, "related_article_id": rel, "canonical_url": r["canonical_url"],
                   "headline": r.get("headline", ""), "publication_date": r.get("publication_date", "")}
            wm.writerow(row)
            for (rreason, rscore, _, other) in review:
                if aid < other:
                    wr.writerow({**row, "duplicate_reason": rreason, "similarity_score": rscore,
                                 "merge_decision": "review_candidate", "review_status": "needs_review",
                                 "related_article_id": other})

    fields = list(rows[0].keys()) + ["duplicate_group_id", "canonical_record_id", "n_records_in_group", "is_canonical_record"] if rows else []
    gsize = {g: len(v) for g, v in groups.items()}
    with open(out_csv, "w", newline="", encoding="utf-8-sig") as fo:
        w = csv.DictWriter(fo, fieldnames=fields)
        w.writeheader()
        for r in rows:
            aid = r["article_id"]
            w.writerow({**r, "duplicate_group_id": group_of[aid], "canonical_record_id": canonical_of[aid],
                        "n_records_in_group": gsize[uf.find(aid)], "is_canonical_record": aid == canonical_of[aid]})
    edge_counts = defaultdict(int)
    for reason, _, decision in edges.values():
        edge_counts[f"{reason.split(':')[0]}|{decision}"] += 1
    return {"input_records": len(rows), "duplicate_groups": sum(1 for v in groups.values() if len(v) > 1),
            "merged_duplicates": n_merged, "unique_articles": len(groups),
            "records_with_review_candidates": n_review, "pair_decisions": dict(edge_counts)}
