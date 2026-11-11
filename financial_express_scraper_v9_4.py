#!/usr/bin/env python3
"""
Financial Express Bangladesh News Scraper v9.4
A conservative, auditable upgrade layer over the user's validated v9.3 scraper.

Keep financial_express_scraper_v9_3.py in the same directory.
Run from project root:
    python financial_express_scraper_v9_4.py

Default MODE='test'. Review the pilot outputs before changing MODE to 'full'.
v9.3 files are never modified.
"""
from __future__ import annotations

import importlib.util
import json
import re
import unicodedata
from datetime import date, datetime
from pathlib import Path
from urllib.parse import unquote, urljoin, urlparse, urlunparse

import pandas as pd

# ---------------- CONFIG ----------------
MODE = "test"  # Change to "full" only after reviewing test results.
CLASSIFICATION_VERSION = "9.4"
RULE_VERSION = "9.4.1"

# The base file supplies the already-tested archive discovery and extraction logic.
BASE_FILE = Path(__file__).with_name("financial_express_scraper_v9_3.py")
if not BASE_FILE.exists():
    raise FileNotFoundError(
        f"Missing {BASE_FILE.name}. Keep v9.3 and v9.4 in the same project folder."
    )

spec = importlib.util.spec_from_file_location("financial_express_scraper_v93_base", BASE_FILE)
v93 = importlib.util.module_from_spec(spec)
assert spec and spec.loader
import sys
sys.modules[spec.name] = v93
spec.loader.exec_module(v93)

# v9.4.1 HOTFIX:
# Preserve the original v9.3 function before runtime monkey-patching.
V93_MAKE_ROW = v93.make_row


# Inherit validated crawl window and test dates.
v93.MODE = MODE
v93.CLASSIFICATION_VERSION = CLASSIFICATION_VERSION
v93.RULE_VERSION = RULE_VERSION

ROOT = Path.cwd()
RAW = ROOT / "data" / "raw"
PROCESSED = ROOT / "data" / "processed"
CHECKPOINT = ROOT / "data" / "checkpoint"
for folder in (RAW, PROCESSED, CHECKPOINT):
    folder.mkdir(parents=True, exist_ok=True)

# Isolated v9.4 output paths.
v93.OUT_URLS = RAW / "financial_express_v9_4_urls.csv"
v93.OUT_ACCEPTED = PROCESSED / "financial_express_v9_4.csv"
v93.OUT_REVIEW = PROCESSED / "financial_express_v9_4_review.csv"
v93.OUT_REJECTED = PROCESSED / "financial_express_v9_4_rejected.csv"
v93.OUT_ERRORS = PROCESSED / "financial_express_v9_4_errors.csv"
v93.OUT_VALIDATION = PROCESSED / "financial_express_v9_4_validation.csv"
v93.OUT_CHECKPOINT = CHECKPOINT / "financial_express_v9_4_checkpoint.csv"
v93.OUT_STATE = CHECKPOINT / "financial_express_v9_4_state.csv"

# Add audit columns without dropping any v9.3 fields.
EXTRA_COLUMNS = [
    "classification_version", "rule_version", "normalized_url",
    "retry_count", "last_error", "decision_evidence",
]
for name in ("BASE_COLUMNS", "REVIEW_COLUMNS", "REJECT_COLUMNS"):
    old = list(getattr(v93, name))
    setattr(v93, name, old + [c for c in EXTRA_COLUMNS if c not in old])
v93.ERROR_COLUMNS = list(v93.ERROR_COLUMNS) + [
    "normalized_url", "retry_count", "last_error"
]
v93.STATE_COLUMNS = [
    "url", "normalized_url", "status", "updated_at", "detail",
    "retry_count", "last_error", "classification_version", "rule_version"
]
v93.VALIDATION_COLUMNS = list(v93.VALIDATION_COLUMNS) + [
    "normalized_url", "classification_version", "rule_version",
    "decision_evidence"
]

