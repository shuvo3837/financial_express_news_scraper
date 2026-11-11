"""
Financial Express Bangladesh Historical News Scraper - v7
Start with pages 12114-12118 and manually validate outputs before expanding.

Install:
  python -m pip install requests beautifulsoup4
Run:
  python scraper_v7.py

All v7 files are separate from v6. Failed URLs are not marked processed,
so they can be retried on a later run.
"""
import os, re, csv, json, time, random, hashlib, logging
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import urljoin, urlparse, urlunparse

import requests
from bs4 import BeautifulSoup

# ---------------- CONFIG ----------------
BASE_URL = "https://today.thefinancialexpress.com.bd"
START_PAGE, END_PAGE = 12114, 12118
REQUEST_DELAY_MIN, REQUEST_DELAY_MAX = 2, 4
MAX_RETRIES, TIMEOUT, CHECKPOINT_EVERY = 4, 35, 10
MIN_BODY_LENGTH = 80

OUT = "data/processed"
CHK = "data/checkpoint"
os.makedirs(OUT, exist_ok=True)
os.makedirs(CHK, exist_ok=True)

OUTPUT_FILE = os.path.join(OUT, "financial_express_v7.csv")
REVIEW_FILE = os.path.join(OUT, "financial_express_v7_review.csv")
REJECTED_FILE = os.path.join(OUT, "financial_express_v7_rejected.csv")
ERROR_FILE = os.path.join(OUT, "financial_express_v7_errors.csv")
CHECKPOINT_FILE = os.path.join(CHK, "financial_express_v7_checkpoint.csv")
STATE_FILE = os.path.join(CHK, "financial_express_v7_state.csv")

logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s | %(levelname)s | %(message)s")
log = logging.getLogger("financial_express_v7")
session = requests.Session()
session.headers.update({
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36",
    "Accept-Language": "en-US,en;q=0.9",
    "Connection": "keep-alive",
})
LAST_REQUEST_ERROR = None

# ---------------- DICTIONARIES ----------------
STOCK_INFO = {
    "EXIMBANK": ("Banking", ["Export Import Bank of Bangladesh", "EXIM Bank Bangladesh", "EXIM Bank Limited", "EXIMBANK"], True),
    "BRACBANK": ("Banking", ["BRAC Bank", "BRACBANK"], False),
    "CITYBANK": ("Banking", ["The City Bank", "City Bank Limited", "City Bank PLC", "CITYBANK"], False),
    "PRIMEBANK": ("Banking", ["Prime Bank Limited", "Prime Bank PLC", "PRIMEBANK"], False),
    "SQURPHARMA": ("Pharmaceuticals", ["Square Pharmaceuticals", "Square Pharma", "SQURPHARMA"], False),
    "BEXIMCO": ("Pharmaceuticals", ["Beximco Pharmaceuticals", "Beximco Pharma", "Beximco Pharmaceuticals Limited"], True),
    "RENATA": ("Pharmaceuticals", ["Renata Limited", "Renata PLC", "Renata Pharmaceuticals"], False),
    "ACI": ("Pharmaceuticals", ["ACI Limited", "ACI Pharmaceuticals", "Advanced Chemical Industries"], True),
    "GP": ("Telecommunication", ["Grameenphone", "Grameen Phone", "Grameenphone Ltd"], False),
    "ROBI": ("Telecommunication", ["Robi Axiata", "Robi Axiata PLC", "Robi Limited"], False),
    "TITASGAS": ("Fuel & Power", ["Titas Gas", "TITASGAS"], False),
    "SUMITPOWER": ("Fuel & Power", ["Summit Power", "SUMITPOWER"], False),
    "JAMUNAOIL": ("Fuel & Power", ["Jamuna Oil", "JAMUNAOIL"], False),
    "PADMAOIL": ("Fuel & Power", ["Padma Oil", "PADMAOIL"], False),
    "BSRMSTEEL": ("Engineering", ["BSRM Steels", "BSRM Steel", "BSRMSTEEL"], False),
    "GPHISPAT": ("Engineering", ["GPH Ispat", "GPHISPAT"], False),
    "AFTABAUTO": ("Engineering", ["Aftab Automobiles", "Aftab Auto", "AFTABAUTO"], False),
    "BDWELDING": ("Engineering", ["Bangladesh Welding", "BD Welding", "BDWELDING"], False),
}

