import re
import time
import requests

from pathlib import Path
from bs4 import BeautifulSoup
from urllib.parse import urljoin

BASE = "https://today.thefinancialexpress.com.bd"
ARCHIVE_URL = BASE + "/archive"

TESTS = [
    {
        "date": "29-01-2014",
        "slug": "speaker-nominates-panel-of-chairmen",
        "title": "Speaker nominates panel of chairmen",
    },
    {
        "date": "21-12-2017",
        "slug": "turkish-pm-seeks-global-support-for-rohingyas-1513791059",
        "title": "Turkish PM seeks global support for Rohingyas",
    },
]

session = requests.Session()
session.headers.update({
    "User-Agent": "Mozilla/5.0 (compatible; AcademicResearch/1.0)"
})

print("=" * 70)
print("FINANCIAL EXPRESS CROSS-YEAR ARCHIVE VALIDATION")
print("=" * 70)

# Get CSRF token
r = session.get(ARCHIVE_URL, timeout=30)
r.raise_for_status()

soup = BeautifulSoup(r.text, "html.parser")
token_input = soup.select_one('input[name="_token"]')

if not token_input:
    raise SystemExit("CSRF token not found")

token = token_input["value"]
print("Archive form: HTTP", r.status_code)
print("CSRF token: found")

results = []

for test in TESTS:
    print("\n" + "-" * 65)
    print("Testing:", test["date"])

    try:
        response = session.post(
            ARCHIVE_URL,
            data={
                "_token": token,
                "archdate": test["date"],
            },
            timeout=45,
            allow_redirects=True,
        )

        print("HTTP:", response.status_code)
        print("Final URL:", response.url)

        if response.status_code != 200:
            print("Request failed.")
            continue

        page = BeautifulSoup(response.text, "html.parser")
        matches = []

        for a in page.find_all("a", href=True):
            href = a["href"].strip()
            full_url = urljoin(response.url, href)

            if test["slug"].lower() in full_url.lower():
                matches.append({
                    "title": a.get_text(" ", strip=True),
                    "url": full_url,
                })

        if matches:
            print("GROUND TRUTH: FOUND")

            for item in matches:
                print("Title:", item["title"])
                print("URL:", item["url"])

            results.append({
                "date": test["date"],
                "found": True,
                "url": matches[0]["url"],
            })

        else:
            print("GROUND TRUTH: NOT FOUND")
            results.append({
                "date": test["date"],
                "found": False,
                "url": "",
            })

    except Exception as e:
        print("ERROR:", repr(e))

    time.sleep(3)

print("\n" + "=" * 70)
print("FINAL SUMMARY")
print("=" * 70)

for item in results:
    print(item["date"], "FOUND" if item["found"] else "NOT FOUND",
          item["url"])

print("\nValidation completed.")