# ---------------- NORMALIZATION & MATCHING ----------------
def normalized_text(value: str) -> str:
    value = unicodedata.normalize("NFKC", value or "").casefold()
    value = value.replace("&", " and ")
    value = re.sub(r"[\u2018\u2019\u201c\u201d]", "'", value)
    value = re.sub(r"[\u2010-\u2015]", "-", value)
    value = re.sub(r"[^a-z0-9]+", " ", value)
    return re.sub(r"\s+", " ", value).strip()


def normalize_url_v94(url: str) -> str:
    absolute = urljoin(v93.ARCHIVE_BASE + "/", (url or "").strip())
    p = urlparse(absolute)
    host = p.netloc.lower().split("@")[-1]
    if host.startswith("www."):
        host = host[4:]
    if host not in {"today.thefinancialexpress.com.bd", "thefinancialexpress.com.bd"}:
        return ""
    path = unicodedata.normalize("NFC", unquote(p.path or "/"))
    path = re.sub(r"/print/?$", "", path.rstrip("/"))
    # Query strings and fragments are intentionally excluded from article identity.
    return urlunparse(("https", host, path, "", "", ""))


def contains_v94(text: str, terms: list[str]) -> list[str]:
    haystack = f" {normalized_text(text)} "
    found = []
    for term in terms:
        needle = f" {normalized_text(term)} "
        if needle.strip() and needle in haystack:
            found.append(term)
    return found


v93.normalize_url = normalize_url_v94


# Strong aliases require a distinctive company name or exchange ticker.
# Ambiguous short aliases are only supporting evidence and never establish BD linkage.
COMPANIES = {
    "Banking": {
        "BRAC Bank": {"strong": ["brac bank", "bracbank"], "weak": ["brac"]},
        "The City Bank": {"strong": ["the city bank", "city bank", "citybank"], "weak": []},
        "Eastern Bank": {"strong": ["eastern bank", "ebl"], "weak": []},
        "Dutch-Bangla Bank": {"strong": ["dutch bangla bank", "dutch-bangla bank", "dbbl"], "weak": []},
    },
    "Pharmaceuticals": {
        "Square Pharmaceuticals": {"strong": ["square pharmaceuticals", "square pharma", "squrpharma"], "weak": []},
        "Beximco Pharmaceuticals": {"strong": ["beximco pharmaceuticals", "beximco pharma"], "weak": ["beximco"]},
        "Renata": {"strong": ["renata limited", "renata"], "weak": []},
        "ACI": {"strong": ["aci limited", "aci formula", "aciformula"], "weak": ["aci"]},
    },
    "Telecommunication": {
        "Grameenphone": {"strong": ["grameenphone", "grameen phone"], "weak": []},
        "Robi Axiata": {"strong": ["robi axiata", "robi axi ata", "robi"], "weak": []},
    },
    "Fuel & Power": {
        "Titas Gas": {"strong": ["titas gas", "titasgas"], "weak": []},
        "Padma Oil": {"strong": ["padma oil", "padmaoil"], "weak": []},
        "Summit Power": {"strong": ["summit power", "sumitpower"], "weak": ["summit"]},
        "Power Grid": {"strong": ["power grid company of bangladesh", "power grid company", "powergrid"], "weak": ["power grid"]},
    },
    "Engineering": {
        "BSRM": {"strong": ["bangladesh steel re rolling mills", "bangladesh steel rerolling mills", "bsrm"], "weak": []},
        "Walton": {"strong": ["walton hi tech", "waltonhil", "walton"], "weak": []},
        "GPH Ispat": {"strong": ["gph ispat", "gphispat"], "weak": []},
        "Singer Bangladesh": {"strong": ["singer bangladesh", "singerbd"], "weak": ["singer"]},
    },
}