FINANCIAL = [
    "stock market", "share market", "capital market", "Dhaka Stock Exchange",
    "Chittagong Stock Exchange", "DSE", "CSE", "share price", "stock price",
    "equity market", "market index", "market turnover", "market capitalization",
    "listed company", "listed companies", "dividend", "earnings per share",
    "net profit", "quarterly earnings", "annual report", "financial results",
    "initial public offering", "IPO", "rights issue", "bonus share", "record date",
    "AGM", "EGM", "Bangladesh Securities and Exchange Commission", "BSEC",
    "trading session", "share trading", "corporate announcement", "brokerage",
    "mutual fund", "bond market", "credit rating", "sovereign rating",
    "rating outlook", "foreign exchange reserve", "exchange rate", "interest rate",
    "bank deposit", "bank loan", "non-performing loan", "NPL", "monetary policy",
    "fiscal policy", "budget deficit", "gross domestic product", "GDP", "inflation",
    "foreign investment", "remittance", "export earnings", "import cost",
    "commodity prices", "crude oil", "Brent crude", "Brent oil", "natural gas",
    "electricity generation", "power generation", "energy prices",
    "industrial production", "manufacturing sector", "business confidence",
    "private sector investment", "public expenditure", "government revenue",
    "green finance", "green financing", "refinance scheme", "sustainable finance",
    "foreign direct investment", "FDI", "balance of payments",
    "current account deficit", "trade deficit", "oil exploration",
    "hydrocarbon exploration", "production sharing contract", "exploration block",
    "gas production", "oil production", "fuel price", "banking sector",
    "banking industry", "bank profitability", "bank liquidity",
]
BROAD = [
    "Dhaka Stock Exchange", "Chittagong Stock Exchange", "DSE", "CSE",
    "stock market", "share market", "capital market", "market index",
    "market turnover", "market capitalization", "market volatility",
    "market sentiment", "equity market", "stock trading", "share trading",
    "investor confidence", "market regulator", "BSEC",
    "Bangladesh Securities and Exchange Commission", "credit rating",
    "sovereign rating", "rating outlook", "Bangladesh credit rating",
    "foreign exchange reserve",
]
SECTORS = {
    "Banking": [
        "commercial bank", "banking sector", "bank sector", "private bank",
        "state-owned bank", "bank deposit", "bank loan", "non-performing loan",
        "NPL", "bank interest rate", "bank liquidity", "bank capital",
        "scheduled banks", "banking industry", "bank profitability",
        "bank default loan", "central bank", "banking regulation",
        "banking policy", "bank refinance", "green banking",
    ],
    "Pharmaceuticals": [
        "pharmaceutical sector", "pharmaceutical industry", "drug manufacturer",
        "medicine manufacturer", "pharma industry", "drug export",
        "pharmaceutical export", "pharmaceutical company", "API industry",
        "active pharmaceutical ingredient",
    ],
    "Telecommunication": [
        "telecommunication sector", "telecom industry", "mobile operator",
        "mobile network", "telecom operator", "mobile subscribers",
        "telecom regulator", "mobile phone operator", "spectrum auction",
    ],
    "Fuel & Power": [
        "power sector", "energy sector", "fuel sector", "electricity generation",
        "power generation", "gas supply", "energy prices", "fuel prices",
        "power plant", "renewable energy", "liquefied natural gas", "LNG terminal",
        "oil exploration", "hydrocarbon", "hydrocarbon exploration", "crude oil",
        "Brent oil", "petroleum", "power tariff", "electricity tariff",
        "gas field", "gas production", "oil production",
        "production sharing contract", "exploration block", "fuel oil",
    ],
    "Engineering": [
        "engineering sector", "steel industry", "steel sector",
        "industrial machinery", "engineering industry", "steel manufacturer",
        "shipbuilding industry", "re-rolling mill", "construction materials",
        "cement industry",
    ],
}
MACRO = [
    "economy", "economic growth", "GDP", "inflation", "credit rating",
    "sovereign rating", "foreign exchange", "foreign currency", "reserves",
    "remittance", "export", "imports", "trade deficit", "budget",
    "monetary policy", "fiscal policy", "investment climate", "business climate",
    "private investment", "industrial growth", "commodity", "global oil price",
    "interest rate", "exchange rate", "Bangladesh Bank", "World Bank", "IMF",
    "Asian Development Bank", "green finance", "green financing",
    "foreign direct investment", "FDI", "business confidence", "private sector",
    "public expenditure", "government revenue", "refinance scheme",
    "balance of payments", "current account deficit", "foreign investment",
]
BAD_TITLE = [
    r"^\s*photo\s*:", r"^\s*caption\s*:", r"^\s*sports?\s+digest\s*$",
    r"^\s*news\s+in\s+briefs?\s*$", r"^\s*news\s+briefs?\s*$",
    r"^\s*prayer\s+timings?\s*$", r"^\s*weather\s*$",
    r"^\s*market\s+update\s*$",
]
BAD_TERMS = [
    "cricket match", "football match", "chess tournament",
    "tennis tournament", "road accident", "murder",
    "killed in road accident", "human chain for peace",
]
SPECIFIC_SECTOR = {
    "Fuel & Power": {
        "oil exploration", "hydrocarbon", "hydrocarbon exploration",
        "power tariff", "gas field", "Brent oil", "crude oil",
        "production sharing contract", "exploration block",
    },
    "Pharmaceuticals": {"pharmaceutical industry", "pharmaceutical sector"},
    "Engineering": {"steel industry", "steel sector"},
    "Telecommunication": {"telecom industry", "telecommunication sector"},
    "Banking": {"banking sector", "banking industry"},
}

