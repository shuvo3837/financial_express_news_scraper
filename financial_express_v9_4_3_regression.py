"""Financial Express v9.4.3 offline regression classifier.

Reads the three v9.4 output partitions, reclassifies their unique URLs,
and writes isolated v9.4.3 regression outputs. It does not crawl the web
or modify v9.4/v9.4.2 files.
"""

import json
from pathlib import Path

import pandas as pd
import financial_express_scraper_v9_4 as base


# ============================================================
# CONFIGURATION
# ============================================================

INPUT_DIR = Path("data/processed")
OUTPUT_DIR = Path("data/processed")

VERSION = "9.4.3"
RULE_VERSION = "9.4.3"

INPUT_FILES = [
    INPUT_DIR / "financial_express_v9_4.csv",
    INPUT_DIR / "financial_express_v9_4_review.csv",
    INPUT_DIR / "financial_express_v9_4_rejected.csv",
]

ACCEPTED_FILE = OUTPUT_DIR / "financial_express_v9_4_3.csv"
REVIEW_FILE = OUTPUT_DIR / "financial_express_v9_4_3_review.csv"
REJECTED_FILE = OUTPUT_DIR / "financial_express_v9_4_3_rejected.csv"
VALIDATION_FILE = OUTPUT_DIR / "financial_express_v9_4_3_validation.csv"
REPORT_FILE = OUTPUT_DIR / "financial_express_v9_4_3_regression_report.csv"


# ============================================================
# TEXT HELPERS
# ============================================================

def norm(value):
    return base.normalized_text(str(value or ""))


def hits(text, cues):
    return base.contains_v94(str(text or ""), cues)


def unique(items):
    return list(dict.fromkeys(items))


def count_hits(text, cues):
    return len(hits(text, cues))


# ============================================================
# BANGLADESH / ECONOMIC EVIDENCE
# ============================================================

# Geographic names and currency abbreviations alone are deliberately
# excluded as independent Bangladesh evidence.
BD_CORE = [
    "bangladesh",
    "bangladeshi",
    "government of bangladesh",
    "bangladesh bank",
    "ministry of finance",
    "national board of revenue",
    "national board ofrevenue",
    "bangladesh securities and exchange commission",
    "bangladesh energy regulatory commission",
    "bangladesh power development board",
    "petrobangla",
    "bangladesh petroleum corporation",
    "bangladesh telecommunication regulatory commission",
]

# Acronyms are accepted as contextual evidence, not as automatic acceptance.
BD_INSTITUTIONS = [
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
    "bgmea",
    "bangladesh garment manufacturers and exporters association",
    "bkmea",
    "bangladesh knitwear manufacturers and exporters association",
    "btma",
    "bangladesh textile mills association",
    "fbcci",
    "federation of bangladesh chambers of commerce and industry",
    "dcci",
    "dhaka chamber of commerce and industry",
    "mcci",
    "metropolitan chamber of commerce and industry",
    "bangladesh trade and tariff commission",
    "competition commission of bangladesh",
    "planning commission of bangladesh",
]

LOCAL_EXCHANGE_CUES = [
    "dhaka stock exchange",
    "chittagong stock exchange",
    "bangladesh securities and exchange commission",
    "dse turnover",
    "dse index",
    "dsex",
    "ds30",
    "cse index",
]