BD_STRONG = [
    "bangladesh", "bangladeshi", "government of bangladesh",
    "bangladesh bank", "ministry of finance", "national board of revenue",
    "bangladesh securities and exchange commission", "bangladesh energy regulatory commission",
    "bangladesh power development board", "petrobangla",
    "bangladesh petroleum corporation", "bangladesh telecommunication regulatory commission",
    "dhaka", "chittagong", "chattogram", "taka", "tk ",
]
BD_INSTITUTIONS = [
    "bangladesh bank", "bsec", "bangladesh securities and exchange commission",
    "dhaka stock exchange", "chittagong stock exchange", "dse", "dsex", "ds30",
    "cse", "btrc", "berc", "bpdb", "petrobangla", "bpc", "nbr",
    "ministry of finance", "power division", "board of investment",
]
MARKET_CUES = [
    "dhaka stock exchange", "chittagong stock exchange", "bangladesh securities and exchange commission",
    "dse turnover", "dse index", "dsex", "ds30", "cse index",
    "share price", "share prices", "stock price", "stock prices",
    "listed company", "listed companies", "capital market", "share market",
    "stock market", "rights issue", "ipo", "mutual fund", "merchant bank",
    "brokerage house", "stockbroker", "securities market", "market capitalisation",
    "market capitalization", "market turnover",
]
MACRO_CUES = [
    "gross domestic product", "gdp", "inflation", "foreign exchange reserve",
    "foreign reserves", "exchange rate", "remittance", "export earnings",
    "import payment", "current account", "balance of payments", "fiscal deficit",
    "monetary policy", "policy rate", "repo rate", "interest rate",
    "sovereign rating", "credit rating", "external debt", "public debt",
    "revenue collection", "budget deficit", "foreign direct investment",
    "fdi", "trade deficit", "trade balance", "economic growth",
]
FINANCE_CUES = [
    "banking", "bank loan", "non-performing loan", "npl", "deposit",
    "lending", "financial institution", "insurance", "microfinance",
    "liquidity", "defaulted loan", "earnings", "profit", "profits",
    "revenue", "dividend", "financial results", "annual report",
    "quarterly results", "operating income", "investment", "loan",
    "shareholding", "stake", "production", "capacity", "commercial operation",
    "tariff", "capital expenditure", "cash flow",
]
SECTOR_CUES = {
    "Banking": ["commercial bank", "banking sector", "bank sector", "bank loan",
                "bank deposit", "non-performing loan", "npl", "bank capital",
                "bank merger", "bank liquidity", "banking industry"],
    "Pharmaceuticals": ["pharmaceutical", "pharmaceuticals", "drug manufacturer",
                        "medicine manufacturer", "drug industry", "pharma industry",
                        "active pharmaceutical ingredient", "api manufacturing"],
    "Telecommunication": ["telecommunication", "telecommunications", "mobile operator",
                          "mobile network", "mobile phone operator", "telecom operator",
                          "mobile subscribers", "spectrum auction", "btrc"],
    "Fuel & Power": ["power generation", "power plant", "electricity generation",
                     "power sector", "fuel sector", "petroleum", "natural gas",
                     "gas transmission", "gas distribution", "lng terminal",
                     "liquefied natural gas", "oil refinery", "energy sector",
                     "power tariff", "electricity tariff", "petrobangla", "bpdb"],
    "Engineering": ["engineering industry", "engineering sector", "steel industry",
                    "steel manufacturer", "cement industry", "shipbuilding",
                    "industrial machinery", "capital machinery", "rolling mill",
                    "re-rolling mill"],
}
GLOBAL_CUES = [
    "wall street", "new york stock exchange", "nasdaq", "s&p 500", "dow jones",
    "london stock exchange", "european central bank", "federal reserve",
    "bank of england", "reserve bank of india", "state bank of india",
    "pakistan stock exchange", "sri lanka", "nepal stock exchange",
    "saudi arabia", "united states", "u.s. economy", "eurozone",
    "global commodity prices", "brent crude", "wti",
]
EXCLUDED_CATEGORIES = {
    "sports", "sport", "entertainment", "lifestyle", "photo", "photogallery",
    "prayer", "prayer-timings", "obituary",
}
EXCLUDED_TITLE_CUES = [
    "cricket", "football", "tennis", "sports", "prayer timings",
    "photo:", "pictured", "horoscope",
]