# ---------------- GENERAL HELPERS ----------------
def now_utc():
    return datetime.now(timezone.utc).isoformat()

def pause():
    time.sleep(random.uniform(REQUEST_DELAY_MIN, REQUEST_DELAY_MAX))

def norm(value):
    return re.sub(r"\s+", " ", str(value or "")).strip()

def phrase(text, term):
    text, term = (text or "").lower(), (term or "").lower().strip()
    if not term:
        return False
    if len(term) <= 4 and re.fullmatch(r"[a-z0-9]+", term):
        return re.search(rf"\b{re.escape(term)}\b", text) is not None
    return term in text

def hits(text, words):
    return [w for w in words if phrase(text, w)]

def get_page(url):
    global LAST_REQUEST_ERROR
    LAST_REQUEST_ERROR = None
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            response = session.get(url, timeout=TIMEOUT)
            if response.status_code in (429, 500, 502, 503, 504):
                delay = None
                retry_after = response.headers.get("Retry-After")
                if retry_after:
                    try:
                        delay = max(1, float(retry_after))
                    except ValueError:
                        try:
                            dt = parsedate_to_datetime(retry_after)
                            delay = max(1, (dt - datetime.now(timezone.utc)).total_seconds())
                        except (TypeError, ValueError, OverflowError):
                            pass
                if delay is None:
                    delay = min(20, 2 ** attempt) + random.uniform(.2, 1.5)
                LAST_REQUEST_ERROR = f"HTTP {response.status_code}; attempts={attempt}/{MAX_RETRIES}"
                log.warning("HTTP %s: %s; retry %.1fs", response.status_code, url, delay)
                if attempt < MAX_RETRIES:
                    time.sleep(delay)
                    continue
                return None
            response.raise_for_status()
            response.encoding = response.apparent_encoding or "utf-8"
            return response.text
        except requests.RequestException as exc:
            LAST_REQUEST_ERROR = f"{type(exc).__name__}: {exc}; attempts={attempt}/{MAX_RETRIES}"
            log.warning("Request failed (%s/%s): %s", attempt, MAX_RETRIES, exc)
            if attempt < MAX_RETRIES:
                time.sleep(min(20, 2 ** attempt) + random.uniform(.2, 1.5))
    return None

def normalize_date(value):
    if not value:
        return None
    value = str(value).strip()
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).date().isoformat()
    except (ValueError, TypeError):
        pass
    for fmt in (
        "%Y-%m-%d", "%Y-%m-%d %H:%M:%S", "%d %B %Y",
        "%B %d, %Y", "%B %d %Y", "%A, %d %B %Y",
        "%A %d %B %Y", "%d %b %Y", "%b %d, %Y",
    ):
        try:
            return datetime.strptime(value, fmt).date().isoformat()
        except ValueError:
            continue
    return None

