#!/usr/bin/env python3
"""Financial Express Bangladesh News Scraper v9.1

Run from the project root:
    python financial_express_scraper_v9_1.py

Default MODE="test" checks three archive dates only. Validate the resulting
CSV files before changing MODE to "full".
"""
from __future__ import annotations

import hashlib
import json
import random
import re
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Iterable
from urllib.parse import urljoin, urlparse, urlunparse

import pandas as pd
import requests
from bs4 import BeautifulSoup
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

# ------------------------------- CONFIG ------------------------------------
ARCHIVE_BASE = "https://today.thefinancialexpress.com.bd"
MODE = "test"  # Change to "full" only after validating test outputs.
TEST_DATES = [date(2014, 1, 1), date(2015, 2, 15), date(2022, 8, 31)]
DATE_FROM = date(2014, 1, 1)
DATE_TO = date(2022, 8, 31)

REQUEST_TIMEOUT = 35
MAX_RETRIES = 4
DELAY_MIN_SECONDS = 2.0
DELAY_MAX_SECONDS = 4.0
CHECKPOINT_EVERY = 10
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/124.0.0.0 Safari/537.36"
)

ROOT = Path.cwd()
RAW = ROOT / "data" / "raw"
PROCESSED = ROOT / "data" / "processed"
CHECKPOINT = ROOT / "data" / "checkpoint"
for folder in (RAW, PROCESSED, CHECKPOINT):
    folder.mkdir(parents=True, exist_ok=True)

OUT_URLS = RAW / "financial_express_v9_1_urls.csv"
OUT_ACCEPTED = PROCESSED / "financial_express_v9_1.csv"
OUT_REVIEW = PROCESSED / "financial_express_v9_1_review.csv"
OUT_REJECTED = PROCESSED / "financial_express_v9_1_rejected.csv"
OUT_ERRORS = PROCESSED / "financial_express_v9_1_errors.csv"
OUT_VALIDATION = PROCESSED / "financial_express_v9_1_validation.csv"
OUT_CHECKPOINT = CHECKPOINT / "financial_express_v9_1_checkpoint.csv"
OUT_STATE = CHECKPOINT / "financial_express_v9_1_state.csv"

# The same 18-company working list and aliases from v9.
STOCKS = {
    "Banking": {
        "BRAC Bank": ["BRAC Bank", "BRACBANK"],
        "The City Bank": ["The City Bank", "City Bank", "CITYBANK"],
        "Eastern Bank": ["Eastern Bank", "EBL"],
        "Dutch-Bangla Bank": ["Dutch-Bangla Bank", "DBBL"],
    },
    "Pharmaceuticals": {
        "Square Pharmaceuticals": ["Square Pharmaceuticals", "SQURPHARMA"],
        "Beximco Pharmaceuticals": ["Beximco Pharmaceuticals", "Beximco Pharma", "BEXIMCO"],
        "Renata": ["Renata", "RENATA"],
        "ACI": ["ACI Limited", "ACIFORMULA"],
    },
    "Telecommunication": {
        "Grameenphone": ["Grameenphone", "Grameen Phone"],
        "Robi Axiata": ["Robi Axiata", "Robi", "ROBI"],
    },
    "Fuel & Power": {
        "Titas Gas": ["Titas Gas", "TITASGAS"],
        "Padma Oil": ["Padma Oil", "PADMAOIL"],
        "Summit Power": ["Summit Power", "SUMITPOWER"],
        "Power Grid": ["Power Grid Company", "Power Grid", "POWERGRID"],
    },
    "Engineering": {
        "BSRM": ["BSRM", "Bangladesh Steel Re-Rolling Mills"],
        "Walton": ["Walton", "WALTONHIL"],
        "GPH Ispat": ["GPH Ispat", "GPHISPAT"],
        "Singer Bangladesh": ["Singer Bangladesh", "SINGERBD"],
    },
}

