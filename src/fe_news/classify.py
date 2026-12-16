"""Article type, news level and relevance confidence (12-stock universe).

Input: the result of tagging.Tagger.tag() (company / sector / market tags and
financial_relevance) plus the headline and body. Vocabulary lives in
config/article_types.json. This module never creates company tags and never
assigns market-wide or macro articles to stocks: it only labels the article.

Outputs (all explicit, never guessed):
  article_type            one primary type (see config) | other_financial | irrelevant_general
  article_type_label      human-readable label
  article_type_evidence   "type:term|term; ..." (headline hits marked with ^)
  news_level              stock | market | sector | macro | none  (primary level)
  is_stock_news / is_sector_news / is_market_news   independent booleans
  tickers, company_names, sectors                   ';'-joined
  relevance_confidence    high | medium | low | none  (confidence that the article is
                          financially relevant to the 12-stock / 4-sector / DSE design)
  classification_reason   short audit string
"""

from __future__ import annotations

from functools import lru_cache

from . import load_json
from .tagging import TermSet

CLASSIFY_VERSION = "classify-1.0"


@lru_cache(maxsize=1)
def _cfg():
    cfg = load_json("article_types.json")
    sets = {name: TermSet.build(t["terms"]) for name, t in cfg["types"].items() if t["terms"]}
    ca = load_json("company_aliases.json")
    names = {c["ticker"]: c["name"] for c in ca["companies"]}
    return cfg, sets, names


def _evidence(sets, headline: str, lead: str) -> dict[str, tuple[set, set]]:
    out = {}
    for name, ts in sets.items():
        h = ts.distinct(headline)
        b = ts.distinct(lead) - h
        if h or b:
            out[name] = (h, b)
    return out


def classify(tags: dict, headline: str, body: str) -> dict:
    cfg, sets, names = _cfg()
    lead = (body or "")[: int(cfg.get("lead_chars", 1500))]
    min_body = int(cfg.get("min_body_hits", 2))
    ev = _evidence(sets, headline or "", lead)

    def qualifies(t: str) -> bool:
        h, b = ev.get(t, (set(), set()))
        return bool(h) or len(b) >= min_body

    def score(t: str) -> int:
        h, b = ev.get(t, (set(), set()))
        return 3 * len(h) + len(b)

    tickers = list(tags.get("company_tags") or [])
    sectors = list(tags.get("sector_tags") or [])
    market = bool(tags.get("market_wide"))
    macro = bool(tags.get("macro_flag"))
    relevance = tags.get("financial_relevance", "irrelevant")
    reasons = tags.get("relevance_reasons") or []
    capital_market = "capital_market_news" in reasons

    if relevance == "irrelevant":
        atype, why = "irrelevant_general", "relevance=irrelevant"
    elif tickers:
        atype, why = "company_specific", "company tag without results/announcement evidence"
        for t in cfg["priority_with_company"]:
            if t == "company_specific":
                break
            if t == "stock_market_trading":
                if market:
                    atype, why = t, "company tag + market-wide market story"
                    break
                continue
            if qualifies(t):
                atype, why = t, f"company tag + {t} terms"
                break
    else:
        cands = []
        if market or capital_market:
            cands.append("stock_market_trading")
        for t in ("banking_monetary_policy", "regulatory_government", "macroeconomic",
                  "corporate_announcement", "earnings_financial_results"):
            if t in ("corporate_announcement", "earnings_financial_results") and not (market or capital_market):
                continue  # needs company or market context (config flag)
            if qualifies(t):
                cands.append(t)
        prio = cfg["priority_without_company"]
        if cands:
            # headline evidence first, then strength, then the configured priority
            atype = max(cands, key=lambda t: (t == "stock_market_trading" and market,
                                              bool(ev.get(t, (set(),))[0]), score(t), -prio.index(t)))
            why = f"no company tag; best evidence {atype}"
        elif sectors:
            atype, why = "industry_sector", "sector tag without company tag"
        else:
            atype, why = "other_financial", f"relevance={relevance} without type evidence"

    labels = {**{k: v["label"] for k, v in cfg["types"].items()}, **cfg["labels"]}
    evid = []
    for t, (h, b) in sorted(ev.items()):
        evid.append(f"{t}:" + "|".join(sorted(f"^{x}" for x in h) + sorted(b))[:160])

    strong = [d for d in tags.get("company_detail", []) if d.get("strength") == "strong"]
    in_hl = any(d.get("in_headline") for d in tags.get("company_detail", []))
    sec_conf = {k: v.get("confidence") for k, v in (tags.get("sector_evidence") or {}).items() if k in sectors}
    if relevance == "irrelevant":
        conf = "none"
    elif relevance == "uncertain":
        conf = "low"
    elif in_hl or (strong and any(d.get("confidence") == "high" for d in strong)) or \
            (market and tags.get("market_reason") == "anchor_and_headline_market_term"):
        conf = "high"
    elif strong or market or "high" in sec_conf.values() or "medium" in sec_conf.values() or capital_market:
        conf = "medium"
    else:
        conf = "low"

    if tickers:
        level = "stock"
    elif market or capital_market:
        level = "market"
    elif sectors:
        level = "sector"
    elif macro and relevance != "irrelevant":
        level = "macro"
    else:
        level = "none"
    return {
        "article_type": atype, "article_type_label": labels.get(atype, atype),
        "article_type_evidence": "; ".join(evid),
        "news_level": level, "is_stock_news": bool(tickers), "is_sector_news": bool(sectors),
        "is_market_news": market, "is_macro_news": macro and relevance != "irrelevant",
        "tickers": ";".join(tickers), "company_names": ";".join(names.get(t, t) for t in tickers),
        "sectors": ";".join(sectors), "relevance_confidence": conf,
        "classification_reason": f"{why}; relevance={relevance} ({','.join(reasons) or '-'})",
        "classify_version": CLASSIFY_VERSION,
    }