def find_date(text):
    patterns = [
        r"\b\d{4}-\d{2}-\d{2}(?:\s+\d{2}:\d{2}:\d{2})?\b",
        r"\b(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday),?\s+\d{1,2}\s+[A-Za-z]+\s+\d{4}\b",
        r"\b[A-Za-z]+\s+\d{1,2},?\s+\d{4}\b",
        r"\b\d{1,2}\s+[A-Za-z]+\s+\d{4}\b",
    ]
    for pattern in patterns:
        m = re.search(pattern, text or "", re.I)
        if m:
            result = normalize_date(m.group(0))
            if result:
                return result
    return None

# ---------------- DATE EXTRACTION ----------------
def extract_date(soup):
    # Structured publication date first.
    for script in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(script.string or script.get_text())
        except (json.JSONDecodeError, TypeError):
            continue
        stack = data if isinstance(data, list) else [data]
        seen = 0
        while stack and seen < 100:
            obj = stack.pop(0)
            seen += 1
            if isinstance(obj, list):
                stack.extend(obj)
            elif isinstance(obj, dict):
                if isinstance(obj.get("@graph"), list):
                    stack.extend(obj["@graph"])
                for key in ("datePublished", "dateCreated"):
                    date = normalize_date(obj.get(key))
                    if date:
                        return date, f"jsonld_{key}"

    meta_selectors = [
        'meta[property="article:published_time"]',
        'meta[name="article:published_time"]',
        'meta[itemprop="datePublished"]',
        'meta[property="og:article:published_time"]',
        'meta[name="pubdate"]', 'meta[name="publishdate"]',
    ]
    for selector in meta_selectors:
        tag = soup.select_one(selector)
        if tag:
            date = normalize_date(tag.get("content"))
            if date:
                return date, "publication_meta"

    # Only inspect likely date/byline elements, not broad page ancestors.
    for selector in (
        ".date", ".article-date", ".publish-date", ".published-date",
        ".post-date", ".news-date", ".byline", ".article-info",
        ".details-info", "time",
    ):
        for tag in soup.select(selector):
            text = norm(tag.get_text(" ", strip=True))
            if len(text) <= 220:
                date = find_date(text)
                if date:
                    return date, "visible_" + selector.replace(".", "").replace(" ", "_")

    heading = soup.find("h1")
    if heading:
        for sibling in list(heading.next_siblings)[:5]:
            if getattr(sibling, "get_text", None):
                text = norm(sibling.get_text(" ", strip=True))
                if 0 < len(text) <= 180:
                    date = find_date(text)
                    if date:
                        return date, "visible_after_heading"
    return None, None

# ---------------- SEARCH PAGE / URL ----------------
def canonical_url(url):
    if not url:
        return None
    parsed = urlparse(urljoin(BASE_URL, url))
    if parsed.netloc.lower() not in {
        "today.thefinancialexpress.com.bd", "www.thefinancialexpress.com.bd"
    }:
        return None
    path = re.sub(r"/print$", "", parsed.path.rstrip("/"), flags=re.I)
    if not path:
        return None
    return urlunparse(("https", "today.thefinancialexpress.com.bd", path, "", "", ""))

def is_article_url(url):
    parts = urlparse(url).path.strip("/").split("/")
    if len(parts) < 2:
        return False
    excluded = {
        "search", "archive", "author", "category", "tag", "page",
        "about-us", "contact-us", "terms-of-service", "cdn-cgi",
        "assets", "images", "uploads", "video", "photo-gallery",
    }
    return parts[0].lower() not in excluded and "email-protection" not in url.lower()

def listing_date(anchor):
    parent = anchor
    for _ in range(4):
        if parent is None:
            break
        text = norm(parent.get_text(" ", strip=True))
        if 0 < len(text) <= 900:
            date = find_date(text)
            if date:
                return date
        parent = parent.parent
    return None