def classify_article_v94(article: dict) -> dict:
    title = article.get("headline", "") or ""
    body = article.get("article_text", "") or ""
    full = f"{title}. {body}"
    nt, nf = normalized_text(title), normalized_text(full)
    category = normalized_text(article.get("category", ""))
    company_matches = []
    weak_matches = []
    for sector, companies in COMPANIES.items():
        for company, aliases in companies.items():
            strong_hits = contains_v94(full, aliases["strong"])
            title_hits = contains_v94(title, aliases["strong"])
            weak_hits = contains_v94(full, aliases["weak"])
            if strong_hits:
                company_matches.append({
                    "stock": company, "sector": sector,
                    "strong_aliases": strong_hits, "headline_aliases": title_hits,
                })
            if weak_hits:
                weak_matches.append({"stock": company, "sector": sector, "aliases": weak_hits})

    bd_hits = contains_v94(full, BD_STRONG)
    institution_hits = contains_v94(full, BD_INSTITUTIONS)
    local_exchange_hits = contains_v94(full, [
        "dhaka stock exchange", "dse", "dsex", "ds30",
        "chittagong stock exchange", "cse",
        "bangladesh securities and exchange commission", "bsec",
    ])
    market_hits = contains_v94(full, MARKET_CUES)
    macro_hits = contains_v94(full, MACRO_CUES)
    finance_hits = contains_v94(full, FINANCE_CUES)
    global_hits = contains_v94(full, GLOBAL_CUES)
    sector_hits = {
        sec: contains_v94(full, cues)
        for sec, cues in SECTOR_CUES.items()
    }
    sector_hits = {k: v for k, v in sector_hits.items() if v}

    category_excluded = (
        category in EXCLUDED_CATEGORIES
        or category.startswith(("sports ", "photo ", "photogallery "))
    )
    title_excluded = bool(contains_v94(title, EXCLUDED_TITLE_CUES))

    # A company mention is not itself Bangladesh proof. A strong exact name
    # plus business/financial context can support company relevance, but only
    # if the article has a second Bangladesh-specific clue.
    bd_link = bool(bd_hits or institution_hits or local_exchange_hits)
    financial_context = bool(finance_hits or market_hits)
    company_financial = [
        m for m in company_matches
        if (m["headline_aliases"] and financial_context)
        or (not m["headline_aliases"] and financial_context and len(body) >= 250)
    ]
    # Require Bangladesh corroboration independent of the company match.
    stock_specific = bool(company_financial and bd_link)

    # Generic market terms need explicit local Bangladesh context.
    broad_market = bool(market_hits and bd_link)
    macroeconomic = bool(bd_hits and macro_hits)
    sector_institutional = bool(
        institution_hits or local_exchange_hits
        or contains_v94(full, ["ministry of power", "power division",
                               "ministry of industries", "bangladesh steel"])
    )
    sector_financial = bool(finance_hits or macro_hits or market_hits)
    sector_specific = bool(
        bd_link and sector_hits and sector_institutional and sector_financial
    )

    # Confidence: exact exchange/institution evidence is stronger than a
    # generic country-name mention.
    if stock_specific and not category_excluded and not title_excluded:
        scope, confidence, reason = (
            "stock_specific", "high" if any(m["headline_aliases"] for m in company_financial) else "medium",
            "Target-company alias plus independent Bangladesh and financial/market evidence"
        )
    elif broad_market and not category_excluded and not title_excluded:
        scope, confidence, reason = (
            "broad_market", "high" if local_exchange_hits else "medium",
            "Bangladesh-linked capital-market evidence"
        )
    elif macroeconomic and not category_excluded and not title_excluded:
        scope, confidence, reason = (
            "macroeconomic", "medium",
            "Bangladesh-specific macroeconomic indicator or policy evidence"
        )
    elif sector_specific and not category_excluded and not title_excluded:
        scope, confidence, reason = (
            "sector_specific", "medium",
            "Bangladesh sector evidence corroborated by institution and financial context"
        )
    elif global_hits and not bd_link:
        scope, confidence, reason = (
            "international_sector" if sector_hits else "global_macro",
            "low", "International story; Bangladesh linkage not established"
        )
    elif bd_link and (finance_hits or macro_hits or sector_hits or market_hits):
        scope, confidence, reason = (
            "possible_bangladesh_financial", "low",
            "Some local financial cues, but evidence is insufficient for automatic acceptance"
        )
    else:
        scope, confidence, reason = (
            "unclassified", "low",
            "Insufficient independent Bangladesh financial/market evidence"
        )

    if category_excluded or title_excluded:
        scope, confidence = "nonfinancial_excluded", "low"
        reason = "Non-financial section or headline exclusion rule"

    evidence = {
        "category": category,
        "strong_company_matches": company_matches,
        "weak_ambiguous_company_matches": weak_matches,
        "bangladesh_cues": bd_hits,
        "institution_cues": institution_hits,
        "local_exchange_cues": local_exchange_hits,
        "market_cues": market_hits,
        "macro_cues": macro_hits,
        "financial_cues": finance_hits,
        "sector_cues": sector_hits,
        "global_cues": global_hits,
        "independent_bangladesh_link": bd_link,
        "financial_context": financial_context,
        "category_excluded": category_excluded,
        "title_excluded": title_excluded,
    }
    score = (
        4 * len(company_financial) + 3 * len(local_exchange_hits)
        + 2 * len(macro_hits) + len(finance_hits)
        + sum(len(v) for v in sector_hits.values()) + 3 * bool(bd_link)
    )
    matched_stocks = list(dict.fromkeys(m["stock"] for m in company_financial))
    matched_sectors = list(dict.fromkeys(m["sector"] for m in company_financial))
    if not matched_sectors and scope == "sector_specific":
        matched_sectors = list(sector_hits)

    return {
        "stock": "; ".join(matched_stocks),
        "sector": "; ".join(matched_sectors),
        "market_scope": scope,
        "financial_score": score,
        "classification_confidence": confidence,
        "classification_evidence": json.dumps(evidence, ensure_ascii=False),
        "bangladesh_link_strength": (
            "strong" if institution_hits or local_exchange_hits
            else "moderate" if bd_hits else "none"
        ),
        "market_evidence": "; ".join(market_hits),
        "sector_evidence": json.dumps(sector_hits, ensure_ascii=False),
        "global_evidence": "; ".join(global_hits),
        "v9_decision_reason": reason,
        "_has_bd": bd_link,
        "_category_excluded": category_excluded,
        "_title_excluded": title_excluded,
        "_company_financial": bool(company_financial),
        "_classification_evidence": evidence,
    }