BANGLADESH_CUES = [
    "bangladesh", "bangladeshi", "bangladesh bank",
    "government of bangladesh", "ministry of finance",
    "national board of revenue", "nbr",
    "bangladesh energy regulatory commission", "berc",
    "bangladesh power development board", "bpdb", "petrobangla",
    "bangladesh petroleum corporation", "bpc", "btrc",
    "bangladesh investment development authority", "bida",
]
LOCAL_MARKET_CUES = [
    "dhaka stock exchange", "dse", "chittagong stock exchange", "cse",
    "bangladesh securities and exchange commission", "bsec",
    "stock market", "capital market", "share market", "listed companies",
    "listed company", "share prices", "stock prices", "dse turnover",
    "dse index", "ds30", "dsex", "ipo", "rights issue", "mutual fund",
    "merchant bank", "brokerage house", "stockbroker", "securities market",
]
MACRO_CUES = [
    "gross domestic product", "gdp", "inflation", "foreign exchange reserve",
    "foreign reserves", "exchange rate", "taka", "remittance",
    "export earnings", "import payment", "current account",
    "balance of payments", "fiscal deficit", "monetary policy",
    "policy rate", "repo rate", "interest rate", "sovereign rating",
    "credit rating", "external debt", "public debt", "revenue collection",
    "budget deficit", "bangladesh bank",
]
FINANCIAL_CUES = [
    "bank", "banking", "loan", "lending", "deposit", "non-performing loan",
    "npl", "financial institution", "insurance", "microfinance", "credit",
    "liquidity", "defaulted loan", "interest rate",
]
SECTOR_CUES = {
    "Banking": [
        "commercial bank", "banking sector", "bank sector", "bank loan",
        "bank deposit", "non-performing loan", "npl", "bank capital",
        "bank merger", "bank liquidity", "banking industry",
    ],
    "Pharmaceuticals": [
        "pharmaceutical", "pharmaceuticals", "drug manufacturer",
        "medicine manufacturer", "drug industry", "pharma industry",
        "active pharmaceutical ingredient", "api manufacturing",
    ],
    "Telecommunication": [
        "telecommunication", "telecommunications", "mobile operator",
        "mobile network", "mobile phone operator", "telecom operator",
        "mobile subscribers", "spectrum auction", "btrc",
    ],
    "Fuel & Power": [
        "power generation", "power plant", "electricity generation",
        "power sector", "fuel sector", "petroleum", "natural gas",
        "gas transmission", "gas distribution", "lng terminal",
        "liquefied natural gas", "oil refinery", "energy sector",
        "power tariff", "electricity tariff", "petrobangla", "bpdb",
    ],
    "Engineering": [
        "engineering industry", "engineering sector", "steel industry",
        "steel manufacturer", "cement industry", "shipbuilding",
        "industrial machinery", "capital machinery", "engineering company",
        "rolling mill", "re-rolling mill",
    ],
}
GLOBAL_CUES = [
    "brent crude", "wti", "wall street", "new york stock exchange",
    "nasdaq", "s&p 500", "dow jones", "london stock exchange",
    "european central bank", "federal reserve", "bank of england",
    "reserve bank of india", "state bank of india",
    "pakistan stock exchange", "sri lanka", "nepal stock exchange",
    "nigerian", "nigeria", "saudi arabia", "united states",
    "u.s. economy", "eurozone", "global commodity prices",
    "world oil prices",
]
EXCLUDE_CUES = [
    "sports", "cricket", "football", "murder", "killed", "rape",
    "weather forecast", "horoscope",
]

BASE_COLUMNS = [
    "article_id", "date", "date_source", "listing_date", "date_mismatch",
    "date_validation", "headline", "author", "article_text", "url",
    "stock", "sector", "market_scope", "financial_score",
    "classification_confidence", "classification_evidence",
    "bangladesh_link_strength", "market_evidence", "sector_evidence",
    "global_evidence", "v9_decision_reason",
]
REVIEW_COLUMNS = BASE_COLUMNS + ["review_reason"]
REJECT_COLUMNS = BASE_COLUMNS + ["reject_reason"]
URL_COLUMNS = ["url", "listing_date", "category", "listing_headline"]
ERROR_COLUMNS = ["url", "error_type", "error_message", "attempted_at"]
STATE_COLUMNS = ["url", "status", "updated_at", "detail"]
VALIDATION_COLUMNS = [
    "url", "listing_date", "publication_date", "date_source",
    "date_mismatch", "body_length", "paragraph_count",
    "quality_flag", "decision", "reason",
]