def search_results(page, errors):
    url = f"{BASE_URL}/search?page={page}"
    log.info("Downloading search page: %s", page)
    html = get_page(url)
    if not html:
        errors.append({
            "stage": "search_page", "url": url,
            "http_error": LAST_REQUEST_ERROR or "request_failed",
            "timestamp": now_utc(),
        })
        return []
    soup = BeautifulSoup(html, "html.parser")
    found = {}
    for a in soup.find_all("a", href=True):
        link = canonical_url(a.get("href"))
        title = norm(a.get_text(" ", strip=True))
        if not link or not is_article_url(link) or len(title) < 5:
            continue
        date = listing_date(a)
        if link not in found:
            found[link] = {"url": link, "listing_date": date, "listing_title": title}
        else:
            if not found[link].get("listing_date") and date:
                found[link]["listing_date"] = date
            if len(title) > len(found[link]["listing_title"]):
                found[link]["listing_title"] = title
    return list(found.values())

# ---------------- ARTICLE EXTRACTION ----------------
def extract_title(soup):
    h = soup.find("h1")
    if h:
        title = norm(h.get_text(" ", strip=True))
        if title:
            return title
    tag = soup.find("meta", property="og:title")
    return norm(tag.get("content")) if tag and tag.get("content") else None

def extract_author(soup):
    tag = soup.find("meta", attrs={"name": "author"})
    if tag and tag.get("content"):
        return norm(tag["content"])
    for selector in (".author", ".article-author", ".byline", ".reporter"):
        tag = soup.select_one(selector)
        if tag:
            text = norm(tag.get_text(" ", strip=True))
            if 1 <= len(text) <= 100:
                return text
    return None

def extract_body(soup):
    selectors = [
        "div.article-content", "div.details-content", "div.content-details",
        "div.full-content", "div.article-body", "div.story-content", "article",
    ]
    for selector in selectors:
        original = soup.select_one(selector)
        if not original:
            continue
        container = BeautifulSoup(str(original), "html.parser")
        for tag in container.select(
            "script,style,aside,nav,.related,.caption,.social-share,.advertisement,.ad"
        ):
            tag.decompose()
        text = norm(" ".join(p.get_text(" ", strip=True) for p in container.find_all("p")))
        if len(text) >= MIN_BODY_LENGTH:
            return text
    text = norm(" ".join(p.get_text(" ", strip=True) for p in soup.find_all("p")))
    return text if len(text) >= MIN_BODY_LENGTH else None

def extract_article(item, errors):
    html = get_page(item["url"])
    if not html:
        errors.append({
            "stage": "article_fetch", "url": item["url"],
            "http_error": LAST_REQUEST_ERROR or "request_failed",
            "timestamp": now_utc(),
        })
        return None
    soup = BeautifulSoup(html, "html.parser")
    title, body = extract_title(soup), extract_body(soup)
    if not title or not body:
        errors.append({
            "stage": "article_parse", "url": item["url"],
            "http_error": "missing_title" if not title else "body_missing_or_too_short",
            "timestamp": now_utc(),
        })
        return None
    date, source = extract_date(soup)
    listing = normalize_date(item.get("listing_date"))
    if not date and listing:
        date, source = listing, "search_listing_fallback"
    if not date:
        errors.append({
            "stage": "date_validation", "url": item["url"],
            "http_error": "publication_date_missing", "timestamp": now_utc(),
        })
        return None
    return {
        "url": item["url"], "date": date, "date_source": source,
        "listing_date": listing, "date_mismatch": bool(listing and date != listing),
        "headline": title, "author": extract_author(soup), "article_text": body,
    }

# ---------------- CLASSIFICATION ----------------
def detect_stocks(title, body):
    title, body = (title or "").lower(), (body or "").lower()
    combined = title + " " + body
    finance_hits = hits(combined, FINANCIAL)
    detected, evidence = [], {}
    for ticker, (sector, names, ambiguous) in STOCK_INFO.items():
        title_hits = [n for n in names if phrase(title, n)]
        body_hits = [n for n in names if phrase(body, n)]
        # Both ambiguous and ordinary entities require financial context.
        if (title_hits or body_hits) and finance_hits:
            detected.append(ticker)
            evidence[ticker] = {
                "sector": sector, "title_matches": title_hits,
                "body_matches": body_hits, "financial_context": finance_hits[:12],
                "ambiguous_name": ambiguous,
            }
    return sorted(set(detected)), evidence

def stock_sectors(stocks):
    return sorted({STOCK_INFO[s][0] for s in stocks if s in STOCK_INFO})

