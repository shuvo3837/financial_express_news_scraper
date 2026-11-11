
import json
import re
import unicodedata
from pathlib import Path

import pandas as pd
import financial_express_scraper_v9_4 as base


# ============================================================
# CONFIGURATION
# ============================================================

INPUT_DIR = Path("data/processed")
OUTPUT_DIR = Path("data/processed")

VERSION = "9.4.2"
RULE_VERSION = "9.4.2"

INPUT_FILES = [
    INPUT_DIR / "financial_express_v9_4.csv",
    INPUT_DIR / "financial_express_v9_4_review.csv",
    INPUT_DIR / "financial_express_v9_4_rejected.csv",
]

ACCEPTED_FILE = OUTPUT_DIR / "financial_express_v9_4_2.csv"
REVIEW_FILE = OUTPUT_DIR / "financial_express_v9_4_2_review.csv"
REJECTED_FILE = OUTPUT_DIR / "financial_express_v9_4_2_rejected.csv"
VALIDATION_FILE = OUTPUT_DIR / "financial_express_v9_4_2_validation.csv"
REPORT_FILE = OUTPUT_DIR / "financial_express_v9_4_2_regression_report.csv"


# ============================================================
# TEXT HELPERS
# ============================================================

def norm(value):
    return base.normalized_text(str(value or ""))


def hits(text, cues):
    return base.contains_v94(text or "", cues)


def has_any(text, cues):
    return bool(hits(text, cues))


def unique(items):
    return list(dict.fromkeys(items))


# ============================================================
# STRICT EVIDENCE CONFIGURATION
# ============================================================

# Geographic names and currency abbreviations are not sufficient
# independent Bangladesh evidence.
BD_CORE = [
    "bangladesh",
    "bangladeshi",
    "government of bangladesh",
    "bangladesh bank",
    "ministry of finance",
    "national board of revenue",
    "bangladesh securities and exchange commission",
    "bangladesh energy regulatory commission",
    "bangladesh power development board",
    "petrobangla",
    "bangladesh petroleum corporation",
    "bangladesh telecommunication regulatory commission",
]

BD_INSTITUTIONS_STRICT = [
    "bangladesh bank",
    "bangladesh securities and exchange commission",
    "dhaka stock exchange",
    "chittagong stock exchange",
    "bangladesh energy regulatory commission",
    "bangladesh power development board",
    "petrobangla",
    "bangladesh petroleum corporation",
    "bangladesh telecommunication regulatory commission",
    "national board of revenue",
    "ministry of finance",
]

LOCAL_EXCHANGE_FULL = [
    "dhaka stock exchange",
    "chittagong stock exchange",
    "bangladesh securities and exchange commission",
    "dse turnover",
    "dse index",
    "dsex",
    "ds30",
    "cse index",
]

# Direct market topics. "stock mkt" is included because it
# appears in the historical archive headlines.
DIRECT_MARKET_TITLE = [
    "stock market",
    "stock mkt",
    "share market",
    "capital market",
    "share price",
    "share prices",
    "stock price",
    "stock prices",
    "share trading",
    "stock trading",
    "market turnover",
    "market capitalisation",
    "market capitalization",
    "dse index",
    "dse turnover",
    "dsex",
    "ds30",
    "rights issue",
    "ipo",
    "mutual fund",
    "merchant bank",
    "brokerage house",
    "stockbroker",
    "securities market",
    "listed company",
    "listed companies",
]

MACRO_TITLE_CUES = [
    "gross domestic product",
    "gdp",
    "inflation",
    "foreign exchange reserve",
    "foreign reserves",
    "exchange rate",
    "remittance",
    "export earnings",
    "import payment",
    "current account",
    "balance of payments",
    "fiscal deficit",
    "monetary policy",
    "policy rate",
    "repo rate",
    "interest rate",
    "sovereign rating",
    "credit rating",
    "external debt",
    "public debt",
    "revenue collection",
    "budget deficit",
    "foreign direct investment",
    "fdi",
    "trade deficit",
    "trade balance",
    "economic growth",
    "economic crisis",
    "economic outlook",
    "economic slowdown",
]

