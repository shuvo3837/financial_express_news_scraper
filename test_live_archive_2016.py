import os
import re
import time
import requests
import pandas as pd

from pathlib import Path
from bs4 import BeautifulSoup
from urllib.parse import urljoin

BASE = "https://today.thefinancialexpress.com.bd"
ARCHIVE_URL = BASE + "/archive"

TARGET_SLUG = "stocks-edge-higher-for-2nd-straight-week-of-2016"
TARGET_TITLE = "Stocks edge higher for 2nd straight week of 2016"
ARCHIVE_DATE = "16-01-2016"

OUT = Path("data/interim/archive_2016-01-16_response.html")

email = os.getenv("FE_CONTACT_EMAIL", "").strip()

if not email:
    print("WARNING: FE_CONTACT_EMAIL is not set.")
    print("Set your institutional email before running, if available.")

headers = {
    "User-Agent": (
        f"Academic research contact: {email}"
        if email else
        "Mozilla/5.0 (compatible; AcademicResearch/1.0)"
    )
}

session = requests.Session()
session.headers.update(headers)

print("=" * 70)
print("FINANCIAL EXPRESS LIVE ARCHIVE TEST")
print("=" * 70)

# 1. GET archive page
print("\n[1] Fetching archive form...")

try:
    response = session.get(ARCHIVE_URL, timeout=30)
    print("GET status:", response.status_code)
    print("Final URL:", response.url)
    print("Content-Type:", response.headers.get("Content-Type"))

    response.raise_for_status()

except Exception as e:
    print("GET FAILED:", repr(e))
    raise SystemExit(1)

soup = BeautifulSoup(response.text, "html.parser")

token_input = soup.select_one('input[name="_token"]')

if not token_input or not token_input.get("value"):
    print("CSRF token not found.")
    print("Available forms:")

    for form in soup.find_all("form"):
        print(
            "Action:", form.get("action"),
            "| Method:", form.get("method")
        )

    raise SystemExit(1)

token = token_input["value"]

print("CSRF token found: YES (value hidden)")

# Inspect form structure without printing token
for form in soup.find_all("form"):
    print(
        "Form action:", form.get("action"),
        "| Method:", form.get("method")
    )

# 2. POST archive date
print("\n[2] Submitting archive date:", ARCHIVE_DATE)

payload = {
    "_token": token,
    "archdate": ARCHIVE_DATE,
}

try:
    result = session.post(
        ARCHIVE_URL,
        data=payload,
        timeout=45,
        allow_redirects=True
    )

    print("POST status:", result.status_code)
    print("Final URL:", result.url)
    print("Content-Type:", result.headers.get("Content-Type"))
    print("Response length:", len(result.text))

except Exception as e:
    print("POST FAILED:", repr(e))
    raise SystemExit(1)

# 3. Save response HTML
OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text(result.text, encoding="utf-8")

print("\nSaved HTML:", OUT)

if result.status_code != 200:
    print("Archive response was not HTTP 200.")
    raise SystemExit(1)

# 4. Extract article-like links
page = BeautifulSoup(result.text, "html.parser")

links = []

for a in page.find_all("a", href=True):
    href = a["href"].strip()
    title = a.get_text(" ", strip=True)

    if not href:
        continue

    full_url = urljoin(result.url, href)

    if "/print/" in full_url or re.search(
        r"/(first-page|stock-corporate|trade-market|last-page|metro-news|country|world)/",
        full_url
    ):
        links.append({
            "title": title,
            "url": full_url
        })

# Deduplicate
unique = {}
for item in links:
    unique[item["url"]] = item

links = list(unique.values())

print("\n[3] Listing results")
print("Article-like unique links:", len(links))

# 5. Search target
matches = []

for item in links:
    combined = (item["title"] + " " + item["url"]).lower()

    if (
        TARGET_SLUG.lower() in combined
        or TARGET_TITLE.lower() in combined
    ):
        matches.append(item)

print("\n[4] Ground-truth article check")

if matches:
    print("TARGET FOUND:", len(matches))

    for item in matches:
        print("TITLE:", item["title"])
        print("URL:", item["url"])

else:
    print("TARGET NOT FOUND in extracted article links.")

# 6. Print a sample of listing
print("\n[5] First 30 article-like links")

for i, item in enumerate(links[:30], 1):
    print(f"{i:02d}. {item['title'][:100]}")
    print("    ", item["url"])

# 7. Diagnostic text
print("\n[6] Page diagnostics")

print("Page title:", page.title.get_text(" ", strip=True) if page.title else "N/A")

text = page.get_text(" ", strip=True)

for keyword in ["16 January 2016", "16-01-2016", "Archive"]:
    print(f"Contains '{keyword}':", keyword.lower() in text.lower())

print("\nTEST COMPLETE")