def classify_sector(text, stocks):
    mapped = stock_sectors(stocks)
    if len(mapped) == 1:
        return mapped[0], {"stock_mapping": mapped}
    if len(mapped) > 1:
        return "Multiple Sectors", {"stock_mapping": mapped}
    scores, evidence = {}, {}
    for sector, words in SECTORS.items():
        found = hits(text, words)
        if found:
            scores[sector], evidence[sector] = len(found), found
    if not scores:
        return None, evidence
    ranked = sorted(scores.items(), key=lambda x: (-x[1], x[0]))
    if len(ranked) > 1 and ranked[0][1] == ranked[1][1]:
        return "Multiple Sectors", evidence
    winner = ranked[0][0]
    if ranked[0][1] >= 2 or any(
        term in evidence[winner] for term in SPECIFIC_SECTOR.get(winner, set())
    ):
        return winner, evidence
    return None, evidence

def classify_article(title, body):
    combined = (title or "") + " " + (body or "")
    title_l, combined_l = norm(title).lower(), combined.lower()
    stocks, stock_evidence = detect_stocks(title, body)
    financial_hits = hits(combined_l, FINANCIAL)
    title_financial = hits(title_l, FINANCIAL)
    macro_hits = hits(combined_l, MACRO)
    broad_hits = hits(combined_l, BROAD)
    title_macro = hits(title_l, [
        "credit rating", "sovereign rating", "rating outlook",
        "foreign exchange reserve", "exchange rate", "interest rate",
        "monetary policy", "inflation", "GDP",
    ])
    score = min(len(financial_hits), 10) + 2 * min(len(title_financial), 4)
    score += min(len(macro_hits), 4) + (4 if stocks else 0)
    sector, sector_evidence = classify_sector(combined, stocks)
    sector_count = sum(len(v) for v in sector_evidence.values() if isinstance(v, list))
    scope = (
        "stock_specific" if stocks else
        "broad_market" if broad_hits or macro_hits else
        "sector_specific" if sector and sector != "Multiple Sectors" else
        "financial_sector"
    )

    flags = []
    for pattern in BAD_TITLE:
        if re.search(pattern, title_l, re.I):
            flags.append("non_article_or_photo_caption_title")
            break
    if any(phrase(title_l, term) for term in BAD_TERMS):
        flags.append("sports_or_crime_headline")

    if flags:
        status, reason, confidence = "rejected", ";".join(flags), "high"
    elif stocks and score >= 5:
        status, reason, confidence = "accepted", "stock_entity_and_financial_context", "high"
    elif broad_hits and score >= 4:
        status, reason, confidence = "accepted", "capital_market_or_broad_market_evidence", "high"
    elif title_macro and score >= 5:
        status, reason, confidence = "accepted", "strong_macro_or_financial_policy_headline", "medium"
    elif sector and sector != "Multiple Sectors" and sector_count >= 2 and score >= 4:
        status, reason, confidence = "accepted", "multiple_sector_cues_and_financial_context", "medium"
    elif score >= 3 or sector or macro_hits:
        status, reason, confidence = "needs_review", "borderline_financial_or_sector_relevance", "low"
    else:
        status, reason, confidence = "rejected", "insufficient_financial_relevance_evidence", "high"

    evidence = {
        "financial_keyword_hits": financial_hits,
        "title_financial_hits": title_financial,
        "macro_keyword_hits": macro_hits,
        "title_macro_hits": title_macro,
        "sector_keyword_hits": sector_evidence,
        "stock_matches": stock_evidence,
        "broad_market_hits": broad_hits,
        "rejection_flags": flags,
    }
    return {
        "status": status, "reason": reason, "confidence": confidence,
        "stocks": stocks, "sector": sector, "market_scope": scope,
        "financial_score": score, "evidence": evidence,
    }

# ---------------- CSV / STATE ----------------
ARTICLE_COLS = [
    "article_id", "date", "date_source", "listing_date", "date_mismatch",
    "headline", "author", "article_text", "url", "stock", "sector",
    "market_scope", "financial_score", "classification_confidence",
    "classification_evidence",
]
REVIEW_COLS = ARTICLE_COLS + ["review_reason"]
REJECT_COLS = [
    "article_id", "url", "listing_title", "listing_date", "article_date",
    "headline", "reason", "financial_score", "sector", "market_scope", "evidence",
]
ERROR_COLS = ["stage", "url", "http_error", "timestamp"]
STATE_COLS = ["url", "status", "updated_at", "reason"]