# ------------------------------- HTTP -------------------------------------
def build_session() -> requests.Session:
    session = requests.Session()
    retry = Retry(total=0, connect=0, read=0, redirect=3, status=0)
    adapter = HTTPAdapter(max_retries=retry, pool_connections=10, pool_maxsize=10)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    session.headers.update({
        "User-Agent": USER_AGENT,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
    })
    return session

SESSION = build_session()

def fetch(url: str, method: str = "GET", **kwargs) -> requests.Response:
    last_error = None
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            response = SESSION.request(
                method, url, timeout=REQUEST_TIMEOUT, **kwargs
            )
            if response.status_code in (429, 500, 502, 503, 504):
                wait = min(60, 2 ** attempt + random.uniform(1, 4))
                print(
                    f"  HTTP {response.status_code}; retry "
                    f"{attempt}/{MAX_RETRIES} in {wait:.1f}s"
                )
                time.sleep(wait)
                last_error = requests.HTTPError(
                    f"HTTP {response.status_code}", response=response
                )
                continue
            response.raise_for_status()
            return response
        except requests.RequestException as exc:
            last_error = exc
            if attempt < MAX_RETRIES:
                wait = min(60, 2 ** attempt + random.uniform(1, 4))
                print(f"  Fetch retry {attempt}/{MAX_RETRIES}: {exc}")
                time.sleep(wait)
    raise last_error or RuntimeError("Unknown fetch error")

def pause():
    time.sleep(random.uniform(DELAY_MIN_SECONDS, DELAY_MAX_SECONDS))

# ------------------------------- HELPERS ----------------------------------
def normalize_url(url: str) -> str:
    absolute = urljoin(ARCHIVE_BASE + "/", (url or "").strip())
    parsed = urlparse(absolute)
    host = parsed.netloc.lower()
    if host not in {
        "today.thefinancialexpress.com.bd",
        "thefinancialexpress.com.bd",
        "www.thefinancialexpress.com.bd",
    }:
        return ""
    path = re.sub(r"/print/?$", "", parsed.path.rstrip("/"))
    return urlunparse(("https", host, path, "", "", ""))

def clean_text(value: str | None) -> str:
    return re.sub(r"\s+", " ", value or "").strip()

def contains_any(text: str, terms: Iterable[str]) -> list[str]:
    found = []
    low = text.lower()
    for term in terms:
        if re.search(
            r"(?<![a-z0-9])" + re.escape(term.lower()) + r"(?![a-z0-9])",
            low,
        ):
            found.append(term)
    return found

def parse_date(value: Any) -> date | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        try:
            return datetime.fromtimestamp(value).date()
        except Exception:
            return None
    raw = str(value).strip()
    if not raw:
        return None
    try:
        return datetime.fromisoformat(raw.replace("Z", "+00:00")).date()
    except Exception:
        pass
    for fmt in (
        "%Y-%m-%d", "%d %B %Y", "%B %d, %Y", "%d %b %Y",
        "%b %d, %Y", "%d-%m-%Y", "%d/%m/%Y", "%Y/%m/%d",
    ):
        try:
            return datetime.strptime(raw, fmt).date()
        except ValueError:
            continue
    return None

def article_id(url: str) -> str:
    return hashlib.sha1(url.encode("utf-8")).hexdigest()[:16]

def read_csv(path: Path) -> pd.DataFrame:
    if path.exists() and path.stat().st_size:
        try:
            return pd.read_csv(path, dtype=str).fillna("")
        except Exception:
            return pd.DataFrame()
    return pd.DataFrame()

def append_rows(path: Path, rows: list[dict], columns: list[str]) -> None:
    if not rows:
        return
    frame = pd.DataFrame(rows)
    for column in columns:
        if column not in frame.columns:
            frame[column] = ""
    frame[columns].to_csv(
        path,
        mode="a",
        header=not path.exists() or path.stat().st_size == 0,
        index=False,
        encoding="utf-8-sig",
    )

def error_row(url: str, exc: Exception) -> dict:
    return {
        "url": url,
        "error_type": type(exc).__name__,
        "error_message": str(exc)[:1000],
        "attempted_at": datetime.now().isoformat(timespec="seconds"),
    }