def decide_v94(article: dict, classified: dict) -> tuple[str, str]:
    if classified.get("_category_excluded"):
        return "rejected", f"Excluded non-financial section: {article.get('category', '')}"
    if classified.get("_title_excluded"):
        return "rejected", "Excluded non-financial headline signal"
    pub = v93.parse_date(article.get("date"))
    if not pub:
        return "review", "Publication date missing; archive/listing date is never substituted"
    if not v93.DATE_FROM <= pub <= v93.DATE_TO:
        return "review", f"Publication date outside target window: {pub.isoformat()}"
    listing = v93.parse_date(article.get("listing_date"))
    if listing and abs((pub - listing).days) > 1:
        return "review", "Publication/listing date mismatch; manual validation required"
    quality = article.get("quality_flag", "")
    if quality in {
        "missing_publication_date", "short_or_missing_body",
        "possible_caption_or_short_article",
    }:
        return "review", f"Article quality requires manual validation: {quality}"
    if len(v93.clean_text(article.get("headline", ""))) < 12:
        return "review", "Headline is too short"
    if len(v93.clean_text(article.get("article_text", ""))) < 120:
        return "review", "Extracted article body is too short"
    scope = classified.get("market_scope", "")
    confidence = classified.get("classification_confidence", "low")
    accepted_scopes = {"stock_specific", "broad_market", "macroeconomic", "sector_specific"}
    if scope in accepted_scopes and classified.get("_has_bd") and confidence in {"high", "medium"}:
        return "accepted", f"Meets v9.4 {scope} evidence rules"
    if scope in {"global_macro", "international_sector"}:
        return "review", "International/global story; Bangladesh linkage not established"
    if scope == "possible_bangladesh_financial":
        return "review", "Potential Bangladesh financial relevance; evidence needs human validation"
    return "rejected", "No sufficient independent Bangladesh financial/market relevance"


