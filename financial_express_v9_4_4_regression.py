#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Financial Express v9.4.4 offline regression / decision refinement.

Purpose:
- Reclassify the v9.4.3 validation set using a stricter topic hierarchy.
- Fix high-confidence false negatives: DSE market news, NBFI/BB financial
  regulation, Rampal/power-plant news, GSP/EPB trade policy, stock-market
  refinancing.
- Reduce weak macroeconomic/editorial false positives.
- Keep topical scope separate from final decision; date mismatches remain Review.
- Never crawl the web and never overwrite v9.4.3 outputs.

Run from project root:
    python -m py_compile financial_express_v9_4_4_regression.py
    python financial_express_v9_4_4_regression.py
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

import pandas as pd

VERSION = "9.4.4"
RULE_VERSION = "v9.4.4-primary-topic-hierarchy"

ROOT = Path(__file__).resolve().parent
PROCESSED = ROOT / "data" / "processed"

INPUT_CANDIDATES = [
    PROCESSED / "financial_express_v9_4_3_validation.csv",
    PROCESSED / "financial_express_v9_4_3.csv",
    PROCESSED / "financial_express_v9_4_3_review.csv",
    PROCESSED / "financial_express_v9_4_3_rejected.csv",
]

OUT_ACCEPTED = PROCESSED / "financial_express_v9_4_4.csv"
OUT_REVIEW = PROCESSED / "financial_express_v9_4_4_review.csv"
OUT_REJECTED = PROCESSED / "financial_express_v9_4_4_rejected.csv"
OUT_VALIDATION = PROCESSED / "financial_express_v9_4_4_validation.csv"
OUT_REPORT = PROCESSED / "financial_express_v9_4_4_regression_report.csv"
OUT_TRANSITIONS = PROCESSED / "financial_express_v9_4_4_transitions.csv"

# These are research-panel sectors, not a list of every sector in Bangladesh.
SECTOR_RULES = {
    "Banking": [
        r"\bbank(?:s|ing)?\b", r"\bnon[- ]bank(?:ing)? financial institution",
        r"\bnbfi(?:s)?\b", r"\bfinancial institution(?:s)?\b",
        r"\bcentral bank\b", r"\bbangladesh bank\b",
    ],
    "Pharmaceuticals": [
        r"\bpharma(?:ceutical)?s?\b", r"\bdrug manufacturer",
        r"\bmedicine manufacturer", r"\bpharmaceutical industry\b",
    ],
    "Telecommunication": [
        r"\btelecom(?:munication)?s?\b", r"\bmobile operator",
        r"\bmobile phone operator", r"\bmobile network",
        r"\btelecom regulator\b",
    ],
    "Fuel & Power": [
        r"\bpower plant\b", r"\bpower generation\b", r"\belectricity generation\b",
        r"\bpower grid\b", r"\bpower sector\b", r"\belectricity sector\b",
        r"\benergy sector\b", r"\bthermal plant\b", r"\bcoal[- ]fired plant\b",
        r"\bgas[- ]fired plant\b", r"\bsolar power\b", r"\brenewable energy project\b",
        r"\bpower purchase agreement\b", r"\bbpdb\b", r"\b(rampal|payra|rooppur)\b",
    ],
    "Engineering": [
        r"\bengineering sector\b", r"\bengineering industry\b",
        r"\bsteel industry\b", r"\bcement industry\b", r"\bshipbuilding\b",
        r"\bcapital machinery\b", r"\bengineering companies\b",
    ],
}

BD_INSTITUTIONS = [
    r"\bbangladesh bank\b", r"\bbsec\b", r"\bsecurities and exchange commission\b",
    r"\bsec\b", r"\bdhaka stock exchange\b", r"\bdse\b",
    r"\bchittagong stock exchange\b", r"\bcse\b", r"\bbpdb\b",
    r"\bpower development board\b", r"\bepb\b",
    r"\bexport promotion bureau\b", r"\bnbr\b",
    r"\bministry of finance\b", r"\bfinance ministry\b",
    r"\bbgmea\b", r"\bbkmea\b", r"\bbtma\b", r"\bfbcci\b", r"\bdcci\b",
    r"\bmcci\b", r"\bbttc\b", r"\bplanning commission\b",
    r"\bcompetition commission\b", r"\bbangladesh\b",
]