# ------------------------------- ARCHIVE DISCOVERY ------------------------
def get_archive_token(soup: BeautifulSoup) -> tuple[str, str]:
    form = None
    for candidate in soup.find_all("form"):
        if candidate.find("input", attrs={"name": "archdate"}):
            form = candidate
            break
    if form is None:
        raise RuntimeError("Archive form with input name='archdate' not found")

    token_tag = form.find("input", attrs={"name": "_token"})
    token = token_tag.get("value", "") if token_tag else ""
    if not token:
        meta = soup.find("meta", attrs={"name": "csrf-token"})
        token = meta.get("content", "") if meta else ""
    if not token:
        raise RuntimeError("CSRF _token not found in archive form")

    action = urljoin(ARCHIVE_BASE, form.get("action") or "/archive")
    return token, action

def archive_page_for(day: date) -> BeautifulSoup:
    landing = fetch(ARCHIVE_BASE + "/archive")
    landing_soup = BeautifulSoup(landing.text, "html.parser")
    token, action = get_archive_token(landing_soup)
    payload = {"_token": token, "archdate": day.strftime("%d-%m-%Y")}
    response = fetch(
        action,
        method="POST",
        data=payload,
        headers={"Referer": ARCHIVE_BASE + "/archive"},
    )
    return BeautifulSoup(response.text, "html.parser")

def is_probable_article_url(url: str, headline: str) -> bool:
    if not url or len(headline) < 8:
        return False
    parsed = urlparse(url)
    if parsed.netloc not in {
        "today.thefinancialexpress.com.bd",
        "thefinancialexpress.com.bd",
        "www.thefinancialexpress.com.bd",
    }:
        return False
    path = parsed.path.lower()
    blocked = (
        "/archive", "/search", "/category", "/author", "/tag",
        "/contact", "/about", "/privacy", "/terms", "/login",
    )
    if any(part in path for part in blocked):
        return False
    if path.endswith((".jpg", ".jpeg", ".png", ".gif", ".pdf", ".css", ".js")):
        return False
    return path.count("/") >= 2

def discover_archive_date(day: date) -> list[dict]:
    print(f"[ARCHIVE] {day.isoformat()}")
    soup = archive_page_for(day)
    found: dict[str, dict] = {}
    for anchor in soup.find_all("a", href=True):
        url = normalize_url(anchor["href"])
        headline = clean_text(anchor.get_text(" ", strip=True))
        if not is_probable_article_url(url, headline):
            continue
        category = urlparse(url).path.strip("/").split("/")[0]
        found.setdefault(url, {
            "url": url,
            "listing_date": day.isoformat(),
            "category": category,
            "listing_headline": headline,
        })
    print(f"  Article candidates: {len(found)}")
    return list(found.values())

def date_sequence(start: date, end: date):
    current = start
    while current <= end:
        yield current
        current += timedelta(days=1)

def discover_urls() -> list[dict]:
    days = (
        TEST_DATES
        if MODE == "test"
        else list(date_sequence(DATE_FROM, DATE_TO))
    )
    all_urls: dict[str, dict] = {}
    errors = []
    for index, day in enumerate(days, 1):
        try:
            for row in discover_archive_date(day):
                all_urls.setdefault(row["url"], row)
        except Exception as exc:
            print(f"  [ARCHIVE ERROR] {day}: {exc}")
            errors.append(error_row(
                f"{ARCHIVE_BASE}/archive/{day.isoformat()}", exc
            ))
        if index < len(days):
            pause()

    rows = list(all_urls.values())
    if rows:
        pd.DataFrame(rows, columns=URL_COLUMNS).to_csv(
            OUT_URLS, index=False, encoding="utf-8-sig"
        )
    append_rows(OUT_ERRORS, errors, ERROR_COLUMNS)
    print(
        f"\nURL discovery complete: {len(rows)} unique URLs "
        f"from {len(days)} archive dates"
    )
    print(f"Saved: {OUT_URLS.relative_to(ROOT)}")
    return rows

# ------------------------------- ARTICLE EXTRACTION -----------------------
MONTH_DATE_RE = re.compile(
    r"\b(?:January|February|March|April|May|June|July|August|September|"
    r"October|November|December)\s+\d{1,2},\s+\d{4}"
    r"(?:\s+\d{1,2}:\d{2}(?::\d{2})?)?\b",
    re.I,
)