FINANCIAL_POLICY_TITLE = [
    "fund for green industries",
    "green industries fund",
    "financial institution",
    "non-bank financial institution",
    "non banking financial institution",
    "nbfi",
    "banking sector",
    "financial sector",
    "bank capital",
    "bank liquidity",
    "bank merger",
    "loan restructuring",
    "loan rescheduling",
    "monetary policy",
    "interest rate",
    "foreign exchange reserve",
    "credit rating",
]

SECTOR_TITLE_CUES = {
    "Banking": [
        "banking sector",
        "commercial bank",
        "bank merger",
        "bank capital",
        "bank liquidity",
        "non-performing loan",
        "npl",
        "bank deposit",
        "bank loan",
    ],
    "Pharmaceuticals": [
        "pharmaceutical",
        "pharmaceuticals",
        "pharma industry",
        "drug manufacturer",
        "medicine manufacturer",
        "active pharmaceutical ingredient",
    ],
    "Telecommunication": [
        "telecommunication",
        "telecommunications",
        "mobile operator",
        "telecom operator",
        "mobile subscribers",
        "spectrum auction",
    ],
    "Fuel & Power": [
        "power sector",
        "power generation",
        "electricity generation",
        "power plant",
        "fuel sector",
        "natural gas",
        "oil refinery",
        "lng terminal",
        "energy sector",
        "power tariff",
        "electricity tariff",
    ],
    "Engineering": [
        "engineering industry",
        "engineering sector",
        "steel industry",
        "steel manufacturer",
        "cement industry",
        "shipbuilding",
        "industrial machinery",
        "rolling mill",
        "re-rolling mill",
    ],
}

FINANCIAL_CONTEXT_CUES = [
    "earnings",
    "profit",
    "profits",
    "revenue",
    "dividend",
    "financial results",
    "annual report",
    "quarterly results",
    "operating income",
    "investment",
    "loan",
    "lending",
    "deposit",
    "liquidity",
    "capital expenditure",
    "cash flow",
    "shareholding",
    "stake",
    "commercial operation",
    "production",
    "capacity",
    "tariff",
    "fund",
    "financing",
    "credit",
    "banking",
    "financial institution",
]

# Remove aliases that can create broad, ambiguous matches.
AMBIGUOUS_ALIASES = {
    "robi",
    "walton",
    "aci",
    "summit",
    "power grid",
    "br",
}


# ============================================================
# COMPANY MATCHING
# ============================================================

def match_target_companies(title, body):
    matches = []
    weak_matches = []

    for sector, companies in base.COMPANIES.items():
        for company, aliases in companies.items():

            strong_aliases = [
                alias for alias in aliases.get("strong", [])
                if norm(alias) not in AMBIGUOUS_ALIASES
            ]

            title_hits = hits(title, strong_aliases)

            # A body-only mention does not establish target-stock
            # relevance. It is retained as evidence for review.
            body_hits = hits(body, strong_aliases)

            if title_hits:
                matches.append({
                    "stock": company,
                    "sector": sector,
                    "headline_aliases": title_hits,
                    "strong_aliases": strong_aliases,
                })

            elif body_hits:
                weak_matches.append({
                    "stock": company,
                    "sector": sector,
                    "body_aliases": body_hits,
                })

    return matches, weak_matches


# ============================================================
# CLASSIFIER v9.4.2
# ============================================================