# Direct DSE/capital-market topics. These take priority over incidental
# company aliases appearing elsewhere in the article body.
MARKET_DIRECT = [
    r"\bstocks? extend(?:s|ed)? gains?\b",
    r"\bstocks? (?:rise|fall|drop|advance|decline|edge)\b",
    r"\bshare prices?\b", r"\bdsex\b", r"\bds30\b",
    r"\bstock market\b", r"\bcapital market\b",
    r"\bmarket turnover\b", r"\btrading turnover\b",
    r"\bmarket indices?\b", r"\bmarket index\b",
    r"\bmarket re[- ]?financing\b", r"\bstock market re[- ]?financing\b",
    r"\bsecurities regulator\b", r"\bmargin loan\b",
    r"\bipo(?:s)?\b", r"\bright shares?\b",
]

FINANCIAL_REGULATION = [
    r"\bnon[- ]bank(?:ing)? financial institution",
    r"\bnbfi(?:s)?\b", r"\bsingle borrower exposure\b",
    r"\bloan exposure limit\b", r"\bcapital adequacy\b",
    r"\bbangladesh bank\b.{0,100}\b(?:fund|loan|lending|credit|finance|circular|approval|policy)\b",
    r"\b(?:fund|loan|lending|credit|finance|circular|approval|policy)\b.{0,100}\bbangladesh bank\b",
    r"\bgreen (?:banking|finance|industr(?:y|ies))\b",
    r"\bexport development fund\b", r"\bfinancial inclusion\b",
    r"\bmerchant bank(?:s)?\b", r"\bsecurities and exchange commission\b",
    r"\bbsec\b", r"\bsecurities regulator\b",
]

TRADE_POLICY = [
    r"\bgsp\b", r"\brules of origin\b", r"\bexport promotion bureau\b",
    r"\bepb\b", r"\bworld trade organization\b", r"\bwto\b",
    r"\bgeneva package\b", r"\bleast developed countr(?:y|ies)\b",
    r"\bldc(?:s)?\b", r"\bexport market concentration\b",
    r"\bexport diversification\b", r"\btrade access\b",
    r"\btrade preference\b", r"\bexport policy\b",
]

MACRO_STRONG = [
    r"\bgross domestic product\b", r"\bgdp growth\b", r"\binflation rate\b",
    r"\bforeign exchange reserves?\b", r"\bforex reserves?\b",
    r"\bremittance inflow\b", r"\bremittances?\b",
    r"\bforeign direct investment\b", r"\bfdi inflow\b",
    r"\bprivate sector investment\b", r"\bpublic investment\b",
    r"\bnational budget\b", r"\bannual development programme\b",
    r"\badp allocation\b", r"\brevenue collection\b",
    r"\bexport earnings?\b", r"\bimport payments?\b",
    r"\bcurrent account deficit\b", r"\bbalance of payments\b",
    r"\bforeign debt\b", r"\bexternal debt\b", r"\bfiscal deficit\b",
    r"\bmanufacturing sector\b", r"\bbusiness climate\b",
    r"\bpolitical unrest\b.{0,100}\b(?:business|trade|production|investment|economy)\b",
    r"\b(?:business|trade|production|investment|economy)\b.{0,100}\bpolitical unrest\b",
    r"\bhartal\b.{0,100}\b(?:business|trade|economy|production)\b",
    r"\b(?:business|trade|economy|production)\b.{0,100}\bhartal\b",
    r"\bdevelopment project(?:s)?\b.{0,100}\b(?:budget|allocation|implementation|cost|delay)\b",
    r"\b(?:budget|allocation|implementation|cost|delay)\b.{0,100}\bdevelopment project",
]

# These terms alone are deliberately insufficient for acceptance.
WEAK_MACRO = [
    r"\beconomic growth\b", r"\bprofit(?:s|ability)?\b", r"\binvestment\b",
    r"\bproduction\b", r"\bcapacity\b", r"\bprice(?:s)?\b",
    r"\bfund(?:s)?\b", r"\bloan(?:s)?\b", r"\bcredit\b",
    r"\bSri Lanka\b", r"\beconomic crisis\b",
]

NONFINANCIAL_TITLE = [
    r"\bhonours?\b", r"\baward(?:s)? ceremony\b", r"\bCSR\b",
    r"\bdisabled\b.{0,30}\b(?:honour|honor|ceremony)\b",
    r"\bconsumer rights protection\b", r"\bnot always about profits\b",
]

FOREIGN_OR_LOCAL_NOISE = [
    r"\bYemen\b", r"\bIraq\b", r"\bAfghan(?:istan)?\b",
    r"\bGreen Zone\b", r"\bembassy closures\b",
    r"\bcauliflower\b", r"\bRajshahi farmers\b",
    r"\bcharcoal\b.{0,80}\bhousehold\b",
]

