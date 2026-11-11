"""
Financial Express v9.4.5 — OFFLINE REGRESSION / AUDIT CORRECTION
----------------------------------------------------------------
Purpose:
- Reads the existing v9.4.4 validation CSV (179-article regression).
- Applies a small, auditable set of corrections based on the completed
  manual body audit.
- Does NOT crawl the web or modify v9.4.4 files.
- Preserves all original columns and adds v9.4.5 decision/scope/reason.
- Writes accepted, review, rejected, validation, transition and report CSVs.

Run from project root:
    python financial_express_v9_4_5_regression.py

This is a controlled regression correction layer, not a replacement for
the later archive coverage audit or human annotation.
"""

from pathlib import Path
import re
import sys
import pandas as pd


ROOT = Path(__file__).resolve().parent
INPUT = ROOT / "data" / "processed" / "financial_express_v9_4_4_validation.csv"
OUT_DIR = ROOT / "data" / "processed"
VERSION = "v9_4_5"

DECISION_COL = "v9_4_5_decision"
SCOPE_COL = "market_scope_v9_4_5"
REASON_COL = "v9_4_5_reason"


def norm(value):
    value = str(value or "").lower()
    value = value.replace("\\\\", "\\")
    value = re.sub(r"[^a-z0-9]+", " ", value)
    return re.sub(r"\s+", " ", value).strip()


# Exact headline overrides are deliberately explicit and reviewable.
# Values: (decision, scope, reason)
EXACT_OVERRIDES = {
    "where are the state owned banks heading to":
        ("Review", "possible_market_news", "opinion_about_state_owned_banks_manual_review"),
    "jewellery pawnbrokers charge sky high interest on borrowers in jhenidah":
        ("Review", "unclassified", "informal_jewellery_lending_not_formal_financial_regulation"),
    "anwar group unveils logo":
        ("Reject", "nonfinancial", "ordinary_corporate_logo_launch_not_market_relevant"),
    "prime bank clinch title":
        ("Reject", "nonfinancial", "sports_result_bank_name_is_club_name"),
    "sonali bank again atop in implementing apa":
        ("Reject", "nonfinancial", "government_apa_performance_ranking_not_financial_market_news"),
    "time for stock mkt re financing extended":
        ("Review", "broad_market", "direct_stock_market_refinancing_topic_but_body_too_short"),
    "another nbfi on the anvil":
        ("Review", "financial_regulation", "possible_financial_institution_development_needs_manual_confirmation"),
    "2014 carrying the baggage of past years political economic troubles":
        ("Review", "macroeconomic", "broad_year_end_commentary_keep_for_manual_relevance_check"),
    "benefits of integrating bbin sub regional power grid":
        ("Review", "sector_specific", "power_sector_topic_but_bangladesh_market_linkage_needs_confirmation"),
}


CAPITAL_MARKET_PATTERNS = [
    r"\bstock\s*mkt\b",
    r"\bstock\s*market\b",
    r"\bshare\s*market\b",
    r"\bcapital\s*market\b",
    r"\bsecurities\s+regulator\b",
    r"\brefinanc(?:e|ing)\b",
    r"\bipo\b",
    r"\bright\s+share\b",
    r"\bmarket\s+turnover\b",
    r"\bdse\b",
    r"\bcse\b",
]

SPORTS_CATEGORIES = {"sports"}
PHOTO_HEADLINE_PATTERNS = (
    r"^photo\s*:",
    r"^photo\b",
    r"^image\s*:",
)


def get_first(row, names, default=""):
    for name in names:
        if name in row.index:
            return row.get(name, default)
    return default