def date_from_text(text: str) -> date | None:
    match = MONTH_DATE_RE.search(text or "")
    return parse_date(match.group(0)) if match else None

def extract_article(
    url: str,
    listing_headline: str = "",
    listing_date: str = "",
) -> dict:
    response = fetch(url)
    soup = BeautifulSoup(response.text, "html.parser")

    canonical = soup.find("link", rel="canonical")
    if canonical and canonical.get("href"):
        canonical_url = normalize_url(canonical["href"])
        if canonical_url:
            url = canonical_url

    container = soup.select_one("#post-content")
    title_tag = container.select_one("h1.single-heading") if container else None
    title_tag = title_tag or soup.select_one("h1.single-heading") or soup.find("h1")
    title = clean_text(title_tag.get_text(" ", strip=True)) if title_tag else ""

    pub_date = None
    date_source = ""
    author = ""
    body = ""
    paragraph_count = 0

    # Confirmed legacy site layout: date/byline paragraph inside #post-content.
    if container:
        paragraphs = container.find_all("p")
        date_index = None
        for index, paragraph in enumerate(paragraphs):
            text = clean_text(paragraph.get_text(" ", strip=True))
            match = MONTH_DATE_RE.search(text)
            if match:
                pub_date = parse_date(match.group(0))
                date_source = "post_content_byline"
                date_index = index
                before_date = text[:match.start()].strip(" |:-")
                if "|" in before_date:
                    author = clean_text(before_date.split("|", 1)[0])
                break

        if date_index is not None:
            body_parts = []
            for paragraph in paragraphs[date_index + 1:]:
                text = clean_text(paragraph.get_text(" ", strip=True))
                if len(text) >= 25:
                    body_parts.append(text)
            body = clean_text(" ".join(body_parts))
            paragraph_count = len(body_parts)

    def meta(attr: str, value: str) -> str:
        tag = soup.find("meta", attrs={attr: value})
        return clean_text(tag.get("content")) if tag and tag.get("content") else ""

    # JSON-LD fallback, for newer templates.
    if not pub_date:
        for script_tag in soup.find_all(
            "script", attrs={"type": "application/ld+json"}
        ):
            try:
                raw = json.loads(script_tag.string or script_tag.get_text())
            except Exception:
                continue
            stack = raw if isinstance(raw, list) else [raw]
            while stack:
                obj = stack.pop()
                if isinstance(obj, list):
                    stack.extend(obj)
                elif isinstance(obj, dict):
                    types = obj.get("@type", [])
                    types = [types] if isinstance(types, str) else types
                    if any("Article" in str(item) for item in types):
                        pub_date = parse_date(
                            obj.get("datePublished") or obj.get("dateCreated")
                        )
                        if pub_date:
                            date_source = "jsonld"
                            break
                    if obj.get("@graph"):
                        stack.append(obj["@graph"])
            if pub_date:
                break

    if not pub_date:
        for attr, value, label in [
            ("property", "article:published_time", "meta_article_published"),
            ("name", "pubdate", "meta_pubdate"),
            ("name", "publishdate", "meta_publishdate"),
            ("name", "date", "meta_date"),
        ]:
            parsed = parse_date(meta(attr, value))
            if parsed:
                pub_date, date_source = parsed, label
                break

    # Body fallback: paragraphs from the known content container first.
    if len(body) < 120:
        selectors = [
            "#post-content", "article", ".article-content", ".post-content",
            ".content-details", ".details-content", ".story-content",
            ".entry-content", "main",
        ]
        for selector in selectors:
            for node in soup.select(selector):
                clone = BeautifulSoup(str(node), "html.parser")
                for junk in clone.select(
                    "script,style,nav,footer,header,aside,.related,"
                    ".social-share,.advertisement,.breadcrumb,.share,.comments"
                ):
                    junk.decompose()
                paragraph_texts = [
                    clean_text(p.get_text(" ", strip=True))
                    for p in clone.find_all("p")
                ]
                candidate_parts = [
                    text for text in paragraph_texts
                    if len(text) >= 35 and not date_from_text(text)
                ]
                candidate = clean_text(" ".join(candidate_parts))
                if len(candidate) > len(body):
                    body = candidate
                    paragraph_count = len(candidate_parts)

    if not author:
        author = meta("name", "author") or meta("property", "article:author")
        if not author:
            author_tag = soup.select_one(".author, .article-author, .byline")
            author = (
                clean_text(author_tag.get_text(" ", strip=True))
                if author_tag else ""
            )

    quality_flag = "normal"
    if not pub_date:
        quality_flag = "missing_publication_date"
    elif len(body) < 500 and paragraph_count <= 1:
        quality_flag = "possible_caption_or_short_item"
    elif len(body) < 120:
        quality_flag = "short_or_missing_body"

    return {
        "date": pub_date.isoformat() if pub_date else "",
        "date_source": date_source or "missing_publication_date",
        "listing_date": listing_date,
        "headline": title or listing_headline,
        "author": author,
        "article_text": body,
        "url": url,
        "body_length": len(body),
        "paragraph_count": paragraph_count,
        "quality_flag": quality_flag,
    }

