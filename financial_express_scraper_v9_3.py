#!/usr/bin/env python3

"""Financial Express Bangladesh News Scraper v9.3 (pilot validation and reporting fixes).



Run from project root:

          python financial_express_scraper_v9_3.py



Default MODE='test' checks three archive dates only. Validate outputs before

changing MODE to 'full'. All outputs are isolated from v9, v9.1 and v9.2 versions.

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



# ---------------- CONFIG ----------------

ARCHIVE_BASE = "https://today.thefinancialexpress.com.bd"

MODE = "test"     # change to "full" only after reviewing test results

TEST_DATES = [date(2014, 1, 1), date(2015, 2, 15), date(2022, 8, 31)]

DATE_FROM = date(2014, 1, 1)

DATE_TO = date(2022, 8, 31)



REQUEST_TIMEOUT = 35

MAX_RETRIES = 4

DELAY_MIN_SECONDS = 2.0

DELAY_MAX_SECONDS = 4.0

CHECKPOINT_EVERY = 10

USER_AGENT = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "

                                   "AppleWebKit/537.36 (KHTML, like Gecko) "

                                   "Chrome/124.0.0.0 Safari/537.36")



ROOT = Path.cwd()

RAW = ROOT / "data" / "raw"

PROCESSED = ROOT / "data" / "processed"

CHECKPOINT = ROOT / "data" / "checkpoint"

for folder in (RAW, PROCESSED, CHECKPOINT):

          folder.mkdir(parents=True, exist_ok=True)



OUT_URLS = RAW / "financial_express_v9_3_urls.csv"

OUT_ACCEPTED = PROCESSED / "financial_express_v9_3.csv"

OUT_REVIEW = PROCESSED / "financial_express_v9_3_review.csv"

OUT_REJECTED = PROCESSED / "financial_express_v9_3_rejected.csv"

OUT_ERRORS = PROCESSED / "financial_express_v9_3_errors.csv"

OUT_VALIDATION = PROCESSED / "financial_express_v9_3_validation.csv"

OUT_CHECKPOINT = CHECKPOINT / "financial_express_v9_3_checkpoint.csv"

OUT_STATE = CHECKPOINT / "financial_express_v9_3_state.csv"



# ---------------- V9.3 CLASSIFICATION CONFIGURATION ----------------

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

          "bangladesh", "bangladeshi", "bangladesh bank", "government of bangladesh",

          "ministry of finance", "national board of revenue", "nbr",

          "bangladesh energy regulatory commission", "berc",

          "bangladesh power development board", "bpdb", "petrobangla",

          "bangladesh petroleum corporation", "bpc", "btrc",

          "bangladesh investment development authority", "bida",

]

LOCAL_MARKET_CUES = [

          "dhaka stock exchange", "dse", "chittagong stock exchange", "cse",

          "bangladesh securities and exchange commission", "bsec", "stock market",

          "capital market", "share market", "listed companies", "listed company",

          "share prices", "stock prices", "dse turnover", "dse index", "ds30",

          "dsex", "ipo", "rights issue", "mutual fund", "merchant bank",

          "brokerage house", "stockbroker", "securities market",

]

MACRO_CUES = [

          "gross domestic product", "gdp", "inflation", "foreign exchange reserve",

          "foreign reserves", "exchange rate", "taka", "remittance", "export earnings",

          "import payment", "current account", "balance of payments", "fiscal deficit",

          "monetary policy", "policy rate", "repo rate", "interest rate",

          "sovereign rating", "credit rating", "external debt", "public debt",

          "revenue collection", "budget deficit", "bangladesh bank",

]

FINANCIAL_CUES = [

          "bank", "banking", "loan", "lending", "deposit", "non-performing loan",

          "npl", "financial institution", "insurance", "microfinance", "credit",

          "liquidity", "defaulted loan", "interest rate",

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

                                                  "industrial machinery", "capital machinery", "engineering company",

                                                  "rolling mill", "re-rolling mill"],

}

GLOBAL_CUES = [

          "brent crude", "wti", "wall street", "new york stock exchange", "nasdaq",

          "s&p 500", "dow jones", "london stock exchange", "european central bank",

          "federal reserve", "bank of england", "reserve bank of india",

          "state bank of india", "pakistan stock exchange", "sri lanka",

          "nepal stock exchange", "nigerian", "nigeria", "saudi arabia",

          "united states", "u.s. economy", "eurozone", "global commodity prices",

          "world oil prices",

]

EXCLUDE_CUES = ["sports", "cricket", "football", "murder", "killed", "rape",

                                        "weather forecast", "horoscope"]



BASE_COLUMNS = [

          "article_id", "date", "date_source", "listing_date", "date_mismatch",

          "date_validation", "category", "headline", "author", "author_extraction_status",
          "body_length", "paragraph_count", "quality_flag", "article_text", "url", "stock",

          "sector", "market_scope", "financial_score", "classification_confidence",

          "classification_evidence", "bangladesh_link_strength", "market_evidence",

          "sector_evidence", "global_evidence", "v9_decision_reason",

]

REVIEW_COLUMNS = BASE_COLUMNS + ["review_reason"]

REJECT_COLUMNS = BASE_COLUMNS + ["reject_reason"]

URL_COLUMNS = ["url", "listing_date", "category", "listing_headline"]

ERROR_COLUMNS = ["url", "error_type", "error_message", "attempted_at"]

STATE_COLUMNS = ["url", "status", "updated_at", "detail"]

VALIDATION_COLUMNS = [

          "url", "listing_date", "category", "publication_date", "date_source", "date_mismatch",

          "body_length", "paragraph_count", "quality_flag", "author_extraction_status", "decision", "reason",

]



# ---------------- HTTP ----------------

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

                              response = SESSION.request(method, url, timeout=REQUEST_TIMEOUT, **kwargs)

                              if response.status_code in (429, 500, 502, 503, 504):

                                        wait = min(60, 2 ** attempt + random.uniform(1, 4))

                                        print(f"     HTTP {response.status_code}; retry {attempt}/{MAX_RETRIES} in {wait:.1f}s")

                                        time.sleep(wait)

                                        last_error = requests.HTTPError(f"HTTP {response.status_code}", response=response)

                                        continue

                              response.raise_for_status()

                              return response

                    except requests.RequestException as exc:

                              last_error = exc

                              if attempt < MAX_RETRIES:

                                        wait = min(60, 2 ** attempt + random.uniform(1, 4))

                                        print(f"     Fetch retry {attempt}/{MAX_RETRIES}: {exc}; wait {wait:.1f}s")

                                        time.sleep(wait)

          raise last_error or RuntimeError("Unknown fetch error")



def pause():

          time.sleep(random.uniform(DELAY_MIN_SECONDS, DELAY_MAX_SECONDS))



# ---------------- HELPERS ----------------

def normalize_url(url: str) -> str:

          absolute = urljoin(ARCHIVE_BASE + "/", (url or "").strip())

          parsed = urlparse(absolute)

          host = parsed.netloc.lower()

          if not (host == "thefinancialexpress.com.bd" or

                              host.endswith(".thefinancialexpress.com.bd")):

                    return ""

          path = re.sub(r"/print/?$", "", parsed.path.rstrip("/"))

          return urlunparse(("https", host, path, "", "", ""))



def clean_text(value: str | None) -> str:
          text = re.sub(r"\s+", " ", value or "").strip()
          # Repair clear CamelCase joins from inline HTML fragments.
          text = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", text)
          return text



def contains_any(text: str, terms: Iterable[str]) -> list[str]:

          found, low = [], text.lower()

          for term in terms:

                    if re.search(r"(?<![a-z0-9])" + re.escape(term.lower()) + r"(?![a-z0-9])", low):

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

                    "%Y-%m-%d", "%d %B %Y", "%B %d, %Y %H:%M:%S",

                    "%B %d, %Y %H:%M", "%B %d, %Y", "%d %b %Y",

                    "%b %d, %Y", "%d-%m-%Y", "%d/%m/%Y", "%Y/%m/%d"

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

                    path, mode="a", header=not path.exists() or path.stat().st_size == 0,

                    index=False, encoding="utf-8-sig",

          )



def error_row(url: str, exc: Exception) -> dict:

          return {

                    "url": url, "error_type": type(exc).__name__,

                    "error_message": str(exc)[:1000],

                    "attempted_at": datetime.now().isoformat(timespec="seconds"),

          }



# ---------------- ARCHIVE URL DISCOVERY ----------------

def archive_form_details(soup: BeautifulSoup) -> tuple[str, str]:

          form = next((f for f in soup.find_all("form")

                                            if f.find("input", attrs={"name": "archdate"})), None)

          if form is None:

                    raise RuntimeError("Archive form input 'archdate' not found")

          token_tag = form.find("input", attrs={"name": "_token"})

          token = token_tag.get("value", "") if token_tag else ""

          if not token:

                    meta = soup.find("meta", attrs={"name": "csrf-token"})

                    token = meta.get("content", "") if meta else ""

          if not token:

                    raise RuntimeError("CSRF _token not found")

          action = urljoin(ARCHIVE_BASE, form.get("action") or "/archive")

          return token, action



def fetch_archive_day(day: date) -> BeautifulSoup:

          landing = fetch(ARCHIVE_BASE + "/archive")

          token, action = archive_form_details(BeautifulSoup(landing.text, "html.parser"))

          payload = {"_token": token, "archdate": day.strftime("%d-%m-%Y")}

          response = fetch(action, method="POST", data=payload,

                                                      headers={"Referer": ARCHIVE_BASE + "/archive"})

          return BeautifulSoup(response.text, "html.parser")



def probable_article(url: str, headline: str) -> bool:
    """Reject site utilities, media assets and non-article routes."""
    if not url or len(headline.strip()) < 8:
        return False
    parsed = urlparse(url)
    if parsed.netloc.lower() not in {"today.thefinancialexpress.com.bd", "thefinancialexpress.com.bd"}:
        return False
    path = parsed.path.lower().rstrip("/")
    blocked = ("/archive", "/search", "/category", "/author", "/tag", "/contact",
               "/about", "/privacy", "/terms", "/login", "/page", "/cdn-cgi",
               "/advertisement", "/ads")
    if any(path == x or path.startswith(x + "/") for x in blocked):
        return False
    if path.endswith((".jpg", ".jpeg", ".png", ".gif", ".webp", ".pdf", ".css", ".js", ".xml")):
        return False
    parts = [x for x in path.split("/") if x]
    return len(parts) >= 2 and parts[0] not in {"assets", "storage", "uploads", "fonts", "images"}


def discover_one_day(day: date) -> list[dict]:

          print(f"[ARCHIVE] {day.isoformat()}")

          soup = fetch_archive_day(day)

          unique = {}

          for anchor in soup.find_all("a", href=True):

                    url = normalize_url(anchor["href"])

                    headline = clean_text(anchor.get_text(" ", strip=True))

                    if not probable_article(url, headline):

                              continue

                    category = urlparse(url).path.strip("/").split("/")[0]

                    unique.setdefault(url, {

                              "url": url, "listing_date": day.isoformat(),

                              "category": category, "listing_headline": headline,

                    })

          print(f"     Candidate article URLs: {len(unique)}")

          return list(unique.values())



def days_between(start: date, end: date):

          day = start

          while day <= end:

                    yield day

                    day += timedelta(days=1)



def discover_urls() -> list[dict]:

          days = TEST_DATES if MODE == "test" else list(days_between(DATE_FROM, DATE_TO))

          found, errors = {}, []

          for index, day in enumerate(days, 1):

                    try:

                              for row in discover_one_day(day):

                                        found.setdefault(row["url"], row)

                    except Exception as exc:

                              print(f"     ARCHIVE ERROR: {exc}")

                              errors.append(error_row(f"{ARCHIVE_BASE}/archive/{day.isoformat()}", exc))

                    if index < len(days):

                              pause()

          rows = list(found.values())

          if rows:

                    pd.DataFrame(rows, columns=URL_COLUMNS).to_csv(

                              OUT_URLS, index=False, encoding="utf-8-sig"

                    )

          append_rows(OUT_ERRORS, errors, ERROR_COLUMNS)

          print(f"Discovery: {len(rows)} unique URLs across {len(days)} archive dates")

          print(f"URL file: {OUT_URLS.relative_to(ROOT)}")

          return rows



# ---------------- ARTICLE EXTRACTION ----------------

MONTH_DATE_RE = re.compile(

          r"\b(?:January|February|March|April|May|June|July|August|September|October|November|December)"

          r"\s+\d{1,2},\s+\d{4}(?:\s+\d{1,2}:\d{2}(?::\d{2})?)?\b", re.I

)



def date_from_text(text: str) -> date | None:

          match = MONTH_DATE_RE.search(text or "")

          return parse_date(match.group(0)) if match else None



def is_non_article_paragraph(text: str) -> bool:

          """Remove common page furniture from the article body."""

          value = clean_text(text)

          low = value.lower()

          if not value:

                    return True

          if low in {"share if you like", "share", "first page", "/ first page"}:

                    return True

          if low.startswith("[email") or "@thefinancialexpress.com.bd" in low:

                    return True

          if re.fullmatch(r"[\w.+-]+@[\w.-]+\.[a-z]{2,}", low):

                    return True

          return False





def extract_byline_author(paragraph: BeautifulSoup, paragraph_text: str,

                                                                 date_match: re.Match | None) -> str:

          """Extract author from the verified span preceding the publication date."""

          # Observed page structure: <span>Siddique Islam |</span> January 01, 2014...

          for span in paragraph.find_all("span"):

                    span_text = clean_text(span.get_text(" ", strip=True))

                    if "|" in span_text:

                              candidate = clean_text(span_text.split("|", 1)[0]).strip(" |:-")

                              if candidate:

                                        return candidate



          # Fallback for pages where the author and date are plain text.

          if date_match:

                    before_date = paragraph_text[:date_match.start()].strip()

                    if "|" in before_date:

                              candidate = clean_text(before_date.split("|", 1)[0]).strip(" |:-")

                              if candidate:

                                        return candidate

          return ""





def extract_article(url: str, listing_headline: str = "",
                    listing_date: str = "", category: str = "") -> dict:

          soup = BeautifulSoup(fetch(url).text, "html.parser")

          canonical = soup.find("link", rel="canonical")

          if canonical and canonical.get("href"):

                    canonical_url = normalize_url(canonical["href"])

                    if canonical_url:

                              url = canonical_url



          container = soup.select_one("#post-content")

          h1 = container.select_one("h1.single-heading") if container else None

          h1 = h1 or soup.select_one("h1.single-heading") or soup.find("h1")

          headline = clean_text(h1.get_text(" ", strip=True)) if h1 else listing_headline



          pub_date, date_source, author = None, "", ""

          body, paragraph_count = "", 0

          date_index = None



          # Main verified Financial Express structure.

          if container:

                    paragraphs = container.find_all("p")

                    for index, paragraph in enumerate(paragraphs):

                              paragraph_text = clean_text(paragraph.get_text(" ", strip=True))

                              date_match = MONTH_DATE_RE.search(paragraph_text)

                              if not date_match:

                                        continue

                              parsed = parse_date(date_match.group(0))

                              if parsed:

                                        pub_date = parsed

                                        date_source = "post_content_byline"

                                        date_index = index

                                        author = extract_byline_author(paragraph, paragraph_text, date_match)

                                        break



                    if date_index is not None:

                              body_parts = []

                              for paragraph in paragraphs[date_index + 1:]:

                                        text = clean_text(paragraph.get_text(" ", strip=True))

                                        if is_non_article_paragraph(text):

                                                  continue

                                        if date_from_text(text):

                                                  continue

                                        # Avoid pulling tiny navigation labels into the story.

                                        if len(text) >= 25:

                                                  body_parts.append(text)

                              body = "\n\n".join(body_parts)

                              paragraph_count = len(body_parts)



          def meta(attr: str, value: str) -> str:

                    tag = soup.find("meta", attrs={attr: value})

                    return clean_text(tag.get("content")) if tag and tag.get("content") else ""



          # Metadata fallback. Archive/listing date is never used as publication date.

          if not pub_date:

                    for attr, value, source in [

                              ("property", "article:published_time", "meta_article_published"),

                              ("name", "pubdate", "meta_pubdate"),

                              ("name", "publishdate", "meta_publishdate"),

                              ("name", "date", "meta_date"),

                    ]:

                              parsed = parse_date(meta(attr, value))

                              if parsed:

                                        pub_date, date_source = parsed, source

                                        break



          # Fallback body extraction for pages with a different layout or missing byline.

          if len(body) < 120:

                    for selector in (

                              "#post-content", "article", ".article-content", ".post-content",

                              ".content-details", ".details-content", ".story-content",

                              ".entry-content", "main"

                    ):

                              for node in soup.select(selector):

                                        clone = BeautifulSoup(str(node), "html.parser")

                                        for junk in clone.select(

                                                  "script,style,nav,footer,header,aside,.related,.social-share,"

                                                  ".advertisement,.breadcrumb,.share,.comments,button"

                                        ):

                                                  junk.decompose()

                                        parts = []

                                        for paragraph in clone.find_all("p"):

                                                  text = clean_text(paragraph.get_text(" ", strip=True))

                                                  if is_non_article_paragraph(text) or date_from_text(text):

                                                            continue

                                                  if len(text) >= 35:

                                                            parts.append(text)

                                        candidate = "\n\n".join(parts)

                                        if len(candidate) > len(body):

                                                  body = candidate

                                                  paragraph_count = len(parts)



          # Metadata is only a fallback; generic publisher names are not article authors.

          if not author:

                    candidate = meta("name", "author") or meta("property", "article:author")

                    if candidate.lower() not in {

                              "the financial express", "financial express", "today the financial express"

                    }:

                              author = candidate

          if not author:

                    byline_tag = soup.select_one(".author, .article-author, .byline")

                    candidate = clean_text(byline_tag.get_text(" ", strip=True)) if byline_tag else ""

                    if candidate.lower() not in {

                              "the financial express", "financial express", "today the financial express"

                    }:

                              author = candidate



          if not pub_date:

                    quality = "missing_publication_date"

          elif len(body) < 120:

                    quality = "short_or_missing_body"

          elif len(body) < 500 and paragraph_count <= 1:

                    quality = "possible_caption_or_short_article"

          else:

                    quality = "normal"



          return {

                    "date": pub_date.isoformat() if pub_date else "",

                    "date_source": date_source or "missing_publication_date",

                    "listing_date": listing_date,
                    "category": category,
                    "headline": headline or listing_headline,
                    "author": author,
                    "author_extraction_status": "found" if author else ("not_present_or_not_detected" if date_index is not None else "byline_unavailable"),

                    "article_text": body,

                    "url": url,

                    "body_length": len(body),

                    "paragraph_count": paragraph_count,

                    "quality_flag": quality,

          }



# ---------------- CLASSIFIER (V9 LOGIC) ----------------

def classify_article(article: dict) -> dict:
    """Conservative classification: company mention alone is not stock relevance."""
    title = clean_text(article.get("headline", ""))
    body = clean_text(article.get("article_text", ""))
    full = f"{title}. {body}"
    category = clean_text(article.get("category", "")).lower()
    company_matches, headline_matches = [], []
    for sector_name, companies in STOCKS.items():
        for stock_name, aliases in companies.items():
            th, bh = contains_any(title, aliases), contains_any(body, aliases)
            if th:
                headline_matches.append({"stock": stock_name, "sector": sector_name, "aliases": th})
            if th or bh:
                company_matches.append({"stock": stock_name, "sector": sector_name,
                                        "headline_aliases": th, "body_aliases": bh})
    market_hits = contains_any(full, LOCAL_MARKET_CUES)
    bd_hits = contains_any(full, BANGLADESH_CUES)
    macro_hits = contains_any(full, MACRO_CUES)
    global_hits = contains_any(full, GLOBAL_CUES)
    financial_hits = contains_any(full, FINANCIAL_CUES)
    sector_hits = {}
    for sec, cues in SECTOR_CUES.items():
        hits, th = contains_any(full, cues), contains_any(title, cues)
        if th or len(hits) >= 2:
            sector_hits[sec] = {"all": hits, "headline": th}

    local_exchange = bool(contains_any(full, ["Dhaka Stock Exchange", "DSE", "Chittagong Stock Exchange",
        "CSE", "Bangladesh Securities and Exchange Commission", "BSEC", "DSEX", "DS30"]))
    finance_context = bool(contains_any(full, [
        "share price", "stock price", "listed company", "listed companies", "earnings", "profit",
        "profits", "revenue", "dividend", "ipo", "rights issue", "shareholding", "stake",
        "quarterly", "annual report", "financial results", "operating income", "turnover",
        "market capitalisation", "market capitalization", "dse", "dhaka stock exchange", "bsec",
        "securities", "brokerage", "investment", "loan", "banking", "production", "capacity",
        "commercial operation", "tariff"]))

    ambiguous = {"Walton", "Robi Axiata", "Power Grid", "Beximco Pharmaceuticals", "ACI", "Eastern Bank"}
    qualified = []
    for m in company_matches:
        in_title = bool(m["headline_aliases"])
        if in_title and (finance_context or m["stock"] not in ambiguous):
            qualified.append(m)
        elif not in_title and finance_context and len(body) >= 250:
            qualified.append(m)
    matched_stocks = list(dict.fromkeys(x["stock"] for x in qualified))
    matched_sectors = list(dict.fromkeys(x["sector"] for x in qualified))
    # An unqualified/ambiguous company-name hit alone is not proof of Bangladesh linkage.
    has_bd = bool(bd_hits or local_exchange or matched_stocks)
    headline_stock_names = list(dict.fromkeys(x["stock"] for x in headline_matches))

    excluded_categories = {
        "sports", "sport", "entertainment", "lifestyle", "photo", "photogallery",
        "prayer", "prayer-timings", "obituary"
    }
    category_excluded = (
        category in excluded_categories
        or category.startswith(("sports-", "photo-", "photogallery-"))
    )
    # Do not use the broad word "match": it can appear in financial contexts.
    title_excluded = bool(contains_any(title, [
        "cricket", "football", "tennis", "sports", "prayer timings",
        "photo:", "pictured", "horoscope"
    ]))
    score = (4*len(matched_stocks) + 3*len(market_hits) + 2*len(macro_hits) + len(financial_hits)
             + sum(len(v["all"]) for v in sector_hits.values()) + (3 if bd_hits else 0)
             + (3 if local_exchange else 0))

    if matched_stocks and has_bd and finance_context and not category_excluded and not title_excluded:
        scope, confidence, reason = "stock_specific", ("high" if headline_stock_names else "medium"), \
            "Target-company mention corroborated by financial/market context"
    elif market_hits and (bd_hits or local_exchange):
        scope, confidence, reason = "broad_market", "high", "Bangladesh exchange/capital-market evidence"
    elif bd_hits and macro_hits:
        scope, confidence, reason = "macroeconomic", "high", "Explicit Bangladesh-linked macroeconomic evidence"
    elif (bd_hits and sector_hits and
          (local_exchange or contains_any(full, [
              "bangladesh energy regulatory commission", "berc",
              "bangladesh power development board", "bpdb", "petrobangla",
              "bangladesh petroleum corporation", "bpc", "btrc",
              "ministry of power", "power division", "ministry of industries",
              "bangladesh steel", "pharmaceutical industry", "mobile operator"
          ])) and not category_excluded and not title_excluded):
        scope, confidence, reason = "sector_specific", "medium", "Bangladesh-linked sector evidence with local institutional/market corroboration"
    elif global_hits and not has_bd:
        scope, confidence, reason = ("international_sector" if sector_hits else "global_macro"), "low", \
            "International story without established Bangladesh linkage"
    elif has_bd and (financial_hits or macro_hits or sector_hits or market_hits):
        scope, confidence, reason = "macroeconomic", "low", "Possible Bangladesh financial relevance; manual validation required"
    else:
        scope, confidence, reason = "unclassified", "low", "Insufficient Bangladesh financial/market evidence"
    if category_excluded or title_excluded:
        confidence, reason = "low", "Non-financial section/headline signal; manual review required"

    evidence = {"category": category, "all_company_matches": company_matches,
        "qualified_company_matches": qualified, "headline_company_matches": headline_matches,
        "bangladesh_hits": bd_hits, "local_exchange_evidence": local_exchange, "market_hits": market_hits,
        "macro_hits": macro_hits, "sector_hits": sector_hits, "global_hits": global_hits,
        "financial_hits": financial_hits, "finance_context": finance_context,
        "category_excluded": category_excluded, "title_excluded": title_excluded}
    return {"stock": "; ".join(matched_stocks), "sector": "; ".join(matched_sectors or list(sector_hits)),
        "market_scope": scope, "financial_score": score, "classification_confidence": confidence,
        "classification_evidence": json.dumps(evidence, ensure_ascii=False),
        "bangladesh_link_strength": "strong" if bd_hits or local_exchange else ("moderate" if has_bd else "none"),
        "market_evidence": "; ".join(market_hits), "sector_evidence": json.dumps(sector_hits, ensure_ascii=False),
        "global_evidence": "; ".join(global_hits), "v9_decision_reason": reason,
        "_has_bd": has_bd, "_category_excluded": category_excluded, "_title_excluded": title_excluded}


def decide(article: dict, classified: dict) -> tuple[str, str]:
    if classified.get("_category_excluded"):
        return "rejected", f"Excluded non-financial section: {article.get('category', '')}"
    if classified.get("_title_excluded"):
        return "rejected", "Excluded non-financial headline signal"
    pub = parse_date(article.get("date"))
    if not pub:
        return "review", "Publication date missing; listing date is not substituted"
    if not DATE_FROM <= pub <= DATE_TO:
        return "review", f"Publication date outside target window: {pub.isoformat()}"
    listing = parse_date(article.get("listing_date"))
    if listing and abs((pub-listing).days) > 1:
        return "review", "Publication/listing date mismatch; manual validation required"
    quality = article.get("quality_flag", "")
    if quality in {"missing_publication_date", "short_or_missing_body", "possible_caption_or_short_article"}:
        return "review", f"Article quality requires manual validation: {quality}"
    if len(clean_text(article.get("headline", ""))) < 12 or len(clean_text(article.get("article_text", ""))) < 120:
        return "review", "Headline or extracted body is too short"
    scope, confidence = classified["market_scope"], classified["classification_confidence"]
    if scope in {"stock_specific", "broad_market", "macroeconomic", "sector_specific"}:
        if classified["_has_bd"] and confidence in {"high", "medium"}:
            return "accepted", "Meets v9.3 Bangladesh financial relevance rules"
        return "review", "Bangladesh relevance or classification confidence requires validation"
    if scope in {"global_macro", "international_sector"}:
        return "review", "International/global story; Bangladesh linkage not established"
    if classified["_has_bd"] and int(classified.get("financial_score", 0)) > 0:
        return "review", "Possible Bangladesh financial relevance; manual classification needed"
    return "rejected", "No sufficient Bangladesh financial/market relevance"


def load_state() -> dict[str, str]:

          frame = read_csv(OUT_STATE)

          if frame.empty or not {"url", "status"}.issubset(frame.columns):

                    return {}

          # Last state entry wins if a URL was retried and later completed.

          return dict(zip(frame["url"], frame["status"]))



def make_row(article: dict, classified: dict) -> dict:

          row = {key: article.get(key, "") for key in (
                    "date", "date_source", "listing_date", "category", "headline", "author",
                    "author_extraction_status", "body_length", "paragraph_count", "quality_flag",
                    "article_text", "url"
          )}

          row.update({

                    "article_id": article_id(article.get("url", "")),

                    "date_mismatch": "",

                    "date_validation": "valid_window" if article.get("date") else "missing_publication_date",

          })

          d_pub, d_listing = parse_date(article.get("date")), parse_date(article.get("listing_date"))

          if d_pub and d_listing and abs((d_pub - d_listing).days) > 1:

                    row["date_mismatch"] = "True"

                    row["date_validation"] = "publication_listing_date_mismatch"

          row.update({k: v for k, v in classified.items() if not k.startswith("_")})

          return row



def flush(accepted, review, rejected, errors, states, validation):

          append_rows(OUT_ACCEPTED, accepted, BASE_COLUMNS)

          append_rows(OUT_REVIEW, review, REVIEW_COLUMNS)

          append_rows(OUT_REJECTED, rejected, REJECT_COLUMNS)

          append_rows(OUT_ERRORS, errors, ERROR_COLUMNS)

          append_rows(OUT_CHECKPOINT, accepted + review + rejected, BASE_COLUMNS)

          append_rows(OUT_STATE, states, STATE_COLUMNS)

          append_rows(OUT_VALIDATION, validation, VALIDATION_COLUMNS)



def process_articles(url_rows: list[dict]):

          state = load_state()

          pending = [

                    row for row in url_rows

                    if state.get(row["url"]) not in {"accepted", "review", "rejected"}

          ]

          print(f"\nArticle extraction: {len(pending)} pending / {len(url_rows)} discovered")

          accepted, review, rejected, errors, states, validation = [], [], [], [], [], []

          for index, item in enumerate(pending, 1):

                    url = item["url"]

                    print(f"\n[{index}/{len(pending)}] {url}")

                    try:

                              article = extract_article(

                                        url, item.get("listing_headline", ""), item.get("listing_date", ""), item.get("category", "")
                              )

                              classified = classify_article(article)

                              decision, reason = decide(article, classified)

                              row = make_row(article, classified)

                              validation.append({

                                        "url": url,

                                        "listing_date": item.get("listing_date", ""),
                                        "category": item.get("category", ""),
                                        "publication_date": article.get("date", ""),

                                        "date_source": article.get("date_source", ""),

                                        "date_mismatch": row["date_mismatch"],

                                        "body_length": article.get("body_length", 0),

                                        "paragraph_count": article.get("paragraph_count", 0),

                                        "quality_flag": article.get("quality_flag", ""),
                                        "author_extraction_status": article.get("author_extraction_status", ""),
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

                              states.append({

                                        "url": url, "status": decision,

                                        "updated_at": datetime.now().isoformat(timespec="seconds"),

                                        "detail": reason,

                              })

                              print(

                                        f"     -> {decision.upper()} | {article['date'] or 'NO DATE'} | "

                                        f"{classified['market_scope']} | {article['quality_flag']} | "

                                        f"{article['headline'][:75]}"

                              )

                    except Exception as exc:

                              print(f"     -> ERROR (retryable): {exc}")

                              errors.append(error_row(url, exc))

                    if index % CHECKPOINT_EVERY == 0:

                              flush(accepted, review, rejected, errors, states, validation)

                              accepted.clear()

                              review.clear()

                              rejected.clear()

                              errors.clear()

                              states.clear()

                              validation.clear()

                              print("     [CHECKPOINT SAVED]")

                    if index < len(pending):

                              pause()

          flush(accepted, review, rejected, errors, states, validation)



def main():

          print("=" * 70)

          print("FINANCIAL EXPRESS SCRAPER v9.3 — ARCHIVE MODE (VALIDATED PILOT)")

          print(f"Mode: {MODE.upper()}")

          if MODE == "test":

                    print("Test dates:", ", ".join(day.isoformat() for day in TEST_DATES))

          elif MODE == "full":

                    print(f"Full archive period: {DATE_FROM} to {DATE_TO}")

                    print("WARNING: full crawl may take a long time.")

          else:

                    raise ValueError("MODE must be 'test' or 'full'")



          print("v9 and earlier output files will not be modified.")

          url_rows = discover_urls()

          if not url_rows:

                    print("No URLs discovered. Check archive form/token/network.")

                    return

          process_articles(url_rows)



          accepted, review, rejected, errors = (
                    read_csv(path) for path in
                    (OUT_ACCEPTED, OUT_REVIEW, OUT_REJECTED, OUT_ERRORS)
          )
          latest_state = load_state()
          state_counts = pd.Series(list(latest_state.values())).value_counts().to_dict()
          error_urls = set(errors["url"].astype(str)) if not errors.empty and "url" in errors.columns else set()
          unresolved_error_urls = error_urls - set(latest_state)
          print("\n" + "=" * 70 + "\nV9.3 SUMMARY")
          print(f"URLs discovered this run: {len(url_rows)}")
          print(
                    f"Latest classified state: Accepted {state_counts.get('accepted', 0)} | "
                    f"Review {state_counts.get('review', 0)} | Rejected {state_counts.get('rejected', 0)} | "
                    f"Unresolved error URLs {len(unresolved_error_urls)}"
          )
          print(
                    f"Append-only output rows: Accepted {len(accepted)} | Review {len(review)} | "
                    f"Rejected {len(rejected)} | Error log rows {len(errors)}"
          )
          if not accepted.empty:

                    dates = pd.to_datetime(accepted["date"], errors="coerce").dropna()

                    if not dates.empty:

                              print(f"Accepted publication dates: {dates.min().date()} to {dates.max().date()}")

                    print("\nAccepted scopes:\n", accepted["market_scope"].value_counts().to_string())

          print("\nInspect URL discovery, validation, accepted and review CSVs before full mode.")

          for path in (

                    OUT_URLS, OUT_ACCEPTED, OUT_REVIEW, OUT_REJECTED, OUT_ERRORS,

                    OUT_VALIDATION, OUT_CHECKPOINT, OUT_STATE

          ):

                    print(" ", path.relative_to(ROOT))



if __name__ == "__main__":

          main()