def norm(value: Any) -> str:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return ""
    return re.sub(r"\s+", " ", str(value)).strip()

def text_of(row: pd.Series, *names: str) -> str:
    for name in names:
        if name in row.index:
            value = norm(row[name])
            if value:
                return value
    return ""

def matches(text: str, patterns: list[str]) -> list[str]:
    found = []
    for pattern in patterns:
        try:
            if re.search(pattern, text, flags=re.I | re.S):
                found.append(pattern)
        except re.error:
            continue
    return found

def json_list(value: Any) -> list:
    raw = norm(value)
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, list) else [parsed]
    except Exception:
        return [raw]

def read_input() -> pd.DataFrame:
    # Prefer the full validation file; otherwise combine the three partitions.
    for path in INPUT_CANDIDATES:
        if path.exists() and path.name.endswith("_validation.csv"):
            print(f"Input: {path}")
            return pd.read_csv(path, dtype=str, keep_default_na=False)

    parts = []
    for suffix in ("", "_review", "_rejected"):
        path = PROCESSED / f"financial_express_v9_4_3{suffix}.csv"
        if path.exists():
            print(f"Input partition: {path}")
            parts.append(pd.read_csv(path, dtype=str, keep_default_na=False))
    if not parts:
        raise FileNotFoundError(
            "No v9.4.3 validation/partition files found in data/processed. "
            "Run v9.4.3 first."
        )
    df = pd.concat(parts, ignore_index=True)
    if "normalized_url" in df.columns:
        df = df.drop_duplicates(subset=["normalized_url"], keep="last")
    elif "url" in df.columns:
        df = df.drop_duplicates(subset=["url"], keep="last")
    return df