# ------------------------------- CLASSIFIER (V9 LOGIC) ---------------------
def classify_article(article: dict) -> dict:
    title = clean_text(article.get("headline", ""))
    body = clean_text(article.get("article_text", ""))
    full = f"{title}. {body}"

    stock_hits = []
    headline_stock_hits = []
    for sector_name, companies in STOCKS.items():
        for stock_name, aliases in companies.items():
            if contains_any(full, aliases):
                stock_hits.append((stock_name, sector_name))
            if contains_any(title, aliases):
                headline_stock_hits.append((stock_name, sector_name))

    market_hits = contains_any(full, LOCAL_MARKET_CUES)
    bd_hits = contains_any(full, BANGLADESH_CUES)
    macro_hits = contains_any(full, MACRO_CUES)
    global_hits = contains_any(full, GLOBAL_CUES)
    financial_hits = contains_any(full, FINANCIAL_CUES)

    sector_hits = {}
    for sector_name, cues in SECTOR_CUES.items():
        hits = contains_any(full, cues)
        title_hits = contains_any(title, cues)
        if title_hits or len(hits) >= 2:
            sector_hits[sector_name] = hits

    has_bd = bool(bd_hits or market_hits or stock_hits)
    strength = (
        "strong"
        if market_hits or headline_stock_hits
        or "bangladesh" in [item.lower() for item in bd_hits]
        else "moderate" if has_bd else "none"
    )

    matched_stocks = list(dict.fromkeys(item[0] for item in stock_hits))
    matched_sectors = list(dict.fromkeys(item[1] for item in stock_hits))
    if not matched_sectors:
        matched_sectors = list(sector_hits)

    score = (
        3 * len(market_hits) + 3 * len(stock_hits)
        + 2 * len(macro_hits) + 2 * len(financial_hits)
        + sum(len(items) for items in sector_hits.values())
    )

    if stock_hits:
        scope = "stock_specific"
        confidence = "high" if headline_stock_hits else "medium"
        reason = "Target listed-company alias matched"
    elif market_hits and has_bd:
        scope, confidence = "broad_market", "high"
        reason = "Explicit local exchange/capital-market evidence"
    elif has_bd and macro_hits:
        scope = "macroeconomic"
        confidence = "high" if bd_hits else "medium"
        reason = "Bangladesh-linked macroeconomic/financial evidence"
    elif has_bd and sector_hits:
        scope, confidence = "sector_specific", "medium"
        reason = "Bangladesh-linked target-sector evidence"
    elif global_hits and not has_bd:
        scope = "international_sector" if sector_hits else "global_macro"
        confidence, reason = "low", "International story without strong Bangladesh linkage"
    elif has_bd and (financial_hits or score > 0):
        scope, confidence = "macroeconomic", "low"
        reason = "Possible Bangladesh financial relevance; category ambiguous"
    else:
        scope, confidence = "unclassified", "low"
        reason = "Insufficient Bangladesh financial/market evidence"

    evidence = {
        "stock_hits": matched_stocks,
        "headline_stock_hits": list(dict.fromkeys(
            item[0] for item in headline_stock_hits
        )),
        "bangladesh_hits": bd_hits,
        "market_hits": market_hits,
        "macro_hits": macro_hits,
        "sector_hits": sector_hits,
        "global_hits": global_hits,
        "financial_hits": financial_hits,
    }
    return {
        "stock": "; ".join(matched_stocks),
        "sector": "; ".join(matched_sectors),
        "market_scope": scope,
        "financial_score": score,
        "classification_confidence": confidence,
        "classification_evidence": json.dumps(evidence, ensure_ascii=False),
        "bangladesh_link_strength": strength,
        "market_evidence": "; ".join(market_hits),
        "sector_evidence": json.dumps(sector_hits, ensure_ascii=False),
        "global_evidence": "; ".join(global_hits),
        "v9_decision_reason": reason,
        "_has_bd": has_bd,
    }

