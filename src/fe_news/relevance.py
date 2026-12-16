"""Financial relevance classification.

This is NOT sentiment. It answers only "is this article financially relevant to
the 12-stock / 4-sector / DSE-market design?". The score is an evidence count
kept for audit; it must never be used as a sentiment signal (the old v9.4.5
`financial_score` was misused that way and is retired).
"""

from __future__ import annotations

RELEVANCE_VERSION = "relevance-1.1"


def assess_relevance(tags: dict, section: str | None, nonfin_sections: set[str]) -> dict:
    strong_company = [d["ticker"] for d in tags.get("company_detail", []) if d.get("strength") == "strong"]
    weak_company = [d["ticker"] for d in tags.get("company_detail", []) if d.get("strength") == "weak"]
    sector_conf = {k: v.get("confidence") for k, v in tags.get("sector_evidence", {}).items()
                   if k in tags.get("sector_tags", [])}
    good_sectors = [k for k, c in sector_conf.items() if c in ("high", "medium")]
    low_sectors = [k for k, c in sector_conf.items() if c == "low"]
    market = bool(tags.get("market_wide"))
    # Bangladesh capital-market news that is not market-wide (e.g. a single non-panel IPO)
    core = set(tags.get("market_core_terms") or [])
    capital_market = (bool(tags.get("market_anchors")) and bool(core)) or \
        (bool(core & {"IPO", "IPOs", "initial public offering"}) and bool(tags.get("bangladesh_cue")))
    macro = bool(tags.get("macro_flag"))
    sec = (section or "").lower()
    nonfin = sec in nonfin_sections or sec.startswith(("sports", "photo"))

    score = (4 * len(strong_company) + 2 * len(weak_company) + 3 * len(good_sectors)
             + 1 * len(low_sectors) + (4 if market else 0) + (2 if macro else 0))
    reasons = []
    if strong_company:
        reasons.append("company:" + ",".join(strong_company))
    if market:
        reasons.append("market_wide")
    if good_sectors:
        reasons.append("sector:" + ",".join(good_sectors))
    if capital_market and not market:
        reasons.append("capital_market_news")
    if strong_company or market or good_sectors or capital_market:
        label = "relevant"
    elif weak_company or low_sectors or macro or tags.get("review_flags"):
        label = "uncertain"
        reasons.append("weak_evidence_only")
    else:
        label = "irrelevant"
    if nonfin and label == "relevant" and not (strong_company or market or capital_market):
        label = "uncertain"
        reasons.append(f"nonfinancial_section:{sec}")
    if nonfin and sec.startswith("sport") and label == "relevant":
        label = "uncertain"
        reasons.append("sports_section")
    news_type = []
    if tags.get("company_tags"):
        news_type.append("company")
    if tags.get("sector_tags"):
        news_type.append("sector")
    if market:
        news_type.append("market")
    return {"financial_relevance": label, "relevance_score": score,
            "relevance_reasons": reasons, "news_type": "+".join(news_type) or "none",
            "relevance_version": RELEVANCE_VERSION}