# ---------------- IDEMPOTENT OUTPUT & STATE ----------------
def append_rows_idempotent(path: Path, rows: list[dict], columns: list[str]) -> None:
    if not rows:
        return
    incoming = pd.DataFrame(rows)
    for col in columns:
        if col not in incoming.columns:
            incoming[col] = ""
    incoming = incoming[columns]
    if path.exists() and path.stat().st_size:
        try:
            old = pd.read_csv(path, dtype=str).fillna("")
            for col in columns:
                if col not in old.columns:
                    old[col] = ""
            old = old[columns]
            combined = pd.concat([old, incoming], ignore_index=True)
        except Exception:
            combined = incoming
    else:
        combined = incoming
    if "normalized_url" in combined.columns:
        key = combined["normalized_url"].astype(str)
    elif "url" in combined.columns:
        key = combined["url"].astype(str).map(normalize_url_v94)
    else:
        key = pd.Series(range(len(combined))).astype(str)
    combined["_dedupe_key"] = key
    # Keep the latest record for each normalized URL.
    combined = combined.drop_duplicates("_dedupe_key", keep="last").drop(columns="_dedupe_key")
    tmp = path.with_suffix(path.suffix + ".tmp")
    combined.to_csv(tmp, index=False, encoding="utf-8-sig")
    tmp.replace(path)


def load_state_v94() -> dict[str, dict]:
    frame = v93.read_csv(v93.OUT_STATE)
    if frame.empty or "url" not in frame.columns:
        return {}
    state = {}
    for _, row in frame.iterrows():
        key = row.get("normalized_url") or normalize_url_v94(row.get("url", ""))
        if key:
            state[key] = row.to_dict()
    return state


def make_row_v94(article: dict, classified: dict) -> dict:
    row = V93_MAKE_ROW(article, classified)
    row["normalized_url"] = normalize_url_v94(article.get("url", ""))
    row["classification_version"] = CLASSIFICATION_VERSION
    row["rule_version"] = RULE_VERSION
    row["decision_evidence"] = json.dumps(
        classified.get("_classification_evidence", {}), ensure_ascii=False
    )
    return row


def flush_v94(accepted, review, rejected, errors, states, validation):
    append_rows_idempotent(v93.OUT_ACCEPTED, accepted, v93.BASE_COLUMNS)
    append_rows_idempotent(v93.OUT_REVIEW, review, v93.REVIEW_COLUMNS)
    append_rows_idempotent(v93.OUT_REJECTED, rejected, v93.REJECT_COLUMNS)
    append_rows_idempotent(v93.OUT_ERRORS, errors, v93.ERROR_COLUMNS)
    append_rows_idempotent(v93.OUT_CHECKPOINT, accepted + review + rejected, v93.BASE_COLUMNS)
    append_rows_idempotent(v93.OUT_STATE, states, v93.STATE_COLUMNS)
    append_rows_idempotent(v93.OUT_VALIDATION, validation, v93.VALIDATION_COLUMNS)