def decide(article: dict, classification: dict) -> tuple[str, str]:
    publication_date = parse_date(article.get("date"))
    if not publication_date:
        return "review", "Publication date missing; listing date is not substituted"
    if not (DATE_FROM <= publication_date <= DATE_TO):
        return "review", (
            f"Publication date outside target window: {publication_date.isoformat()}"
        )
    if (
        len(clean_text(article.get("headline", ""))) < 12
        or len(clean_text(article.get("article_text", ""))) < 120
    ):
        return "review", "Headline or extracted article body is too short"
    if article.get("quality_flag") == "possible_caption_or_short_item":
        return "review", "Possible photo caption/short item; manual validation required"

    combined = (
        article.get("headline", "") + " " + article.get("article_text", "")
    ).lower()
    if (
        any(term in combined for term in EXCLUDE_CUES)
        and classification["financial_score"] < 3
    ):
        return "rejected", "Likely non-financial/non-target content"

    if classification["market_scope"] in {
        "stock_specific", "broad_market", "macroeconomic", "sector_specific"
    }:
        if (
            classification["_has_bd"]
            and classification["classification_confidence"] != "low"
        ):
            return "accepted", "Meets v9 Bangladesh financial relevance rules"
        return "review", "Bangladesh relevance/confidence needs manual validation"

    if classification["market_scope"] in {"global_macro", "international_sector"}:
        return "review", "International/global story; Bangladesh linkage not established"
    if classification["_has_bd"] and classification["financial_score"] > 0:
        return "review", "Possible Bangladesh financial relevance; manual classification needed"
    return "rejected", "No sufficient Bangladesh financial/market relevance"

# ------------------------------- PROCESSING / STORAGE ----------------------
def load_state() -> dict[str, str]:
    frame = read_csv(OUT_STATE)
    if frame.empty or not {"url", "status"}.issubset(frame.columns):
        return {}
    return dict(zip(frame["url"], frame["status"]))

def make_row(article: dict, classification: dict) -> dict:
    row = {
        key: article.get(key, "")
        for key in (
            "date", "date_source", "listing_date", "headline",
            "author", "article_text", "url",
        )
    }
    row.update({
        "article_id": article_id(article.get("url", "")),
        "date_mismatch": "",
        "date_validation": (
            "valid_window" if article.get("date")
            else "missing_publication_date"
        ),
    })
    article_date = parse_date(article.get("date"))
    archive_date = parse_date(article.get("listing_date"))
    if article_date and archive_date and abs((article_date - archive_date).days) > 1:
        row["date_mismatch"] = "True"
        row["date_validation"] = "publication_listing_date_mismatch"
    row.update({
        key: value for key, value in classification.items()
        if not key.startswith("_")
    })
    return row

def flush(
    accepted: list[dict],
    review: list[dict],
    rejected: list[dict],
    errors: list[dict],
    state_rows: list[dict],
    validation: list[dict],
):
    append_rows(OUT_ACCEPTED, accepted, BASE_COLUMNS)
    append_rows(OUT_REVIEW, review, REVIEW_COLUMNS)
    append_rows(OUT_REJECTED, rejected, REJECT_COLUMNS)
    append_rows(OUT_ERRORS, errors, ERROR_COLUMNS)
    append_rows(OUT_CHECKPOINT, accepted + review + rejected, BASE_COLUMNS)
    append_rows(OUT_STATE, state_rows, STATE_COLUMNS)
    append_rows(OUT_VALIDATION, validation, VALIDATION_COLUMNS)