def read_rows(path):
    if not os.path.exists(path):
        return []
    try:
        with open(path, encoding="utf-8-sig", newline="") as f:
            return list(csv.DictReader(f))
    except (OSError, csv.Error) as exc:
        log.error("Could not read %s: %s", path, exc)
        return []

def write_rows(path, rows, columns):
    temp = path + ".tmp"
    with open(temp, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    os.replace(temp, path)

def by_url(rows):
    return {r["url"]: r for r in rows if r.get("url")}

def make_id(url):
    return hashlib.sha256(url.encode("utf-8")).hexdigest()[:20]

def load_state():
    return {
        r["url"]: r for r in read_rows(STATE_FILE)
        if r.get("url") and r.get("status") in {"accepted", "needs_review", "rejected"}
    }

def save_state(state):
    write_rows(STATE_FILE, list(state.values()), STATE_COLS)

def build_row(article, result):
    return {
        "article_id": make_id(article["url"]),
        "date": article["date"], "date_source": article["date_source"],
        "listing_date": article["listing_date"] or "",
        "date_mismatch": article["date_mismatch"],
        "headline": article["headline"], "author": article["author"] or "",
        "article_text": article["article_text"], "url": article["url"],
        "stock": ";".join(result["stocks"]),
        "sector": result["sector"] or "", "market_scope": result["market_scope"],
        "financial_score": result["financial_score"],
        "classification_confidence": result["confidence"],
        "classification_evidence": json.dumps(result["evidence"], ensure_ascii=False),
    }

def rejected_row(item, article, result):
    return {
        "article_id": make_id(item["url"]), "url": item["url"],
        "listing_title": item.get("listing_title", ""),
        "listing_date": item.get("listing_date") or "",
        "article_date": article["date"], "headline": article["headline"],
        "reason": result["reason"], "financial_score": result["financial_score"],
        "sector": result["sector"] or "", "market_scope": result["market_scope"],
        "evidence": json.dumps(result["evidence"], ensure_ascii=False),
    }

# ---------------- MAIN ----------------
def main():
    print("\n" + "=" * 68)
    print("FINANCIAL EXPRESS SCRAPER v7.0")
    print("=" * 68)
    print(f"Search pages: {START_PAGE} -> {END_PAGE}")
    print("v6 files will not be modified.")

    accepted = read_rows(CHECKPOINT_FILE) or read_rows(OUTPUT_FILE)
    review = read_rows(REVIEW_FILE)
    rejected = read_rows(REJECTED_FILE)
    accepted_map, review_map, rejected_map = map(by_url, (accepted, review, rejected))
    state = load_state()

    # Reconcile saved outputs with state after an interrupted run.
    for url, status, reason in (
        *((u, "accepted", "reconciled_from_output") for u in accepted_map),
        *((u, "needs_review", "reconciled_from_output") for u in review_map),
        *((u, "rejected", "reconciled_from_output") for u in rejected_map),
    ):
        state[url] = {"url": url, "status": status, "updated_at": now_utc(), "reason": reason}

    print("Previously processed URLs:", len(state))
    print("Existing accepted/review/rejected:",
          len(accepted_map), len(review_map), len(rejected_map))

    errors, candidate_map = [], {}
    for page in range(START_PAGE, END_PAGE + 1):
        results = search_results(page, errors)
        for item in results:
            candidate_map.setdefault(item["url"], item)
        print(f"Page {page}: {len(results)} candidate URLs")
        pause()

    candidates = list(candidate_map.values())
    remaining = [x for x in candidates if x["url"] not in state]
    print("\nTotal candidates:", len(candidates))
    print("Remaining URLs:", len(remaining))

    n_accept = n_review = n_reject = n_error = 0
    for index, item in enumerate(remaining, 1):
        print(f"\nArticles: {index}/{len(remaining)}")
        article = extract_article(item, errors)

        if article is None:
            n_error += 1
            # No state entry: this URL will be retried on a later run.
            log.error("[ERROR] %s | %s", LAST_REQUEST_ERROR or "parse_failure", item["url"])
            pause()
            continue

        result = classify_article(article["headline"], article["article_text"])
        if article["date_mismatch"]:
            result["status"] = "needs_review"
            result["reason"] = "article_date_differs_from_search_listing"
            result["confidence"] = "low"

        row = build_row(article, result)
        url = item["url"]

        if result["status"] == "accepted":
            accepted_map[url] = row
            review_map.pop(url, None)
            rejected_map.pop(url, None)
            n_accept += 1
            log.info("[ACCEPTED] %s | %s", article["date"], article["headline"][:100])
        elif result["status"] == "needs_review":
            row["review_reason"] = result["reason"]
            review_map[url] = row
            accepted_map.pop(url, None)
            rejected_map.pop(url, None)
            n_review += 1
            log.info("[REVIEW] %s", article["headline"][:100])
        else:
            rejected_map[url] = rejected_row(item, article, result)
            accepted_map.pop(url, None)
            review_map.pop(url, None)
            n_reject += 1
            log.info("[REJECTED] %s | %s", result["reason"], article["headline"][:100])

        state[url] = {
            "url": url, "status": result["status"],
            "updated_at": now_utc(), "reason": result["reason"],
        }

        if index % CHECKPOINT_EVERY == 0:
            write_rows(CHECKPOINT_FILE, list(accepted_map.values()), ARTICLE_COLS)
            write_rows(OUTPUT_FILE, list(accepted_map.values()), ARTICLE_COLS)
            write_rows(REVIEW_FILE, list(review_map.values()), REVIEW_COLS)
            write_rows(REJECTED_FILE, list(rejected_map.values()), REJECT_COLS)
            save_state(state)
            log.info("Checkpoint saved: accepted=%d review=%d rejected=%d",
                     len(accepted_map), len(review_map), len(rejected_map))
        pause()

    write_rows(CHECKPOINT_FILE, list(accepted_map.values()), ARTICLE_COLS)
    write_rows(OUTPUT_FILE, list(accepted_map.values()), ARTICLE_COLS)
    write_rows(REVIEW_FILE, list(review_map.values()), REVIEW_COLS)
    write_rows(REJECTED_FILE, list(rejected_map.values()), REJECT_COLS)

    # Cumulative, deduplicated error log.
    error_map = {}
    for item in read_rows(ERROR_FILE) + errors:
        key = (item.get("stage", ""), item.get("url", ""), item.get("http_error", ""))
        error_map[key] = {
            "stage": key[0], "url": key[1], "http_error": key[2],
            "timestamp": item.get("timestamp") or now_utc(),
        }
    write_rows(ERROR_FILE, list(error_map.values()), ERROR_COLS)
    save_state(state)

    print("\n" + "=" * 68)
    print("SCRAPING COMPLETED")
    print("=" * 68)
    print("Candidate URLs:", len(candidates))
    print("Attempted this run:", len(remaining))
    print("Accepted this run:", n_accept)
    print("Needs manual review this run:", n_review)
    print("Rejected this run:", n_reject)
    print("Fetch/parse errors this run:", n_error)
    print("Total accepted:", len(accepted_map))
    print("Total review:", len(review_map))
    print("Total rejected:", len(rejected_map))
    print("Unique logged errors:", len(error_map))

    print("\nAccepted market-scope distribution:")
    scopes = {}
    for row in accepted_map.values():
        key = row.get("market_scope") or "unknown"
        scopes[key] = scopes.get(key, 0) + 1
    for key, value in sorted(scopes.items()):
        print(f"  {key}: {value}")

    print("\nAccepted sector distribution:")
    sectors = {}
    for row in accepted_map.values():
        key = row.get("sector") or "unclassified"
        sectors[key] = sectors.get(key, 0) + 1
    for key, value in sorted(sectors.items()):
        print(f"  {key}: {value}")

    dates = []
    for row in accepted_map.values():
        try:
            dates.append(datetime.strptime(row["date"], "%Y-%m-%d"))
        except (ValueError, KeyError, TypeError):
            pass
    if dates:
        print("Accepted date range:", min(dates).date(), "to", max(dates).date())

    print("\nOutput files:")
    for path in (OUTPUT_FILE, REVIEW_FILE, REJECTED_FILE, ERROR_FILE,
                 CHECKPOINT_FILE, STATE_FILE):
        print(" ", path)
    print("=" * 68)

if __name__ == "__main__":
    main()
