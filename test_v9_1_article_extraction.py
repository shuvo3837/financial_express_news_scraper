
import csv
import re
import time
import random
from pathlib import Path
from datetime import datetime
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

BASE = "https://today.thefinancialexpress.com.bd/archive"

TEST_DATES = [
    "01-01-2014",
    "15-02-2015",
    "31-08-2022",
]

ARTICLES_PER_DATE = 5
TIMEOUT = 35

OUT = Path("data/processed/financial_express_v9_1_extraction_validation.csv")
OUT.parent.mkdir(parents=True, exist_ok=True)

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 Chrome/124.0.0.0 Safari/537.36"
    )
}

session = requests.Session()
session.headers.update(HEADERS)

MONTH_DATE = re.compile(
    r"\b(?:January|February|March|April|May|June|July|August|"
    r"September|October|November|December)\s+"
    r"\d{1,2},\s+\d{4}"
    r"(?:\s+\d{1,2}:\d{2}(?::\d{2})?)?",
    re.I,
)


def clean(text):
    return re.sub(r"\s+", " ", text or "").strip()


def get_archive_urls(archive_date):
    response = session.get(BASE, timeout=TIMEOUT)
    response.raise_for_status()

    soup = BeautifulSoup(response.text, "html.parser")
    token_tag = soup.find("input", {"name": "_token"})

    if not token_tag:
        raise RuntimeError("Archive CSRF token not found")

    response = session.post(
        BASE,
        data={
            "_token": token_tag.get("value"),
            "archdate": archive_date,
        },
        timeout=TIMEOUT,
    )
    response.raise_for_status()

    soup = BeautifulSoup(response.text, "html.parser")
    found = {}

    for a in soup.find_all("a", href=True):
        url = urljoin(response.url, a["href"].strip())
        headline = clean(a.get_text(" ", strip=True))
        parsed = urlparse(url)

        if parsed.netloc != "today.thefinancialexpress.com.bd":
            continue

        if len(headline) < 12 or parsed.path.count("/") < 2:
            continue

        if any(x in parsed.path.lower() for x in (
            "/archive", "/category", "/author",
            "/search", "/cdn-cgi"
        )):
            continue

        if parsed.path.lower().endswith(
            (".jpg", ".jpeg", ".png", ".pdf")
        ):
            continue

        found[url] = headline

    return list(found.items())[:ARTICLES_PER_DATE]


def extract_article(url, listing_date, listing_headline):
    response = session.get(url, timeout=TIMEOUT)
    response.raise_for_status()

    soup = BeautifulSoup(response.text, "html.parser")

    container = soup.select_one("#post-content")

    headline_tag = soup.select_one(
        "#post-content h1.single-heading"
    ) or soup.select_one("h1.single-heading")

    headline = clean(
        headline_tag.get_text(" ", strip=True)
        if headline_tag else listing_headline
    )

    author = ""
    byline_raw = ""
    publication_date = ""
    date_source = "missing_publication_date"
    body = ""
    paragraph_count = 0

    if container:
        paragraphs = container.find_all("p")

        date_index = None

        for i, p in enumerate(paragraphs):
            text = clean(p.get_text(" ", strip=True))
            match = MONTH_DATE.search(text)

            if match:
                date_text = match.group(0)

                try:
                    parsed = datetime.strptime(
                        date_text,
                        "%B %d, %Y %H:%M:%S"
                    )
                except ValueError:
                    try:
                        parsed = datetime.strptime(
                            date_text,
                            "%B %d, %Y %H:%M"
                        )
                    except ValueError:
                        parsed = datetime.strptime(
                            date_text.split("  ")[0],
                            "%B %d, %Y"
                        )

                publication_date = parsed.date().isoformat()
                date_source = "post_content_byline"
                date_index = i

                byline_raw = clean(text[:match.start()]).strip(
                    " |:-"
                )

                if "|" in byline_raw:
                    author = clean(
                        byline_raw.split("|", 1)[0]
                    )

                break

        if date_index is not None:
            body_paragraphs = []

            for p in paragraphs[date_index + 1:]:
                text = clean(p.get_text(" ", strip=True))

                if len(text) > 20:
                    body_paragraphs.append(text)

            body = " ".join(body_paragraphs)
            paragraph_count = len(body_paragraphs)

    if not body:
        # Diagnostic fallback only. Keep this article under review.
        fallback = soup.select_one(
            "article, .article-content, .content-details"
        )

        if fallback:
            for junk in fallback.select(
                "script, style, nav, footer, header, aside"
            ):
                junk.decompose()

            body = clean(fallback.get_text(" ", strip=True))
            paragraph_count = len(fallback.find_all("p"))

    if not container:
        extraction_status = "missing_post_content"
    elif not publication_date:
        extraction_status = "missing_publication_date"
    elif len(body) < 120:
        extraction_status = "short_body"
    elif len(body) < 500 and paragraph_count <= 1:
        extraction_status = "possible_caption_or_short_article"
    else:
        extraction_status = "extracted_check_manually"

    return {
        "listing_date": listing_date,
        "publication_date": publication_date,
        "date_source": date_source,
        "headline": headline,
        "listing_headline": listing_headline,
        "author": author,
        "byline_raw": byline_raw,
        "article_text": body,
        "body_length": len(body),
        "paragraph_count": paragraph_count,
        "extraction_status": extraction_status,
        "url": url,
        "http_status": response.status_code,
    }


def main():
    results = []

    for archive_date in TEST_DATES:
        listing_date = datetime.strptime(
            archive_date, "%d-%m-%Y"
        ).date().isoformat()

        print(f"\n{'=' * 65}")
        print("ARCHIVE DATE:", listing_date)

        try:
            candidates = get_archive_urls(archive_date)
            print("Selected candidates:", len(candidates))
        except Exception as exc:
            print("ARCHIVE ERROR:", exc)
            continue

        for index, (url, listing_headline) in enumerate(
            candidates, 1
        ):
            print(f"\n[{index}/{len(candidates)}] {url}")

            try:
                row = extract_article(
                    url,
                    listing_date,
                    listing_headline
                )
                results.append(row)

                print("Headline:", row["headline"][:100])
                print("Date:", row["publication_date"] or "MISSING")
                print("Author:", row["author"] or "NOT FOUND")
                print("Body length:", row["body_length"])
                print("Paragraphs:", row["paragraph_count"])
                print("Status:", row["extraction_status"])

            except Exception as exc:
                print("ARTICLE ERROR:", repr(exc))
                results.append({
                    "listing_date": listing_date,
                    "url": url,
                    "listing_headline": listing_headline,
                    "extraction_status": "request_or_extraction_error",
                    "error": str(exc)[:500],
                })

            time.sleep(random.uniform(2, 3))

    if results:
        columns = list(dict.fromkeys(
            key for row in results for key in row
        ))

        with OUT.open(
            "w", newline="", encoding="utf-8-sig"
        ) as f:
            writer = csv.DictWriter(
                f, fieldnames=columns, extrasaction="ignore"
            )
            writer.writeheader()
            writer.writerows(results)

    print("\n" + "=" * 65)
    print("EXTRACTION TEST FINISHED")
    print("Articles tested:", len(results))
    print("Output:", OUT)


if __name__ == "__main__":
    main()