def process_articles(url_rows: list[dict]):
    state = load_state()
    pending = [
        row for row in url_rows
        if state.get(row["url"]) not in {"accepted", "review", "rejected"}
    ]
    print(f"\nArticle extraction: {len(pending)} pending / {len(url_rows)} discovered")

    accepted, review, rejected = [], [], []
    errors, state_rows, validation = [], [], []

    for index, item in enumerate(pending, 1):
        url = item["url"]
        print(f"\n[{index}/{len(pending)}] {url}")
        try:
            article = extract_article(
                url,
                item.get("listing_headline", ""),
                item.get("listing_date", ""),
            )
            classification = classify_article(article)
            decision, reason = decide(article, classification)
            row = make_row(article, classification)

            validation.append({
                "url": url,
                "listing_date": item.get("listing_date", ""),
                "publication_date": article.get("date", ""),
                "date_source": article.get("date_source", ""),
                "date_mismatch": row["date_mismatch"],
                "body_length": article.get("body_length", 0),
                "paragraph_count": article.get("paragraph_count", 0),
                "quality_flag": article.get("quality_flag", ""),
                "decision": decision,
                "reason": reason,
            })

            if decision == "accepted":
                accepted.append(row)
            elif decision == "review":
                row["review_reason"] = reason
                review.append(row)
            else:
                row["reject_reason"] = reason
                rejected.append(row)

            state_rows.append({
                "url": url,
                "status": decision,
                "updated_at": datetime.now().isoformat(timespec="seconds"),
                "detail": reason,
            })
            print(
                f"  -> {decision.upper()} | {article['date'] or 'NO DATE'} | "
                f"{classification['market_scope']} | {article['quality_flag']} | "
                f"{article['headline'][:75]}"
            )
        except Exception as exc:
            print(f"  -> ERROR (will remain retryable): {exc}")
            errors.append(error_row(url, exc))

        if index % CHECKPOINT_EVERY == 0:
            flush(accepted, review, rejected, errors, state_rows, validation)
            accepted.clear()
            review.clear()
            rejected.clear()
            errors.clear()
            state_rows.clear()
            validation.clear()
            print("  [CHECKPOINT SAVED]")

        if index < len(pending):
            pause()

    flush(accepted, review, rejected, errors, state_rows, validation)

def main():
    print("=" * 72)
    print("FINANCIAL EXPRESS SCRAPER v9.1 — ARCHIVE MODE")
    print(f"Mode: {MODE.upper()}")
    if MODE == "test":
        print("Test dates:", ", ".join(day.isoformat() for day in TEST_DATES))
    elif MODE == "full":
        print(f"Full archive window: {DATE_FROM} to {DATE_TO}")
        print("WARNING: full archive crawl may take many hours or days.")
    else:
        raise ValueError("MODE must be 'test' or 'full'")

    print("Only v9_1 output files will be written.")
    url_rows = discover_urls()
    if not url_rows:
        print("No URLs discovered. Check archive form/token/network.")
        return

    process_articles(url_rows)

    accepted, review, rejected, errors = (
        read_csv(path)
        for path in (OUT_ACCEPTED, OUT_REVIEW, OUT_REJECTED, OUT_ERRORS)
    )
    print("\n" + "=" * 72 + "\nV9.1 SUMMARY")
    print(f"URLs discovered this run: {len(url_rows)}")
    print(
        f"Accepted total: {len(accepted)} | Review total: {len(review)} | "
        f"Rejected total: {len(rejected)} | Errors total: {len(errors)}"
    )
    if not accepted.empty:
        dates = pd.to_datetime(accepted["date"], errors="coerce").dropna()
        if not dates.empty:
            print(
                f"Accepted publication date range: "
                f"{dates.min().date()} to {dates.max().date()}"
            )
        print("\nAccepted scopes:\n", accepted["market_scope"].value_counts().to_string())

    print("\nInspect URL, validation, accepted and review CSVs before full crawl.")
    for path in (
        OUT_URLS, OUT_ACCEPTED, OUT_REVIEW, OUT_REJECTED,
        OUT_ERRORS, OUT_VALIDATION, OUT_CHECKPOINT, OUT_STATE,
    ):
        print(" ", path.relative_to(ROOT))

if __name__ == "__main__":
    main()