def classify(row: pd.Series) -> dict:
    headline = text_of(row, "headline", "title")
    body = text_of(row, "article_text", "body", "text", "content")
    category = text_of(row, "category").lower()
    old_decision = text_of(row, "v9_4_3_decision", "v9_4_2_decision", "decision").lower()
    full = f"{headline}\n{body}"
    h = headline.lower()
    b = body.lower()

    bd_hits = matches(full, BD_INSTITUTIONS)
    market_hits = matches(h, MARKET_DIRECT)
    regulation_hits = matches(full, FINANCIAL_REGULATION)
    trade_hits = matches(full, TRADE_POLICY)
    macro_hits = matches(full, MACRO_STRONG)
    weak_hits = matches(full, WEAK_MACRO)
    sector_hits = {
        sector: matches(full, patterns)
        for sector, patterns in SECTOR_RULES.items()
    }
    headline_sector_hits = {
        sector: matches(h, patterns)
        for sector, patterns in SECTOR_RULES.items()
    }

    scope = "unclassified"
    decision = "Review"
    reason = "insufficient_topic_evidence"
    confidence = "low"
    sector = ""

    # 1) Direct DSE/capital-market news overrides incidental company mentions.
    if market_hits:
        scope, decision, reason, confidence = (
            "broad_market", "Accept", "direct_capital_market_topic", "high"
        )

    # 2) Direct financial-system regulation/policy.
    elif regulation_hits and bd_hits:
        scope, decision, reason, confidence = (
            "financial_regulation", "Accept", "bangladesh_financial_regulation", "high"
        )

    # 3) Trade-policy/export-access coverage.
    elif trade_hits and bd_hits:
        scope, decision, reason, confidence = (
            "trade_policy", "Accept", "bangladesh_trade_policy_or_export_rules", "high"
        )

    # 3b) Clearly nonfinancial stories should not be rescued by incidental
    # company, bank, or sector mentions in the article body.
    elif matches(h, NONFINANCIAL_TITLE) or matches(full, FOREIGN_OR_LOCAL_NOISE):
        scope, decision, reason, confidence = (
            "nonfinancial", "Reject", "nonfinancial_csr_foreign_or_local_anecdote", "high"
        )

    elif re.search(r"\\b(eco[- ]entrepreneurship|entrepreneurship|green business)\\b", h, re.I):
        scope, decision, reason, confidence = (
            "macroeconomic", "Review", "thematic_editorial_without_specific_market_or_policy_evidence", "low"
        )

    elif re.search(r"\\b(sri lanka|economic crisis)\\b", h, re.I):
        scope, decision, reason, confidence = (
            "macroeconomic", "Review", "political_or_official_claim_without_verified_macro_evidence", "low"
        )

    # 4) Sector-specific only when the headline establishes the sector topic,
    # or the headline names a concrete project/operator and the body corroborates.
    else:
        primary_sector = ""
        for candidate, hits in headline_sector_hits.items():
            if hits:
                primary_sector = candidate
                break

        rampal_power_story = (
            re.search(r"\b(rampal|power plant|power generation|grid synchronization|1320\s*mw)\b", h, re.I)
            and re.search(r"\b(bpdb|power plant|power generation|electricity|grid|mw|power sector)\b", b, re.I)
        )
        if rampal_power_story:
            primary_sector = "Fuel & Power"

        if primary_sector and sector_hits.get(primary_sector):
            sector = primary_sector
            scope, decision, reason, confidence = (
                "sector_specific", "Accept", f"primary_{primary_sector.lower()}_sector_topic", "high"
            )

        # 5) Strict macroeconomic stories: specific macro indicators, public
        # investment/development, or economy-wide business disruption.
        elif macro_hits and bd_hits:
            scope, decision, reason, confidence = (
                "macroeconomic", "Accept", "specific_bangladesh_macroeconomic_evidence", "medium"
            )

        # Political/business climate items may be macro even without a numeric
        # indicator, but only with named business institutions and clear impact.
        elif (
            re.search(r"\b(hartal|political stalemate|political unrest|business climate|manufacturing sector)\b", full, re.I)
            and re.search(r"\b(bgmea|bkmea|btma|fbcci|dcci|mcci|business|trade|production|manufacturing|investment)\b", full, re.I)
            and bd_hits
        ):
            scope, decision, reason, confidence = (
                "macroeconomic", "Accept", "economy_wide_business_climate_or_disruption", "medium"
            )

        # 6) Company/sector mentions without a direct research-panel subject.
        elif any(sector_hits.values()) and bd_hits:
            best_sector = next((s for s, hits in sector_hits.items() if hits), "")
            scope, decision, reason, confidence = (
                "other_company_specific", "Review",
                "sector_or_company_mentioned_but_primary_topic_not_established", "low"
            )
            sector = best_sector

        elif re.search(r"\b(nbfis?|non[- ]bank(?:ing)? financial institution|bangladesh bank|green fund|export development fund)\b", full, re.I):
            scope, decision, reason, confidence = (
                "financial_regulation", "Accept", "financial_system_policy_or_institution_development", "medium"
            )

        elif weak_hits:
            scope, decision, reason, confidence = (
                "possible_market_news", "Review", "only_generic_economic_or_financial_terms", "low"
            )

        elif matches(h, NONFINANCIAL_TITLE) or matches(full, FOREIGN_OR_LOCAL_NOISE):
            scope, decision, reason, confidence = (
                "nonfinancial", "Reject", "nonfinancial_csr_foreign_or_local_anecdote", "high"
            )

        elif re.search(r"\b(eco[- ]entrepreneurship|entrepreneurship|green business)\b", h, re.I):
            scope, decision, reason, confidence = (
                "macroeconomic", "Review", "thematic_editorial_without_specific_market_or_policy_evidence", "low"
            )

        elif re.search(r"\b(sri lanka|economic crisis)\b", h, re.I):
            scope, decision, reason, confidence = (
                "macroeconomic", "Review", "political_or_official_claim_without_verified_macro_evidence", "low"
            )

        elif re.search(r"\b(ADP|development projects?|project implementation|feasibility studies)\b", full, re.I):
            scope, decision, reason, confidence = (
                "macroeconomic", "Review", "public_development_project_topic_needs_impact_validation", "low"
            )

        else:
            scope, decision, reason, confidence = (
                "unclassified", "Review", "manual_validation_required", "low"
            )

    # Preserve date-integrity concerns independently from topical scope.
    mismatch = text_of(row, "date_mismatch").lower()
    date_validation = text_of(row, "date_validation").lower()
    if mismatch in {"true", "1", "yes"} or "mismatch" in date_validation:
        decision = "Review"
        reason += ";publication_date_mismatch_requires_validation"
        confidence = "low"

    # A very short/caption-like article is never promoted solely by keywords.
    try:
        body_length = int(float(text_of(row, "body_length") or 0))
    except ValueError:
        body_length = len(body)
    if body_length and body_length < 350 and decision == "Accept":
        decision = "Review"
        reason += ";short_body_requires_manual_validation"
        confidence = "low"

    return {
        "v9_4_4_decision": decision,
        "v9_4_4_reason": reason,
        "market_scope_v9_4_4": scope,
        "sector_v9_4_4": sector,
        "classification_confidence_v9_4_4": confidence,
        "bd_evidence_v9_4_4": json.dumps(bd_hits, ensure_ascii=False),
        "market_evidence_v9_4_4": json.dumps(market_hits, ensure_ascii=False),
        "financial_regulation_evidence_v9_4_4": json.dumps(regulation_hits, ensure_ascii=False),
        "trade_policy_evidence_v9_4_4": json.dumps(trade_hits, ensure_ascii=False),
        "macro_evidence_v9_4_4": json.dumps(macro_hits, ensure_ascii=False),
        "weak_macro_evidence_v9_4_4": json.dumps(weak_hits, ensure_ascii=False),
        "sector_evidence_v9_4_4": json.dumps(sector_hits, ensure_ascii=False),
        "previous_decision_input": old_decision,
        "classification_version": VERSION,
        "rule_version": RULE_VERSION,
    }

