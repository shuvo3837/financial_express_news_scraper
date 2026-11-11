import requests
from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlparse
from datetime import datetime

BASE = "https://today.thefinancialexpress.com.bd/archive"

session = requests.Session()
session.headers.update({
    "User-Agent": "Mozilla/5.0 Chrome/124.0.0.0 Safari/537.36"
})

# Step 1: Get archive page and CSRF token
response = session.get(BASE, timeout=35)
print("Archive GET:", response.status_code)

soup = BeautifulSoup(response.text, "html.parser")

token_tag = soup.find("input", {"name": "_token"})

if not token_tag:
    print("ERROR: CSRF token not found.")
    print("Forms:", [str(f)[:500] for f in soup.find_all("form")])
    raise SystemExit

token = token_tag.get("value")
print("CSRF token found:", bool(token))

# Step 2: Test three dates
test_dates = [
    "01-01-2014",
    "15-02-2015",
    "31-08-2022",
]

for archive_date in test_dates:

    print("\nTesting:", archive_date)

    response = session.post(
        BASE,
        data={
            "_token": token,
            "archdate": archive_date
        },
        timeout=35,
        allow_redirects=True
    )

    print("Status:", response.status_code)
    print("Final URL:", response.url)

    soup = BeautifulSoup(response.text, "html.parser")

    found = {}

    for a in soup.find_all("a", href=True):

        href = a["href"].strip()
        headline = " ".join(a.get_text(" ", strip=True).split())

        url = urljoin(response.url, href)
        parsed = urlparse(url)

        if parsed.netloc != "today.thefinancialexpress.com.bd":
            continue

        if not headline or len(headline) < 12:
            continue

        if not parsed.path or parsed.path.count("/") < 2:
            continue

        if any(x in parsed.path.lower() for x in [
            "/archive", "/category", "/author",
            "/search", "/cdn-cgi"
        ]):
            continue

        if parsed.path.lower().endswith(
            (".jpg", ".jpeg", ".png", ".pdf")
        ):
            continue

        found[url] = headline

    print("Candidate article links:", len(found))

    for url, headline in list(found.items())[:5]:
        print("-", headline[:100])
        print(" ", url)