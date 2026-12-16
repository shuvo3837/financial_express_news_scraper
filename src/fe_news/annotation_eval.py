"""Agreement between two annotation passes, adjudication merge, and evaluation of the
automated classifier and sentiment methods against the adjudicated labels.

Annotator identity is carried in every output: in the 2026-12-16 session the two
passes were AI (Claude) passes, NOT humans (DECISION_LOG D-09).
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from .annotation import cohen_kappa
from .sentiment_eval import classification_report

FIELDS = ["company_tags", "sector_tags", "market_wide", "relevance", "article_type", "sentiment"]
SECTORS = ["Banking", "Pharmaceuticals", "Fuel & Power", "Engineering"]


def _set(v) -> frozenset:
    return frozenset(x.strip() for x in str(v or "").split(";") if x.strip())


def sent3(v: str) -> str:
    return "neutral" if v == "mixed" else v


def load(p: Path) -> pd.DataFrame:
    return pd.read_csv(p, dtype=str, keep_default_na=False).set_index("ann_id").sort_index()


def agreement(a: pd.DataFrame, b: pd.DataFrame) -> list[dict]:
    rows = []
    for f in FIELDS:
        x, y = a[f].tolist(), b[f].tolist()
        if f in ("company_tags", "sector_tags"):
            exact = sum(_set(i) == _set(j) for i, j in zip(x, y)) / len(x)
            rows.append({"field": f, "n": len(x), "exact_agreement": round(exact, 3),
                         "cohen_kappa": round(cohen_kappa([";".join(sorted(_set(i))) or "NONE" for i in x],
                                                          [";".join(sorted(_set(j))) or "NONE" for j in y]) or 0, 3),
                         "note": "kappa over the exact tag set"})
            labels = SECTORS if f == "sector_tags" else sorted(set().union(*map(_set, x + y)))
            for lab in labels:
                xi = ["1" if lab in _set(i) else "0" for i in x]
                yi = ["1" if lab in _set(j) else "0" for j in y]
                if "1" in xi or "1" in yi:
                    k = cohen_kappa(xi, yi)
                    rows.append({"field": f"{f}:{lab}", "n": len(x),
                                 "exact_agreement": round(sum(i == j for i, j in zip(xi, yi)) / len(x), 3),
                                 "cohen_kappa": round(k, 3) if k is not None else "", "note": "binary per label"})
        else:
            if f == "sentiment":
                for name, fx in (("sentiment_4class", lambda v: v), ("sentiment_3class", sent3)):
                    xx, yy = list(map(fx, x)), list(map(fx, y))
                    rows.append({"field": name, "n": len(x),
                                 "exact_agreement": round(sum(i == j for i, j in zip(xx, yy)) / len(x), 3),
                                 "cohen_kappa": round(cohen_kappa(xx, yy) or 0, 3), "note": "mixed->neutral" if name.endswith("3class") else ""})
                continue
            rows.append({"field": f, "n": len(x), "exact_agreement": round(sum(i == j for i, j in zip(x, y)) / len(x), 3),
                         "cohen_kappa": round(cohen_kappa(x, y) or 0, 3), "note": ""})
    return rows


def disagreements(a: pd.DataFrame, b: pd.DataFrame) -> pd.DataFrame:
    out = []
    for i in a.index:
        diff = [f for f in FIELDS if (_set(a.at[i, f]) != _set(b.at[i, f]) if f.endswith("_tags") else a.at[i, f] != b.at[i, f])]
        if diff:
            out.append({"ann_id": i, "fields": ";".join(diff),
                        **{f"a1_{f}": a.at[i, f] for f in FIELDS}, **{f"a2_{f}": b.at[i, f] for f in FIELDS}})
    return pd.DataFrame(out)


def prf_sets(gold: list[frozenset], pred: list[frozenset], label: str | None = None) -> dict:
    tp = fp = fn = 0
    for g, p in zip(gold, pred):
        if label is not None:
            g, p = ({label} & g), ({label} & p)
        tp += len(g & p)
        fp += len(p - g)
        fn += len(g - p)
    pr = tp / (tp + fp) if tp + fp else None
    rc = tp / (tp + fn) if tp + fn else None
    f1 = 2 * pr * rc / (pr + rc) if pr and rc else (0.0 if (pr is not None and rc is not None) else None)
    return {"label": label or "ALL", "tp": tp, "fp": fp, "fn": fn,
            "precision": round(pr, 3) if pr is not None else "", "recall": round(rc, 3) if rc is not None else "",
            "f1": round(f1, 3) if f1 is not None else ""}


def retag(key: pd.DataFrame) -> pd.DataFrame:
    """Re-run the CURRENT tagger + classifier on the key's full text, so evaluation never
    uses tags frozen at sampling time (key must hold headline, full_article_text, source_section)."""
    from .classify import classify
    from .tagging import get_tagger
    t = get_tagger()
    k = key.copy()
    for i, r in k.iterrows():
        tg = t.tag(r["headline"], r["full_article_text"], r.get("source_section", ""))
        c = classify(tg, r["headline"], r["full_article_text"])
        k.at[i, "tickers"] = c["tickers"]
        k.at[i, "sectors"] = c["sectors"]
        k.at[i, "is_market_news"] = str(bool(c["is_market_news"]))
        k.at[i, "news_level"] = c["news_level"]
        k.at[i, "article_type"] = c["article_type"]
        k.at[i, "financial_relevance"] = tg["financial_relevance"]
    return k


def evaluate_classifier(final: pd.DataFrame, key: pd.DataFrame, retag_current: bool = False) -> dict:
    if retag_current:
        key = retag(key)
    k = key.set_index("ann_id").loc[final.index]
    out = {"company": [prf_sets([_set(v) for v in final.final_company_tags], [_set(v) for v in k.tickers])]}
    labs = sorted(set().union(*[_set(v) for v in final.final_company_tags]) | set().union(*[_set(v) for v in k.tickers]))
    out["company"] += [prf_sets([_set(v) for v in final.final_company_tags], [_set(v) for v in k.tickers], l) for l in labs]
    out["sector"] = [prf_sets([_set(v) for v in final.final_sector_tags], [_set(v) for v in k.sectors])] + \
        [prf_sets([_set(v) for v in final.final_sector_tags], [_set(v) for v in k.sectors], s) for s in SECTORS]
    mw_pred = [str(v).lower() in ("true", "1") for v in k.is_market_news]
    mw_gold = [v == "yes" for v in final.final_market_wide]
    out["market_wide"] = classification_report(["yes" if g else "no" for g in mw_gold], ["yes" if p else "no" for p in mw_pred], labels=None)
    out["relevance"] = classification_report(final.final_relevance.tolist(), k.financial_relevance.tolist(), labels=None)
    rel_bin = lambda v: "relevant" if v == "relevant" else "not_relevant"
    out["relevance_binary"] = classification_report([rel_bin(v) for v in final.final_relevance], [rel_bin(v) for v in k.financial_relevance], labels=None)
    out["article_type"] = classification_report(final.final_article_type.tolist(), k.article_type.tolist(), labels=None)
    return out


def evaluate_sentiment(final: pd.DataFrame, scores: pd.DataFrame) -> dict:
    s = scores.set_index("ann_id").loc[final.index]
    gold = [sent3(v) for v in final.final_sentiment]
    res = {}
    for m in ("lm", "finbert"):
        col = f"sentiment_{m}_label"
        if col in s.columns:
            res[m] = classification_report(gold, s[col].tolist())
            rel = final.final_relevance == "relevant"
            res[f"{m}_relevant_only"] = classification_report([g for g, r in zip(gold, rel) if r],
                                                              [p for p, r in zip(s[col], rel) if r])
    res["majority_baseline"] = classification_report(gold, [max(set(gold), key=gold.count)] * len(gold))
    return res