def process_articles_v94(url_rows: list[dict]):
    state = load_state_v94()
    pending = []
    for row in url_rows:
        key = normalize_url_v94(row.get("url", ""))
        previous = state.get(key, {})
        # Re-run all existing records if classification version differs.
        if previous.get("status") in {"accepted", "review", "rejected"} and (
            previous.get("classification_version") == CLASSIFICATION_VERSION
        ):
            continue
        pending.append(row)

    print(f"\nArticle extraction: {len(pending)} pending / {len(url_rows)} discovered")
    accepted, review, rejected, errors, states, validation = [], [], [], [], [], []
    retry_counts = {}
    for key, item in state.items():
        try:
            retry_counts[key] = int(item.get("retry_count") or 0)
        except (TypeError, ValueError):
            retry_counts[key] = 0

    for index, item in enumerate(pending, 1):
        original_url = item["url"]
        key = normalize_url_v94(original_url)
        print(f"\n[{index}/{len(pending)}] {original_url}")
        try:
            # Preserve the discovered URL as identity even if the page's canonical
            # tag points to a differently encoded or normalized representation.
            article = v93.extract_article(
                original_url, item.get("listing_headline", ""),
                item.get("listing_date", ""), item.get("category", "")
            )
            article["url"] = original_url
            classified = classify_article_v94(article)
            decision, reason = decide_v94(article, classified)
            row = make_row_v94(article, classified)
            row["v9_decision_reason"] = reason

            validation.append({
                "url": original_url,
                "normalized_url": key,
                "listing_date": item.get("listing_date", ""),
                "category": item.get("category", ""),
                "publication_date": article.get("date", ""),
                "date_source": article.get("date_source", ""),
                "date_mismatch": row.get("date_mismatch", ""),
                "body_length": article.get("body_length", 0),
                "paragraph_count": article.get("paragraph_count", 0),
                "quality_flag": article.get("quality_flag", ""),
                "author_extraction_status": article.get("author_extraction_status", ""),
                "decision": decision,
                "reason": reason,
                "classification_version": CLASSIFICATION_VERSION,
                "rule_version": RULE_VERSION,
                "decision_evidence": row["decision_evidence"],
            })
            if decision == "accepted":
                accepted.append(row)
            elif decision == "review":
                row["review_reason"] = reason
                review.append(row)
            else:
                row["reject_reason"] = reason
                rejected.append(row)

            states.append({
                "url": original_url, "normalized_url": key,
                "status": decision,
                "updated_at": datetime.now().isoformat(timespec="seconds"),
                "detail": reason, "retry_count": retry_counts.get(key, 0),
                "last_error": "",
                "classification_version": CLASSIFICATION_VERSION,
                "rule_version": RULE_VERSION,
            })
            print(
                f"     -> {decision.upper()} | {article.get('date') or 'NO DATE'} | "
                f"{classified['market_scope']} | {article.get('quality_flag')} | "
                f"{article.get('headline', '')[:75]}"
            )
        except Exception as exc:
            count = retry_counts.get(key, 0) + 1
            retry_counts[key] = count
            err = v93.error_row(original_url, exc)
            err.update({
                "normalized_url": key, "retry_count": count,
                "last_error": str(exc)[:1000],
            })
            errors.append(err)
            # Error is not a final classified state; it remains retryable.
            states.append({
                "url": original_url, "normalized_url": key,
                "status": "error_retryable",
                "updated_at": datetime.now().isoformat(timespec="seconds"),
                "detail": str(exc)[:1000], "retry_count": count,
                "last_error": str(exc)[:1000],
                "classification_version": CLASSIFICATION_VERSION,
                "rule_version": RULE_VERSION,
            })
            print(f"     -> ERROR (retryable; attempt {count}): {exc}")

        if index % v93.CHECKPOINT_EVERY == 0:
            flush_v94(accepted, review, rejected, errors, states, validation)
            accepted.clear(); review.clear(); rejected.clear()
            errors.clear(); states.clear(); validation.clear()
            print("     [V9.4 CHECKPOINT SAVED]")
        if index < len(pending):
            v93.pause()

    flush_v94(accepted, review, rejected, errors, states, validation)