def classify_v942(article):

    title = article.get("headline", "") or ""
    body = article.get("article_text", "") or ""
    category = norm(article.get("category", ""))

    title_n = norm(title)
    body_n = norm(body)
    full = f"{title} {body}"

    company_matches, weak_matches = match_target_companies(
        title, body
    )

    bd_hits = hits(full, BD_CORE)
    institution_hits = hits(full, BD_INSTITUTIONS_STRICT)
    exchange_hits = hits(full, LOCAL_EXCHANGE_FULL)

    # Bangladesh linkage must not be established only by a city,
    # currency abbreviation or generic acronym.
    bd_link = bool(bd_hits or institution_hits or exchange_hits)

    title_market_hits = hits(title, DIRECT_MARKET_TITLE)
    body_market_hits = hits(body, DIRECT_MARKET_TITLE)

    title_macro_hits = hits(title, MACRO_TITLE_CUES)
    body_macro_hits = hits(body, base.MACRO_CUES)

    title_financial_hits = hits(title, FINANCIAL_CONTEXT_CUES)
    body_financial_hits = hits(body, FINANCIAL_CONTEXT_CUES)

    financial_context = bool(
        title_financial_hits or body_financial_hits
    )

    sector_title_hits = {
        sector: hits(title, cues)
        for sector, cues in SECTOR_TITLE_CUES.items()
    }
    sector_title_hits = {
        k: v for k, v in sector_title_hits.items() if v
    }

    sector_body_hits = {
        sector: hits(body, cues)
        for sector, cues in base.SECTOR_CUES.items()
    }
    sector_body_hits = {
        k: v for k, v in sector_body_hits.items() if v
    }

    category_excluded = (
        category in base.EXCLUDED_CATEGORIES
        or category.startswith(("sports ", "photo ", "photogallery "))
    )

    title_excluded = bool(
        hits(title, base.EXCLUDED_TITLE_CUES)
    )

    # 1. Target-company news:
    # The company must be identifiable from the headline.
    target_company = bool(
        company_matches and bd_link and financial_context
    )

    # 2. Direct market news:
    # Body-only DSE mentions cannot turn an unrelated corporate
    # story into broad-market news.
    direct_market = bool(title_market_hits and bd_link)

    # 3. Macroeconomic and financial-policy news.
    macroeconomic = bool(
        bd_link and (
            title_macro_hits
            or (
                institution_hits
                and body_macro_hits
                and financial_context
            )
        )
    )

    financial_policy = bool(
        bd_link
        and institution_hits
        and (
            hits(title, FINANCIAL_POLICY_TITLE)
            or (
                hits(title, ["fund", "financing", "loan", "nbfi"])
                and financial_context
            )
        )
    )

    # 4. Sector news:
    # Require sector relevance in the headline, not just an
    # incidental sector cue somewhere in the body.
    sector_specific = bool(
        bd_link
        and sector_title_hits
        and financial_context
    )

    # 5. Non-target listed-company / corporate news.
    # Kept separate from the 18 target stocks.
    other_company_specific = bool(
        bd_link
        and (
            category == "stock corporate"
            or (
                title_market_hits
                and not company_matches
            )
        )
        and financial_context
    )

    if category_excluded or title_excluded:
        scope = "nonfinancial_excluded"
        confidence = "low"
        reason = "Excluded non-financial category or headline"

    elif target_company:
        scope = "stock_specific"
        confidence = "high"
        reason = "Target company identified in headline with Bangladesh and financial evidence"

    elif direct_market:
        scope = "broad_market"
        confidence = "high" if exchange_hits else "medium"
        reason = "Direct Bangladesh capital-market headline evidence"

    elif financial_policy:
        scope = "macroeconomic"
        confidence = "medium"
        reason = "Bangladesh financial institution and financial-policy evidence"

    elif macroeconomic:
        scope = "macroeconomic"
        confidence = "medium"
        reason = "Bangladesh-linked macroeconomic evidence"

    elif sector_specific:
        scope = "sector_specific"
        confidence = "medium"
        reason = "Bangladesh-linked sector topic present in headline with financial context"

    elif other_company_specific:
        scope = "other_company_specific"
        confidence = "medium"
        reason = "Potential non-target listed-company or corporate news"

    elif title_market_hits and not bd_link:
        scope = "possible_market_news"
        confidence = "low"
        reason = "Direct market headline but independent Bangladesh linkage is missing"

    elif institution_hits and financial_context:
        scope = "possible_bangladesh_financial"
        confidence = "low"
        reason = "Bangladesh institution and financial context require further validation"

    elif weak_matches:
        scope = "possible_target_company"
        confidence = "low"
        reason = "Target-company name appears only in article body"

    else:
        scope = "unclassified"
        confidence = "low"
        reason = "Insufficient Bangladesh financial or market evidence"

    evidence = {
        "category": category,
        "strong_company_matches": company_matches,
        "body_only_company_matches": weak_matches,
        "bangladesh_cues": bd_hits,
        "institution_cues": institution_hits,
        "local_exchange_cues": exchange_hits,
        "headline_market_cues": title_market_hits,
        "body_market_cues": body_market_hits,
        "headline_macro_cues": title_macro_hits,
        "body_macro_cues": body_macro_hits,
        "headline_financial_cues": title_financial_hits,
        "body_financial_cues": body_financial_hits,
        "headline_sector_cues": sector_title_hits,
        "body_sector_cues": sector_body_hits,
        "independent_bangladesh_link": bd_link,
        "financial_context": financial_context,
        "category_excluded": category_excluded,
        "title_excluded": title_excluded,
    }

    matched_stocks = unique(
        [m["stock"] for m in company_matches]
    )
    matched_sectors = unique(
        [m["sector"] for m in company_matches]
    )

    if not matched_sectors and scope == "sector_specific":
        matched_sectors = list(sector_title_hits)

    score = (
        5 * len(company_matches)
        + 4 * len(exchange_hits)
        + 3 * len(title_market_hits)
        + 2 * len(title_macro_hits)
        + len(institution_hits)
        + len(title_financial_hits)
    )

    return {
        "stock": "; ".join(matched_stocks),
        "sector": "; ".join(matched_sectors),
        "market_scope": scope,
        "financial_score": score,
        "classification_confidence": confidence,
        "classification_evidence": json.dumps(
            evidence, ensure_ascii=False
        ),
        "bangladesh_link_strength": (
            "strong" if institution_hits or exchange_hits
            else "moderate" if bd_hits
            else "none"
        ),
        "market_evidence": "; ".join(
            unique(title_market_hits + body_market_hits)
        ),
        "sector_evidence": json.dumps(
            sector_title_hits, ensure_ascii=False
        ),
        "global_evidence": "",
        "v9_decision_reason": reason,
        "_has_bd": bd_link,
        "_category_excluded": category_excluded,
        "_title_excluded": title_excluded,
        "_company_financial": target_company,
        "_classification_evidence": evidence,
    }


