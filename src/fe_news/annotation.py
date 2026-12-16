"""Step 15: annotation samples, blind annotator files, and agreement / accuracy
evaluation. This module never creates labels; it only prepares files for human
annotators and evaluates them once humans have filled them in.

Design:
  * Annotators receive BLIND files (no automated tags) to avoid anchoring.
  * Each sampled article keeps its stratum and the stratum's sampling fraction so
    tagger precision/recall can be reported per stratum and re-weighted.
  * A random 'recall' stratum (articles the tagger did NOT tag) is always
    included, otherwise false negatives could not be measured.
"""

from __future__ import annotations

import csv
import json
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path

csv.field_size_limit(min(sys.maxsize, 2**31 - 1))

TAGGING_TARGETS = [  # (stratum, target n) -- 12-stock universe (2026-12-16)
    ("company:Banking", 30), ("company:Pharmaceuticals", 30),
    ("company:Fuel & Power", 30), ("company:Engineering", 30),
    ("sector_only", 40), ("market_wide", 40), ("ambiguous_or_vetoed", 40), ("uncertain_relevance", 20),
    ("untagged_random_recall_check", 40),
]
SENTIMENT_TARGETS = [("company_news", 90), ("sector_news", 70), ("market_news", 70), ("other_relevant", 20)]
def _sector_of() -> dict[str, str]:
    from . import load_json
    return {c["ticker"]: c["analysis_sector"] for c in load_json("company_aliases.json")["companies"]}


SECTOR_OF = _sector_of()
SECTORS = sorted(set(SECTOR_OF.values()))

TAGGING_COLUMNS = ["article_id", "stratum", "headline", "article_text", "publication_date", "source_section", "canonical_url",
                   "annotator_1_company_tags", "annotator_2_company_tags", "final_company_tags",
                   "annotator_1_sector_tags", "annotator_2_sector_tags", "final_sector_tags",
                   "annotator_1_market_wide", "annotator_2_market_wide", "market_wide_label",
                   "annotator_1_relevance", "annotator_2_relevance", "financial_relevance_label",
                   "ambiguity_flag", "adjudication_notes"]
SENTIMENT_COLUMNS = ["article_id", "stratum", "headline", "article_text", "publication_date", "source_section", "canonical_url",
                     "target_entity_type", "target_entity", "annotator_1_sentiment", "annotator_2_sentiment",
                     "final_sentiment", "annotator_1_confidence", "annotator_2_confidence", "adjudication_notes"]