def main():
    if not INPUT.exists():
        print(f"ERROR: input file not found:\n{INPUT}")
        print("Expected the v9.4.4 validation CSV. No files were changed.")
        sys.exit(1)

    df = pd.read_csv(INPUT, dtype=str).fillna("")
    if df.empty:
        print("ERROR: input CSV contains no rows.")
        sys.exit(1)

    required = ["headline"]
    missing = [c for c in required if c not in df.columns]
    if missing:
        print("ERROR: missing required column(s):", ", ".join(missing))
        print("Available columns:", ", ".join(df.columns))
        sys.exit(1)

    # Preserve original v9.4.4 fields. Work only in new v9.4.5 columns.
    old_decision_col = next(
        (c for c in ("v9_4_4_decision", "decision_v9_4_4") if c in df.columns),
        None,
    )
    old_scope_col = next(
        (c for c in ("market_scope_v9_4_4", "v9_4_4_market_scope") if c in df.columns),
        None,
    )
    old_reason_col = next(
        (c for c in ("v9_4_4_reason", "reason_v9_4_4") if c in df.columns),
        None,
    )

    if old_decision_col is None:
        print("ERROR: could not find v9.4.4 decision column.")
        print("Available columns:", ", ".join(df.columns))
        sys.exit(1)

    df[DECISION_COL] = df[old_decision_col].astype(str)
    df[SCOPE_COL] = df[old_scope_col].astype(str) if old_scope_col else "unclassified"
    df[REASON_COL] = df[old_reason_col].astype(str) if old_reason_col else ""

    changes = []

    for idx, row in df.iterrows():
        headline = str(row.get("headline", ""))
        headline_key = norm(headline)
        category = norm(get_first(row, ["category", "section", "article_category"]))
        body_text = str(get_first(row, ["article_text", "body", "content", "article_body"]))
        body_length_raw = get_first(row, ["body_length"], "")
        try:
            body_length = int(float(body_length_raw))
        except (TypeError, ValueError):
            body_length = len(body_text.strip())

        old_decision = df.at[idx, DECISION_COL]
        old_scope = df.at[idx, SCOPE_COL]
        new_decision = old_decision
        new_scope = old_scope
        reason = df.at[idx, REASON_COL]

        # 1) No article body: never accept a caption or empty extraction.
        if body_length <= 0 or not body_text.strip():
            new_decision = "Reject"
            new_scope = "nonfinancial"
            reason = "empty_or_missing_article_body"
        # 2) Sports category overrides incidental bank/company-name matches.
        elif category in SPORTS_CATEGORIES:
            new_decision = "Reject"
            new_scope = "nonfinancial"
            reason = "sports_category_exclusion"
        # 3) Photo captions are not article-level evidence.
        elif any(re.search(p, headline, flags=re.I) for p in PHOTO_HEADLINE_PATTERNS):
            new_decision = "Reject"
            new_scope = "nonfinancial"
            reason = "photo_caption_not_article"
        # 4) Apply exact manual decisions from the body audit.
        elif headline_key in EXACT_OVERRIDES:
            new_decision, new_scope, reason = EXACT_OVERRIDES[headline_key]
        else:
            # 5) Recover direct capital-market scope for common abbreviations.
            text_for_scope = f"{headline}\n{body_text[:1200]}"
            if any(re.search(p, text_for_scope, flags=re.I) for p in CAPITAL_MARKET_PATTERNS):
                if new_scope in ("", "unclassified", "possible_market_news"):
                    new_scope = "broad_market"
                    if new_decision == "Reject":
                        # Do not automatically reverse a rejection based only
                        # on a phrase match; request manual review instead.
                        new_decision = "Review"
                        reason = "capital_market_phrase_found_manual_check"
                    elif new_decision == "Accept":
                        reason = reason or "capital_market_phrase_detected"
                    else:
                        reason = "capital_market_phrase_detected_body_requires_review"

        df.at[idx, DECISION_COL] = new_decision
        df.at[idx, SCOPE_COL] = new_scope
        df.at[idx, REASON_COL] = reason

        if old_decision != new_decision or old_scope != new_scope:
            changes.append({
                "headline": headline,
                "old_decision": old_decision,
                "new_decision": new_decision,
                "old_scope": old_scope,
                "new_scope": new_scope,
                "reason": reason,
            })

    # Outputs are new v9.4.5 files; v9.4.4 inputs remain untouched.
    accepted = df[df[DECISION_COL].str.lower() == "accept"].copy()
    review = df[df[DECISION_COL].str.lower() == "review"].copy()
    rejected = df[df[DECISION_COL].str.lower() == "reject"].copy()

    outputs = {
        f"financial_express_{VERSION}.csv": accepted,
        f"financial_express_{VERSION}_review.csv": review,
        f"financial_express_{VERSION}_rejected.csv": rejected,
        f"financial_express_{VERSION}_validation.csv": df,
        f"financial_express_{VERSION}_transitions.csv": pd.DataFrame(changes),
    }

    for filename, frame in outputs.items():
        frame.to_csv(OUT_DIR / filename, index=False, encoding="utf-8-sig")

    counts = df[DECISION_COL].value_counts().to_dict()
    scope_counts = df[SCOPE_COL].value_counts().to_dict()
    report = pd.DataFrame([
        {"metric": "input_rows", "value": len(df)},
        {"metric": "accepted", "value": counts.get("Accept", 0)},
        {"metric": "review", "value": counts.get("Review", 0)},
        {"metric": "rejected", "value": counts.get("Reject", 0)},
        {"metric": "changed_rows", "value": len(changes)},
        {"metric": "unique_headlines", "value": df["headline"].map(norm).nunique()},
    ])
    report.to_csv(OUT_DIR / f"financial_express_{VERSION}_regression_report.csv",
                  index=False, encoding="utf-8-sig")

    print("=" * 78)
    print("FINANCIAL EXPRESS v9.4.5 OFFLINE REGRESSION")
    print("=" * 78)
    print("Input:", INPUT)
    print("Rows:", len(df))
    print("Decision counts:", counts)
    print("Scope counts:", scope_counts)
    print("Changed rows:", len(changes))
    print("\nCreated:")
    for filename in outputs:
        print(" -", OUT_DIR / filename)
    print(" -", OUT_DIR / f"financial_express_{VERSION}_regression_report.csv")
    print("\nNo crawling performed. No v9.4.4 file overwritten.")
    print("Next: inspect v9.4.5 transitions and accepted/review partitions once.")


if __name__ == "__main__":
    main()