# ============================================================
# DECISION ENGINE
# ============================================================

def decide_v942(article, classified):

    # Reuse the proven date, quality and length checks.
    if classified["_category_excluded"]:
        return "rejected", "Excluded non-financial category"

    if classified["_title_excluded"]:
        return "rejected", "Excluded non-financial headline"

    pub = base.v93.parse_date(article.get("date"))

    if not pub:
        return "review", "Publication date missing"

    if not base.v93.DATE_FROM <= pub <= base.v93.DATE_TO:
        return "review", "Publication date outside target window"

    listing = base.v93.parse_date(article.get("listing_date"))

    if listing and abs((pub - listing).days) > 1:
        return "review", "Publication/listing date mismatch"

    quality = article.get("quality_flag", "")

    if quality in {
        "missing_publication_date",
        "short_or_missing_body",
        "possible_caption_or_short_article",
    }:
        return "review", f"Article quality requires validation: {quality}"

    if len(base.v93.clean_text(article.get("headline", ""))) < 12:
        return "review", "Headline is too short"

    if len(base.v93.clean_text(article.get("article_text", ""))) < 120:
        return "review", "Article body is too short"

    scope = classified["market_scope"]
    confidence = classified["classification_confidence"]

    accepted_scopes = {
        "stock_specific",
        "broad_market",
        "macroeconomic",
        "sector_specific",
    }

    if (
        scope in accepted_scopes
        and classified["_has_bd"]
        and confidence in {"high", "medium"}
    ):
        return "accepted", f"Meets v{VERSION} {scope} rules"

    if scope in {
        "possible_market_news",
        "possible_bangladesh_financial",
        "possible_target_company",
        "other_company_specific",
    }:
        return "review", classified["v9_decision_reason"]

    return "rejected", "Insufficient Bangladesh financial/market relevance"


# ============================================================
# LOAD EXISTING 179 RECORDS
# ============================================================