def main() -> int:
    PROCESSED.mkdir(parents=True, exist_ok=True)
    df = read_input()
    if df.empty:
        raise RuntimeError("Input dataset is empty.")

    # Normalize a few common column aliases without dropping source columns.
    if "headline" not in df.columns and "title" in df.columns:
        df["headline"] = df["title"]
    if "article_text" not in df.columns:
        for candidate in ("body", "text", "content"):
            if candidate in df.columns:
                df["article_text"] = df[candidate]
                break

    results = df.apply(classify, axis=1, result_type="expand")
    out = pd.concat([df.reset_index(drop=True), results.reset_index(drop=True)], axis=1)

    # Deterministic URL-level deduplication; preserve the last source row.
    key = "normalized_url" if "normalized_url" in out.columns else ("url" if "url" in out.columns else None)
    if key:
        before = len(out)
        out = out.drop_duplicates(subset=[key], keep="last").reset_index(drop=True)
        if len(out) != before:
            print(f"Deduplicated {before - len(out)} rows by {key}.")

    accepted = out[out["v9_4_4_decision"] == "Accept"].copy()
    review = out[out["v9_4_4_decision"] == "Review"].copy()
    rejected = out[out["v9_4_4_decision"] == "Reject"].copy()

    accepted.to_csv(OUT_ACCEPTED, index=False, encoding="utf-8-sig")
    review.to_csv(OUT_REVIEW, index=False, encoding="utf-8-sig")
    rejected.to_csv(OUT_REJECTED, index=False, encoding="utf-8-sig")
    out.to_csv(OUT_VALIDATION, index=False, encoding="utf-8-sig")

    transition = (
        out.groupby(["previous_decision_input", "v9_4_4_decision"], dropna=False)
        .size().reset_index(name="count")
    )
    transition.to_csv(OUT_TRANSITIONS, index=False, encoding="utf-8-sig")

    report_rows = [
        {"metric": "input_unique_articles", "value": len(out)},
        {"metric": "accepted", "value": len(accepted)},
        {"metric": "review", "value": len(review)},
        {"metric": "rejected", "value": len(rejected)},
    ]
    for scope, count in out["market_scope_v9_4_4"].value_counts(dropna=False).items():
        report_rows.append({"metric": f"scope::{scope}", "value": int(count)})
    for reason, count in out["v9_4_4_reason"].value_counts(dropna=False).items():
        report_rows.append({"metric": f"reason::{reason}", "value": int(count)})
    pd.DataFrame(report_rows).to_csv(OUT_REPORT, index=False, encoding="utf-8-sig")

    print("\n" + "=" * 75)
    print(f"FINANCIAL EXPRESS v{VERSION} OFFLINE REGRESSION")
    print("=" * 75)
    print(f"Unique input articles : {len(out)}")
    print(f"Accepted              : {len(accepted)}")
    print(f"Review                : {len(review)}")
    print(f"Rejected              : {len(rejected)}")
    print("\nMARKET SCOPE:")
    print(out["market_scope_v9_4_4"].value_counts(dropna=False).to_string())
    print("\nDECISION TRANSITIONS:")
    print(transition.to_string(index=False))
    print("\nOUTPUT FILES:")
    for path in (OUT_ACCEPTED, OUT_REVIEW, OUT_REJECTED, OUT_VALIDATION, OUT_REPORT, OUT_TRANSITIONS):
        print(f" - {path.relative_to(ROOT)}")
    print("\nIMPORTANT: This is an offline rule regression, not a coverage audit or full crawl.")
    print("Manually validate all new Accept decisions before scaling collection.")
    return 0

if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"\nERROR: {type(exc).__name__}: {exc}", file=sys.stderr)
        raise