def _read(path: Path) -> list[dict]:
    with open(path, encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def _write(path: Path, rows: list[dict], cols: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def _strata_tagging(r: dict) -> list[str]:
    s = []
    for t in filter(None, r["company_tags"].split(";")):
        s.append("company:" + SECTOR_OF[t])
    if r["sector_tags"] and not r["company_tags"]:
        s.append("sector_only")
    if str(r["market_wide"]) == "True":
        s.append("market_wide")
    if r["review_flags"] or r["non_panel_entities"]:
        s.append("ambiguous_or_vetoed")
    if r["financial_relevance"] == "uncertain":
        s.append("uncertain_relevance")
    if not r["company_tags"] and not r["sector_tags"] and str(r["market_wide"]) != "True":
        s.append("untagged_random_recall_check")
    return s


def build_samples(articles_csv: Path, out_dir: Path, seed: int = 20261215) -> dict:
    rows = [r for r in _read(articles_csv)
            if r.get("is_canonical_record", "True") == "True" and r["extraction_status"] in ("ok", "partial")
            and int(r.get("article_text_length") or 0) >= 200]
    rng = random.Random(seed)
    rng.shuffle(rows)
    pools = defaultdict(list)
    for r in rows:
        for s in _strata_tagging(r):
            pools[s].append(r)
    chosen, used, report = [], set(), {}
    for stratum, n in TAGGING_TARGETS:
        pool = [r for r in pools[stratum] if r["article_id"] not in used]
        # spread across years
        by_year = defaultdict(list)
        for r in pool:
            by_year[r["publication_date"][:4]].append(r)
        picked = []
        while len(picked) < n and any(by_year.values()):
            for y in sorted(by_year):
                if by_year[y] and len(picked) < n:
                    picked.append(by_year[y].pop())
        for r in picked:
            used.add(r["article_id"])
            chosen.append({**r, "stratum": stratum, "_frac": round(len(picked) / max(1, len(pools[stratum])), 4)})
        report[stratum] = {"target": n, "available": len(pools[stratum]), "selected": len(picked),
                           "shortfall": max(0, n - len(picked))}
    # sentiment sample: relevant articles, separate from tagging sample where possible
    sent_pools = defaultdict(list)
    for r in rows:
        if r["financial_relevance"] != "relevant":
            continue
        if r["company_tags"]:
            sent_pools["company_news"].append(r)
        elif r["sector_tags"]:
            sent_pools["sector_news"].append(r)
        elif str(r["market_wide"]) == "True":
            sent_pools["market_news"].append(r)
        else:
            sent_pools["other_relevant"].append(r)
    sent, sreport, sused = [], {}, set()
    for stratum, n in SENTIMENT_TARGETS:
        pool = [r for r in sent_pools[stratum] if r["article_id"] not in sused]
        pick = pool[:n]
        for r in pick:
            sused.add(r["article_id"])
            ent_type = stratum.split("_")[0]
            ent = r["company_tags"] if ent_type == "company" else (r["sector_tags"] if ent_type == "sector" else "DSE market")
            sent.append({**r, "stratum": stratum, "target_entity_type": ent_type, "target_entity": ent})
        sreport[stratum] = {"target": n, "available": len(sent_pools[stratum]), "selected": len(pick),
                            "shortfall": max(0, n - len(pick))}

    def blind(rs, cols):
        out = []
        for r in rs:
            out.append({c: "" for c in cols} | {"article_id": r["article_id"], "headline": r["headline"],
                        "article_text": r["full_article_text"], "publication_date": r["publication_date"],
                        "source_section": r["source_section"], "canonical_url": r["canonical_url"],
                        "target_entity_type": r.get("target_entity_type", ""), "target_entity": r.get("target_entity", "")})
        return out

    tag_dir, sen_dir = out_dir / "tagging", out_dir / "sentiment"
    # blind per-annotator files (stratum hidden as well)
    for k in (1, 2):
        cols = ["article_id", "headline", "article_text", "publication_date", "source_section", "canonical_url",
                f"annotator_{k}_company_tags", f"annotator_{k}_sector_tags", f"annotator_{k}_market_wide",
                f"annotator_{k}_relevance", "ambiguity_flag", "notes"]
        rs = sorted(blind(chosen, cols), key=lambda x: x["article_id"])
        _write(tag_dir / f"tagging_annotator_{k}_BLIND.csv", rs, cols)
        scols = ["article_id", "headline", "article_text", "publication_date", "source_section", "canonical_url",
                 "target_entity_type", "target_entity", f"annotator_{k}_sentiment", f"annotator_{k}_confidence", "notes"]
        _write(sen_dir / f"sentiment_annotator_{k}_BLIND.csv", sorted(blind(sent, scols), key=lambda x: x["article_id"]), scols)
    # master files (with automated tags, for adjudication / evaluation only)
    master_cols = TAGGING_COLUMNS + ["sampling_fraction", "auto_company_tags", "auto_sector_tags", "auto_market_wide",
                                     "auto_relevance", "auto_review_flags", "auto_non_panel_entities"]
    master = []
    for r in chosen:
        master.append({c: "" for c in master_cols} | {
            "article_id": r["article_id"], "stratum": r["stratum"], "headline": r["headline"],
            "article_text": r["full_article_text"], "publication_date": r["publication_date"],
            "source_section": r["source_section"], "canonical_url": r["canonical_url"], "sampling_fraction": r["_frac"],
            "auto_company_tags": r["company_tags"], "auto_sector_tags": r["sector_tags"],
            "auto_market_wide": r["market_wide"], "auto_relevance": r["financial_relevance"],
            "auto_review_flags": r["review_flags"], "auto_non_panel_entities": r["non_panel_entities"]})
    _write(tag_dir / "tagging_master_for_adjudication.csv", master, master_cols)
    _write(sen_dir / "sentiment_master_for_adjudication.csv",
           [{c: "" for c in SENTIMENT_COLUMNS} | {k: v for k, v in r.items() if k in SENTIMENT_COLUMNS}
            | {"article_text": r["full_article_text"]} for r in sent], SENTIMENT_COLUMNS)
    summary = {"eligible_articles": len(rows), "tagging_sample": len(chosen), "tagging_strata": report,
               "sentiment_sample": len(sent), "sentiment_strata": sreport, "seed": seed}
    (out_dir / "annotation_sample_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


# ---------------------------------------------------------------- evaluation
def cohen_kappa(a: list[str], b: list[str]) -> float | None:
    pairs = [(x, y) for x, y in zip(a, b) if x != "" and y != ""]
    if not pairs:
        return None
    n = len(pairs)
    po = sum(x == y for x, y in pairs) / n
    ca, cb = Counter(x for x, _ in pairs), Counter(y for _, y in pairs)
    pe = sum(ca[k] * cb.get(k, 0) for k in ca) / (n * n)
    return 1.0 if pe == 1 else (po - pe) / (1 - pe)


def prf(gold: list[set], pred: list[set], label: str) -> dict:
    tp = sum(label in g and label in p for g, p in zip(gold, pred))
    fp = sum(label not in g and label in p for g, p in zip(gold, pred))
    fn = sum(label in g and label not in p for g, p in zip(gold, pred))
    pr = tp / (tp + fp) if tp + fp else None
    rc = tp / (tp + fn) if tp + fn else None
    f1 = 2 * pr * rc / (pr + rc) if pr and rc else None
    return {"label": label, "tp": tp, "fp": fp, "fn": fn, "precision": pr, "recall": rc, "f1": f1, "support": tp + fn}


def _set(v: str) -> set:
    return {x.strip() for x in (v or "").replace(",", ";").split(";") if x.strip() and x.strip().lower() != "none"}


def evaluate(tag_dir: Path, sen_dir: Path, out_dir: Path) -> dict:
    """Merge annotator files, compute kappa and tagger accuracy. Reports PENDING if unlabelled."""
    out_dir.mkdir(parents=True, exist_ok=True)
    result = {"tagging": "PENDING_HUMAN_ANNOTATION", "sentiment": "PENDING_HUMAN_ANNOTATION"}
    master = {r["article_id"]: r for r in _read(tag_dir / "tagging_master_for_adjudication.csv")}
    ann = {}
    for k in (1, 2):
        p = tag_dir / f"tagging_annotator_{k}_BLIND.csv"
        ann[k] = {r["article_id"]: r for r in _read(p)} if p.exists() else {}
    labelled = [a for a in master if ann[1].get(a, {}).get("annotator_1_relevance") and ann[2].get(a, {}).get("annotator_2_relevance")]
    result["tagging_items"] = len(master)
    result["tagging_double_labelled"] = len(labelled)
    if labelled:
        kap = {}
        for field in ("relevance", "market_wide"):
            kap[field] = cohen_kappa([ann[1][a][f"annotator_1_{field}"].strip().lower() for a in labelled],
                                     [ann[2][a][f"annotator_2_{field}"].strip().lower() for a in labelled])
        for t in SECTOR_OF:
            kap[f"company:{t}"] = cohen_kappa([str(t in _set(ann[1][a]["annotator_1_company_tags"])) for a in labelled],
                                              [str(t in _set(ann[2][a]["annotator_2_company_tags"])) for a in labelled])
        for s in tuple(SECTORS):
            kap[f"sector:{s}"] = cohen_kappa([str(s in _set(ann[1][a]["annotator_1_sector_tags"])) for a in labelled],
                                             [str(s in _set(ann[2][a]["annotator_2_sector_tags"])) for a in labelled])
        result["tagging_kappa"] = kap
        final = [a for a in master if master[a].get("final_company_tags") or master[a].get("financial_relevance_label")]
        result["tagging_adjudicated"] = len(final)
        if final:
            gold_c = [_set(master[a]["final_company_tags"]) for a in final]
            pred_c = [_set(master[a]["auto_company_tags"]) for a in final]
            gold_s = [_set(master[a]["final_sector_tags"]) for a in final]
            pred_s = [_set(master[a]["auto_sector_tags"]) for a in final]
            result["company_prf"] = [prf(gold_c, pred_c, t) for t in SECTOR_OF]
            result["sector_prf"] = [prf(gold_s, pred_s, s) for s in tuple(SECTORS)]
            gm = [{"market"} if master[a]["market_wide_label"].strip().lower() in ("true", "yes", "1") else set() for a in final]
            pm = [{"market"} if master[a]["auto_market_wide"] == "True" else set() for a in final]
            result["market_prf"] = prf(gm, pm, "market")
            result["tagging"] = "EVALUATED"
    sm = sen_dir / "sentiment_master_for_adjudication.csv"
    if sm.exists():
        s1 = {r["article_id"]: r for r in _read(sen_dir / "sentiment_annotator_1_BLIND.csv")}
        s2 = {r["article_id"]: r for r in _read(sen_dir / "sentiment_annotator_2_BLIND.csv")}
        both = [a for a in s1 if s1[a].get("annotator_1_sentiment") and s2.get(a, {}).get("annotator_2_sentiment")]
        result["sentiment_double_labelled"] = len(both)
        if both:
            result["sentiment_kappa"] = cohen_kappa([s1[a]["annotator_1_sentiment"].strip().lower() for a in both],
                                                    [s2[a]["annotator_2_sentiment"].strip().lower() for a in both])
            result["sentiment"] = "AGREEMENT_COMPUTED"
    (out_dir / "annotation_evaluation.json").write_text(json.dumps(result, indent=2, default=str), encoding="utf-8")
    return result