def load_existing():

    frames = []

    for path in INPUT_FILES:
        if not path.exists():
            raise FileNotFoundError(path)

        df = pd.read_csv(path, dtype=str).fillna("")
        df["_source_file"] = path.name
        frames.append(df)

    combined = pd.concat(frames, ignore_index=True)

    if "normalized_url" in combined.columns:
        combined["_url_key"] = combined["normalized_url"].map(norm)
    else:
        combined["_url_key"] = combined["url"].map(
            base.normalize_url_v94
        )

    combined = combined.drop_duplicates(
        subset=["_url_key"], keep="last"
    )

    return combined


# ============================================================
# REGRESSION
# ============================================================

def main():

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    df = load_existing()

    print("=" * 75)
    print("FINANCIAL EXPRESS v9.4.2 OFFLINE REGRESSION")
    print("=" * 75)
    print("Unique input articles:", len(df))

    results = []

    for _, old in df.iterrows():

        article = old.to_dict()

        classified = classify_v942(article)
        decision, decision_reason = decide_v942(
            article, classified
        )

        row = old.to_dict()

        for field in [
            "stock",
            "sector",
            "market_scope",
            "financial_score",
            "classification_confidence",
            "classification_evidence",
            "bangladesh_link_strength",
            "market_evidence",
            "sector_evidence",
            "global_evidence",
            "v9_decision_reason",
        ]:
            row[field] = classified.get(field, "")

        row["classification_version"] = VERSION
        row["rule_version"] = RULE_VERSION
        row["v9_decision_reason"] = decision_reason
        row["decision_evidence"] = json.dumps(
            classified["_classification_evidence"],
            ensure_ascii=False
        )

        row["v9_4_2_decision"] = decision
        row["v9_4_2_reason"] = decision_reason

        old_decision = old.get("_source_file", "")
        if "review" in old_decision:
            old_status = "review"
        elif "rejected" in old_decision:
            old_status = "rejected"
        else:
            old_status = "accepted"

        row["previous_decision"] = old_status

        results.append(row)

    result = pd.DataFrame(results)

    accepted = result[
        result["v9_4_2_decision"] == "accepted"
    ].copy()

    review = result[
        result["v9_4_2_decision"] == "review"
    ].copy()

    rejected = result[
        result["v9_4_2_decision"] == "rejected"
    ].copy()

    # Remove internal helper columns from final datasets.
    internal = ["_source_file", "_url_key"]

    for frame in [result, accepted, review, rejected]:
        frame.drop(
            columns=internal,
            errors="ignore",
            inplace=True
        )

    accepted.to_csv(ACCEPTED_FILE, index=False, encoding="utf-8-sig")
    review.to_csv(REVIEW_FILE, index=False, encoding="utf-8-sig")
    rejected.to_csv(REJECTED_FILE, index=False, encoding="utf-8-sig")
    result.to_csv(VALIDATION_FILE, index=False, encoding="utf-8-sig")

    # Decision transition report.
    report = (
        result.groupby(
            ["previous_decision", "v9_4_2_decision"],
            dropna=False
        )
        .size()
        .reset_index(name="article_count")
    )

    report.to_csv(
        REPORT_FILE,
        index=False,
        encoding="utf-8-sig"
    )

    print("\nNEW DECISION COUNTS")
    print("Accepted:", len(accepted))
    print("Review:", len(review))
    print("Rejected:", len(rejected))
    print("Total:", len(result))

    print("\nNEW MARKET SCOPE COUNTS")
    print(result["market_scope"].value_counts().to_string())

    print("\nDECISION TRANSITIONS")
    print(report.to_string(index=False))

    print("\nOUTPUT FILES")
    print(ACCEPTED_FILE)
    print(REVIEW_FILE)
    print(REJECTED_FILE)
    print(VALIDATION_FILE)
    print(REPORT_FILE)

    assert len(result) == len(df), "Article count mismatch"
    assert (
        len(accepted) + len(review) + len(rejected)
        == len(result)
    ), "Decision partition mismatch"

    print("\nREGRESSION COMPLETED SUCCESSFULLY")


if __name__ == "__main__":
    main()