# Patch only the base module's runtime entry points.
v93.classify_article = classify_article_v94
v93.decide = decide_v94
v93.load_state = lambda: {
    key: value.get("status", "") for key, value in load_state_v94().items()
}
v93.make_row = make_row_v94
v93.flush = flush_v94
v93.process_articles = process_articles_v94
v93.append_rows = append_rows_idempotent


def main():
    print("=" * 72)
    print("FINANCIAL EXPRESS SCRAPER v9.4 — CONSERVATIVE CLASSIFICATION")
    print(f"Mode: {MODE.upper()}")
    print(f"Classification version: {CLASSIFICATION_VERSION} | Rules: {RULE_VERSION}")
    if MODE == "test":
        print("Test dates:", ", ".join(d.isoformat() for d in v93.TEST_DATES))
    elif MODE == "full":
        print(f"Full archive period: {v93.DATE_FROM} to {v93.DATE_TO}")
        print("WARNING: full crawl may take a long time.")
    else:
        raise ValueError("MODE must be 'test' or 'full'")

    print("v9.3 and earlier files are read-only; v9.4 writes isolated outputs.")
    url_rows = v93.discover_urls()
    if not url_rows:
        print("No URLs discovered. Check archive form/token/network.")
        return

    # Normalize and deduplicate discovery rows before processing.
    deduped = {}
    for row in url_rows:
        key = normalize_url_v94(row.get("url", ""))
        if key:
            deduped.setdefault(key, row)
    url_rows = list(deduped.values())
    pd.DataFrame(url_rows, columns=v93.URL_COLUMNS).to_csv(
        v93.OUT_URLS, index=False, encoding="utf-8-sig"
    )

    process_articles_v94(url_rows)

    accepted = v93.read_csv(v93.OUT_ACCEPTED)
    review = v93.read_csv(v93.OUT_REVIEW)
    rejected = v93.read_csv(v93.OUT_REJECTED)
    errors = v93.read_csv(v93.OUT_ERRORS)
    state = load_state_v94()
    counts = {}
    for row in state.values():
        status = row.get("status", "")
        counts[status] = counts.get(status, 0) + 1

    print("\n" + "=" * 72 + "\nV9.4 SUMMARY")
    print(f"URLs discovered: {len(url_rows)}")
    print(
        f"Latest state: Accepted {counts.get('accepted', 0)} | "
        f"Review {counts.get('review', 0)} | Rejected {counts.get('rejected', 0)} | "
        f"Retryable errors {counts.get('error_retryable', 0)}"
    )
    print(
        f"Output rows: Accepted {len(accepted)} | Review {len(review)} | "
        f"Rejected {len(rejected)} | Errors {len(errors)}"
    )
    if not accepted.empty and "market_scope" in accepted:
        print("\nAccepted scopes:\n", accepted["market_scope"].value_counts().to_string())
    print("\nInspect the v9.4 CSVs before enabling full mode:")
    for path in (
        v93.OUT_URLS, v93.OUT_ACCEPTED, v93.OUT_REVIEW, v93.OUT_REJECTED,
        v93.OUT_ERRORS, v93.OUT_VALIDATION, v93.OUT_CHECKPOINT, v93.OUT_STATE
    ):
        print(" ", path.relative_to(ROOT))


if __name__ == "__main__":
    main()
