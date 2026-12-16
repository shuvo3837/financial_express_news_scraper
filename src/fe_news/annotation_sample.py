"""Stratified, blind annotation sample for the 12-stock universe (docs/ANNOTATION_GUIDELINE.md).

Strata are defined from the AUTOMATED labels only to make sure rare classes are
present; annotators never see those labels (the blind file holds id, date,
section, headline and the first BODY_CHARS characters of the text).
Seeded and reproducible.
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

SEED = 20261216
BODY_CHARS = 1800
STRATA = [  # (name, selector, target)
    ("stock:Banking", lambda d: d.tickers.str.contains("BRACBANK|CITYBANK|PRIMEBANK"), 18),
    ("stock:Pharmaceuticals", lambda d: d.tickers.str.contains("SQURPHARMA|RENATA|ACI"), 16),
    ("stock:Fuel & Power", lambda d: d.tickers.str.contains("JAMUNAOIL|PADMAOIL|TITASGAS"), 12),
    ("stock:Engineering", lambda d: d.tickers.str.contains("AFTABAUTO|BDWELDING|BSRMSTEEL"), 12),
    ("sector_only", lambda d: (d.tickers == "") & (d.news_level == "sector"), 28),
    ("market", lambda d: d.news_level == "market", 26),
    ("macro_policy", lambda d: (d.tickers == "") & d.article_type.isin(
        ["macroeconomic", "banking_monetary_policy", "regulatory_government"]) & (d.news_level != "market"), 22),
    ("uncertain", lambda d: d.financial_relevance == "uncertain", 16),
    ("untagged_business_section", lambda d: (d.financial_relevance == "irrelevant") &
     d.source_section.isin(["stock-corporate", "trade-market"]), 18),
    ("untagged_other_section", lambda d: (d.financial_relevance == "irrelevant") &
     ~d.source_section.isin(["stock-corporate", "trade-market"]), 12),
]


def build(sources: list[Path], out_dir: Path, exclude_ids: set[str] | None = None,
          exclude_headlines: set[str] | None = None, id_prefix: str = "A",
          seed: int = SEED, suffix: str = "", strata_scale: float = 1.0) -> dict:
    """exclude_ids: article_ids (and body hashes via the key) already used, e.g. the
    development sample, so a HELD-OUT set never overlaps it. suffix names the output files."""
    frames = []
    for s in sources:
        d = pd.read_csv(s, dtype=str, keep_default_na=False)
        if "include_in_corpus" in d.columns:
            d = d[d.include_in_corpus.astype(str) == "True"]
        frames.append(d)
    d = pd.concat(frames, ignore_index=True)
    d = d[(d.extraction_status == "ok") & (d.publication_date != "")]
    d = d.drop_duplicates("article_id").drop_duplicates("body_sha1")
    d = d[(d.publication_date >= "2012-01-01") & (d.publication_date <= "2026-12-31")]  # dataset period only
    if exclude_ids:
        d = d[~d.article_id.isin(exclude_ids)]
    if exclude_headlines:  # URL variants of an already-used article have a new article_id but the same text
        hd = d.headline.str.strip().str.lower() + "|" + d.publication_date
        d = d[~hd.isin(exclude_headlines)]
    taken: set[str] = set()
    rows = []
    for name, sel, n in STRATA:
        n = max(1, round(n * strata_scale))
        pool = d[sel(d) & ~d.article_id.isin(taken)]
        # spread across years: round-robin over publication years
        pool = pool.sample(frac=1.0, random_state=seed)
        pool = pool.assign(_y=pool.publication_date.str[:4])
        pool = pool.assign(_r=pool.groupby("_y").cumcount()).sort_values(["_r", "_y"])
        pick = pool.head(n)
        taken |= set(pick.article_id)
        for r in pick.itertuples(index=False):
            rows.append({"stratum": name, **r._asdict()})
    s = pd.DataFrame(rows).sample(frac=1.0, random_state=seed).reset_index(drop=True)
    s.insert(0, "ann_id", [f"{id_prefix}{i:03d}" for i in range(1, len(s) + 1)])
    out_dir.mkdir(parents=True, exist_ok=True)
    blind = out_dir / f"annotation_input_blind{suffix}.jsonl"
    with open(blind, "w", encoding="utf-8") as fh:
        for r in s.itertuples(index=False):
            body = r.full_article_text or ""
            fh.write(json.dumps({"ann_id": r.ann_id, "publication_date": r.publication_date,
                                 "section": r.source_section, "headline": r.headline,
                                 "text": body[:BODY_CHARS] + (" [...]" if len(body) > BODY_CHARS else "")},
                                ensure_ascii=False) + "\n")
    keep = ["ann_id", "stratum", "article_id", "canonical_url", "publication_date", "source_section", "headline",
            "tickers", "sectors", "is_market_news", "news_level", "article_type", "financial_relevance",
            "relevance_confidence", "full_article_text"]
    s[keep].to_csv(out_dir / f"annotation_sample_key{suffix}.csv", index=False, encoding="utf-8-sig")
    return {"n": len(s), "by_stratum": s.stratum.value_counts().to_dict(),
            "by_year": s.publication_date.str[:4].value_counts().sort_index().to_dict(), "blind_file": str(blind)}