DIRECT_MARKET_CUES = [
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

MACRO_CUES = [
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

TRADE_POLICY_CUES = [
    "world trade organization",
    "wto",
    "least developed country",
    "least developed countries",
    "ldc graduation",
    "ldc status",
    "geneva package",
    "duty free access",
    "duty-free access",
    "preferential market access",
    "trade preference",
    "trade agreement",
    "trade policy",
    "export policy",
    "import policy",
    "customs duty",
    "export tariff",
    "import tariff",
    "trade barrier",
    "trade negotiation",
    "bilateral trade",
    "multilateral trade",
    "export competitiveness",
    "bbin",
]

# These describe economy/business conditions. They are not accepted on their
# own: a Bangladesh link plus sufficient contextual evidence is still needed.
ECONOMIC_ACTIVITY_CUES = [
    "manufacturing sector",
    "manufacturing industry",
    "industrial production",
    "industrial output",
    "business environment",
    "business climate",
    "investment climate",
    "political unrest",
    "political stalemate",
    "production disruption",
    "infrastructure deficit",
    "infrastructure development",
    "power shortage",
    "energy shortage",
    "power supply",
    "energy supply",
    "capacity utilisation",
    "capacity utilization",
    "capacity expansion",
    "industrial investment",
    "private sector investment",
    "export sector",
    "textile sector",
    "garment industry",
    "business confidence",
    "industrial growth",
    "factory production",
    "manufacturing output",
    "production cost",
    "cost of production",
    "business activity",
    "economic activity",
]

# Split strong/contextual financial terms from generic activity words.
# Generic words such as production/capacity alone do not establish finance.
FINANCIAL_STRONG_CUES = [
    "earnings",
    "profit",
    "profits",
    "revenue",
    "dividend",
    "financial results",
    "annual report",
    "quarterly results",
    "operating income",
    "loan",
    "lending",
    "deposit",
    "liquidity",
    "capital expenditure",
    "cash flow",
    "shareholding",
    "stake",
    "financing",
    "credit",
    "banking",
    "financial institution",
    "investment",
    "tariff",
    "fund",
]

FINANCIAL_GENERIC_CUES = [
    "production",
    "capacity",
    "commercial operation",
    "price",
    "prices",
]

SECTOR_CUES = {
    "Banking": [
        "banking sector", "commercial bank", "bank merger",
        "bank capital", "bank liquidity", "non-performing loan",
        "npl", "bank deposit", "bank loan", "banking industry",
    ],
    "Pharmaceuticals": [
        "pharmaceutical", "pharmaceuticals", "pharma industry",
        "drug manufacturer", "medicine manufacturer",
        "active pharmaceutical ingredient", "api manufacturing",
    ],
    "Telecommunication": [
        "telecommunication", "telecommunications", "mobile operator",
        "telecom operator", "mobile subscribers", "spectrum auction",
        "mobile network",
    ],
    "Fuel & Power": [
        "power sector", "power generation", "electricity generation",
        "power plant", "fuel sector", "natural gas", "oil refinery",
        "lng terminal", "energy sector", "power tariff",
        "electricity tariff", "power grid", "sub-regional power grid",
        "gas transmission", "gas distribution",
    ],
    "Engineering": [
        "engineering industry", "engineering sector", "steel industry",
        "steel manufacturer", "cement industry", "shipbuilding",
        "industrial machinery", "rolling mill", "re-rolling mill",
        "capital machinery",
    ],
}

# Explicit sector terms in a headline are preferred. Body terms are retained
# as evidence but cannot alone create sector_specific classification.
SECTOR_TITLE_CUES = {
    "Banking": [
        "banking sector", "commercial bank", "bank merger",
        "bank capital", "bank liquidity", "non-performing loan",
        "npl", "bank deposit", "bank loan", "banking industry",
    ],
    "Pharmaceuticals": [
        "pharmaceutical", "pharmaceuticals", "pharma industry",
        "drug manufacturer", "medicine manufacturer",
        "active pharmaceutical ingredient", "api manufacturing",
    ],
    "Telecommunication": [
        "telecommunication", "telecommunications", "mobile operator",
        "telecom operator", "mobile subscribers", "spectrum auction",
        "mobile network",
    ],
    "Fuel & Power": [
        "power sector", "power generation", "electricity generation",
        "power plant", "fuel sector", "natural gas", "oil refinery",
        "lng terminal", "energy sector", "power tariff",
        "electricity tariff", "power grid", "sub-regional power grid",
    ],
    "Engineering": [
        "engineering industry", "engineering sector", "steel industry",
        "steel manufacturer", "cement industry", "shipbuilding",
        "industrial machinery", "rolling mill", "re-rolling mill",
        "capital machinery",
    ],
}

CORPORATE_CUES = [
    "corporate group",
    "business group",
    "company expansion",
    "factory expansion",
    "new production unit",
    "production facility",
    "manufacturing plant",
    "new factory",
    "commercial production",
    "company logo",
    "corporate logo",
    "industrial project",
]

GLOBAL_CUES = [
    "wall street", "new york stock exchange", "nasdaq",
    "s&p 500", "dow jones", "london stock exchange",
    "european central bank", "federal reserve", "bank of england",
    "reserve bank of india", "state bank of india",
    "pakistan stock exchange", "sri lanka", "nepal stock exchange",
    "saudi arabia", "united states", "u.s. economy", "eurozone",
    "global commodity prices", "brent crude", "wti",
]


# ============================================================
# TARGET COMPANY MATCHING
# ============================================================

# These aliases are too ambiguous to establish a target-company match.
# They remain visible through body/title evidence only if separately added
# to review logic; they are not used as strong company aliases here.
AMBIGUOUS_ALIASES = {
    "robi", "walton", "aci", "summit", "power grid", "br",
}


def match_target_companies(title, body):
    matches = []
    body_only_matches = []

    for sector, companies in base.COMPANIES.items():
        for company, aliases in companies.items():
            strong_aliases = [
                alias for alias in aliases.get("strong", [])
                if norm(alias) not in AMBIGUOUS_ALIASES
            ]

            title_hits = hits(title, strong_aliases)
            body_hits = hits(body, strong_aliases)

            if title_hits:
                matches.append({
                    "stock": company,
                    "sector": sector,
                    "headline_aliases": title_hits,
                    "body_aliases": body_hits,
                })
            elif body_hits:
                body_only_matches.append({
                    "stock": company,
                    "sector": sector,
                    "body_aliases": body_hits,
                })

    return matches, body_only_matches


# ============================================================
# CLASSIFIER v9.4.3
# ============================================================

def classify_v943(article):
    title = article.get("headline", "") or ""
    body = article.get("article_text", "") or ""
    category = norm(article.get("category", ""))

    full = f"{title} {body}"

    company_matches, body_only_matches = match_target_companies(
        title, body
    )

    bd_hits = hits(full, BD_CORE)
    institution_hits = hits(full, BD_INSTITUTIONS)
    exchange_hits = hits(full, LOCAL_EXCHANGE_CUES)

    # Institution abbreviations can establish a Bangladesh context, but
    # institution presence alone never makes an article acceptable.
    bd_link = bool(bd_hits or institution_hits or exchange_hits)

    title_market_hits = hits(title, DIRECT_MARKET_CUES)
    body_market_hits = hits(body, DIRECT_MARKET_CUES)

    title_macro_hits = hits(title, MACRO_CUES)
    body_macro_hits = hits(body, MACRO_CUES)

    title_trade_hits = hits(title, TRADE_POLICY_CUES)
    body_trade_hits = hits(body, TRADE_POLICY_CUES)

    title_economic_hits = hits(title, ECONOMIC_ACTIVITY_CUES)
    body_economic_hits = hits(body, ECONOMIC_ACTIVITY_CUES)

    title_financial_hits = hits(title, FINANCIAL_STRONG_CUES)
    body_financial_hits = hits(body, FINANCIAL_STRONG_CUES)
    body_generic_financial_hits = hits(body, FINANCIAL_GENERIC_CUES)

    # Strong financial context is distinct from generic operational words.
    # Two generic terms alone are not sufficient.
    financial_context = bool(
        title_financial_hits
        or body_financial_hits
        or (
            len(body_generic_financial_hits) >= 2
            and (institution_hits or bd_hits)
        )
    )

    title_sector_hits = {
        sector: hits(title, cues)
        for sector, cues in SECTOR_TITLE_CUES.items()
    }
    title_sector_hits = {
        sector: found
        for sector, found in title_sector_hits.items()
        if found
    }

    body_sector_hits = {
        sector: hits(body, cues)
        for sector, cues in SECTOR_CUES.items()
    }
    body_sector_hits = {
        sector: found
        for sector, found in body_sector_hits.items()
        if found
    }

    corporate_hits = hits(full, CORPORATE_CUES)

    global_hits = hits(full, GLOBAL_CUES)

    category_excluded = (
        category in base.EXCLUDED_CATEGORIES
        or category.startswith(("sports ", "photo ", "photogallery "))
    )
    title_excluded = bool(hits(title, base.EXCLUDED_TITLE_CUES))

    # 1. Target-company story: company in headline, independent BD context,
    # and at least one strong financial/business cue.
    target_company = bool(
        company_matches and bd_link and financial_context
    )

    # 2. Capital-market story: direct market topic in headline and BD context.
    direct_market = bool(title_market_hits and bd_link)

    # 3. Trade policy: explicit trade-policy topic and BD context. An
    # institution may provide BD context (e.g. WTO + Bangladesh in text).
    trade_policy = bool(
        bd_link and (title_trade_hits or body_trade_hits)
    )

    # 4. Macroeconomic/business-environment story. This captures articles
    # such as MCCI manufacturing reviews without accepting generic words.
    economic_context_count = len(unique(
        title_economic_hits + body_economic_hits
    ))
    macroeconomic = bool(
        bd_link and (
            title_macro_hits
            or body_macro_hits
            or (
                institution_hits
                and economic_context_count >= 2
            )
            or (
                bd_hits
                and economic_context_count >= 3
            )
        )
    )

    # 5. Sector story. Sector must be explicit in headline; a Bangladesh
    # context and financial/economic evidence are also required.
    title_sector_names = set(title_sector_hits)
    matching_body_sector = any(
        sector in body_sector_hits for sector in title_sector_names
    )
    sector_economic_context = bool(
        financial_context
        or title_macro_hits
        or body_macro_hits
        or title_trade_hits
        or body_trade_hits
        or economic_context_count >= 2
        or matching_body_sector
    )
    sector_specific = bool(
        bd_link and title_sector_hits and sector_economic_context
    )

    # 6. Other corporate stories are retained for manual review only.
    stock_corporate_category = category in {
        "stock corporate", "stock-corporate", "corporate",
        "corporate news",
    }
    other_company_specific = bool(
        bd_link
        and not target_company
        and (
            stock_corporate_category
            or (corporate_hits and financial_context)
        )
    )

    # 7. Ambiguous or incomplete signals go to review, not acceptance.
    possible_market = bool(title_market_hits and not bd_link)
    possible_financial = bool(
        institution_hits
        and (
            financial_context
            or title_macro_hits
            or body_macro_hits
            or economic_context_count >= 1
        )
    )
    possible_target = bool(body_only_matches)

    # Classification precedence matters: direct stock/market/sector signals
    # are more specific than broad macro or trade-policy signals.
    if category_excluded or title_excluded:
        scope = "nonfinancial_excluded"
        confidence = "low"
        reason = "Excluded non-financial category or headline"

    elif target_company:
        scope = "stock_specific"
        confidence = "high"
        reason = (
            "Target company identified in headline with independent "
            "Bangladesh and financial evidence"
        )

    elif direct_market:
        scope = "broad_market"
        confidence = "high" if exchange_hits else "medium"
        reason = "Direct Bangladesh capital-market headline evidence"

    elif sector_specific:
        scope = "sector_specific"
        confidence = "medium"
        reason = (
            "Bangladesh-linked target-sector topic in headline with "
            "financial or economic context"
        )

    elif trade_policy:
        scope = "trade_policy"
        confidence = "medium"
        reason = "Bangladesh-linked trade or trade-policy evidence"

    elif macroeconomic:
        scope = "macroeconomic"
        confidence = "medium"
        reason = "Bangladesh-linked macroeconomic or business-environment evidence"

    elif other_company_specific:
        scope = "other_company_specific"
        confidence = "low"
        reason = "Bangladesh corporate story outside confirmed target-company scope"

    elif possible_market:
        scope = "possible_market_news"
        confidence = "low"
        reason = "Direct market headline but independent Bangladesh linkage is missing"

    elif possible_financial:
        scope = "possible_bangladesh_financial"
        confidence = "low"
        reason = "Bangladesh institution and economic context require validation"

    elif possible_target:
        scope = "possible_target_company"
        confidence = "low"
        reason = "Target-company alias appears only in article body"

    elif global_hits and not bd_link:
        scope = "international_sector" if body_sector_hits else "global_macro"
        confidence = "low"
        reason = "International story without established Bangladesh linkage"

    else:
        scope = "unclassified"
        confidence = "low"
        reason = "Insufficient independent Bangladesh financial or economic evidence"

    if category_excluded or title_excluded:
        scope = "nonfinancial_excluded"
        confidence = "low"
        reason = "Excluded non-financial category or headline"

    evidence = {
        "category": category,
        "strong_company_matches": company_matches,
        "body_only_company_matches": body_only_matches,
        "bangladesh_cues": bd_hits,
        "institution_cues": institution_hits,
        "local_exchange_cues": exchange_hits,
        "headline_market_cues": title_market_hits,
        "body_market_cues": body_market_hits,
        "headline_macro_cues": title_macro_hits,
        "body_macro_cues": body_macro_hits,
        "headline_trade_policy_cues": title_trade_hits,
        "body_trade_policy_cues": body_trade_hits,
        "headline_economic_cues": title_economic_hits,
        "body_economic_cues": body_economic_hits,
        "headline_financial_cues": title_financial_hits,
        "body_financial_cues": body_financial_hits,
        "body_generic_financial_cues": body_generic_financial_hits,
        "headline_sector_cues": title_sector_hits,
        "body_sector_cues": body_sector_hits,
        "corporate_cues": corporate_hits,
        "global_cues": global_hits,
        "independent_bangladesh_link": bd_link,
        "financial_context": financial_context,
        "economic_context_count": economic_context_count,
        "category_excluded": category_excluded,
        "title_excluded": title_excluded,
    }

    matched_stocks = unique([m["stock"] for m in company_matches])
    matched_sectors = unique([m["sector"] for m in company_matches])

    # Sector-only stories do not identify a specific stock. Keep the sector
    # tag without pretending that it is a target-company match.
    if not matched_sectors and scope == "sector_specific":
        matched_sectors = list(title_sector_hits)

    score = (
        5 * len(company_matches)
        + 4 * len(exchange_hits)
        + 3 * len(title_market_hits)
        + 2 * len(title_macro_hits)
        + 2 * len(title_trade_hits)
        + len(institution_hits)
        + len(title_financial_hits)
        + economic_context_count
    )

    return {
        "stock": "; ".join(matched_stocks),
        "sector": "; ".join(matched_sectors),
        "market_scope": scope,
        "financial_score": score,
        "classification_confidence": confidence,
        "classification_evidence": json.dumps(evidence, ensure_ascii=False),
        "bangladesh_link_strength": (
            "strong" if institution_hits or exchange_hits
            else "moderate" if bd_hits
            else "none"
        ),
        "market_evidence": "; ".join(unique(
            title_market_hits + body_market_hits
        )),
        "sector_evidence": json.dumps(
            title_sector_hits or body_sector_hits,
            ensure_ascii=False,
        ),
        "global_evidence": "; ".join(global_hits),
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

def decide_v943(article, classified):
    if classified.get("_category_excluded"):
        return "rejected", "Excluded non-financial category"

    if classified.get("_title_excluded"):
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

    scope = classified.get("market_scope", "")
    confidence = classified.get("classification_confidence", "low")

    accepted_scopes = {
        "stock_specific",
        "broad_market",
        "sector_specific",
        "trade_policy",
        "macroeconomic",
    }

    if (
        scope in accepted_scopes
        and classified.get("_has_bd")
        and confidence in {"high", "medium"}
    ):
        return "accepted", f"Meets v{VERSION} {scope} evidence rules"

    review_scopes = {
        "possible_market_news",
        "possible_bangladesh_financial",
        "possible_target_company",
        "other_company_specific",
    }

    if scope in review_scopes:
        return "review", classified.get("v9_decision_reason", scope)

    if scope in {"global_macro", "international_sector"}:
        return "rejected", "International story without established Bangladesh linkage"

    return "rejected", "Insufficient Bangladesh financial/market relevance"


# ============================================================
# INPUT LOADING AND DEDUPLICATION
# ============================================================

def load_existing():
    frames = []

    for path in INPUT_FILES:
        if not path.exists():
            raise FileNotFoundError(
                f"Required v9.4 input file not found: {path}"
            )

        frame = pd.read_csv(path, dtype=str).fillna("")
        frame["_source_file"] = path.name
        frames.append(frame)

    combined = pd.concat(frames, ignore_index=True)

    if "url" not in combined.columns:
        raise ValueError("Input files do not contain a 'url' column")

    if "normalized_url" in combined.columns:
        combined["_url_key"] = combined["normalized_url"].map(
            lambda value: norm(value) if value else ""
        )
    else:
        combined["_url_key"] = combined["url"].map(
            base.normalize_url_v94
        )

    missing_keys = combined["_url_key"].eq("")
    if missing_keys.any():
        raise ValueError(
            f"Found {int(missing_keys.sum())} rows without a valid normalized URL"
        )

    duplicate_mask = combined.duplicated("_url_key", keep=False)
    if duplicate_mask.any():
        duplicate_rows = combined.loc[
            duplicate_mask, ["_url_key", "_source_file"]
        ]
        print("WARNING: duplicate URLs found across input partitions:")
        print(duplicate_rows.to_string(index=False))
        # Keep the last occurrence deterministically, matching the earlier
        # regression script's behaviour, but expose the count in the report.
        combined = combined.drop_duplicates(
            subset=["_url_key"], keep="last"
        )

    return combined.reset_index(drop=True)


def source_decision(source_file):
    name = str(source_file).lower()
    if "_review" in name:
        return "review"
    if "_rejected" in name:
        return "rejected"
    return "accepted"


# ============================================================
# REGRESSION RUNNER
# ============================================================

def main():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    df = load_existing()

    print("=" * 75)
    print(f"FINANCIAL EXPRESS v{VERSION} OFFLINE REGRESSION")
    print("=" * 75)
    print("Unique input articles:", len(df))
    print("Input files:")
    for path in INPUT_FILES:
        print(" -", path)

    results = []

    for _, old in df.iterrows():
        article = old.to_dict()

        classified = classify_v943(article)
        decision, decision_reason = decide_v943(article, classified)

        row = old.to_dict()

        output_fields = [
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
        ]
        for field in output_fields:
            row[field] = classified.get(field, "")

        row["classification_version"] = VERSION
        row["rule_version"] = RULE_VERSION
        row["v9_decision_reason"] = decision_reason
        row["decision_evidence"] = json.dumps(
            classified["_classification_evidence"],
            ensure_ascii=False,
        )

        row["v9_4_3_decision"] = decision
        row["v9_4_3_reason"] = decision_reason
        row["previous_decision"] = source_decision(
            old.get("_source_file", "")
        )

        results.append(row)

    result = pd.DataFrame(results)

    accepted = result[
        result["v9_4_3_decision"] == "accepted"
    ].copy()
    review = result[
        result["v9_4_3_decision"] == "review"
    ].copy()
    rejected = result[
        result["v9_4_3_decision"] == "rejected"
    ].copy()

    internal_columns = ["_source_file", "_url_key"]
    for frame in [result, accepted, review, rejected]:
        frame.drop(
            columns=internal_columns,
            errors="ignore",
            inplace=True,
        )

    # Write isolated v9.4.3 files only.
    accepted.to_csv(
        ACCEPTED_FILE, index=False, encoding="utf-8-sig"
    )
    review.to_csv(
        REVIEW_FILE, index=False, encoding="utf-8-sig"
    )
    rejected.to_csv(
        REJECTED_FILE, index=False, encoding="utf-8-sig"
    )
    result.to_csv(
        VALIDATION_FILE, index=False, encoding="utf-8-sig"
    )

    transition_report = (
        result.groupby(
            ["previous_decision", "v9_4_3_decision"],
            dropna=False,
        )
        .size()
        .reset_index(name="article_count")
    )

    transition_report.to_csv(
        REPORT_FILE,
        index=False,
        encoding="utf-8-sig",
    )

    print("\nNEW DECISION COUNTS")
    print("Accepted:", len(accepted))
    print("Review:", len(review))
    print("Rejected:", len(rejected))
    print("Total:", len(result))

    print("\nNEW MARKET SCOPE COUNTS")
    print(result["market_scope"].value_counts(dropna=False).to_string())

    print("\nDECISION TRANSITIONS")
    print(transition_report.to_string(index=False))

    print("\nOUTPUT FILES")
    for path in [
        ACCEPTED_FILE,
        REVIEW_FILE,
        REJECTED_FILE,
        VALIDATION_FILE,
        REPORT_FILE,
    ]:
        print(" -", path)

    assert len(result) == len(df), "Article count mismatch"
    assert (
        len(accepted) + len(review) + len(rejected) == len(result)
    ), "Decision partition mismatch"

    print("\nREGRESSION COMPLETED SUCCESSFULLY")
    print("No web crawling was performed.")
    print("Original v9.4 and v9.4.2 files were not modified.")


if __name__ == "__main__":
    main()
