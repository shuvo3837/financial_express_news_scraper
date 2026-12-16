import re
import time
import requests
import pandas as pd

from pathlib import Path
from bs4 import BeautifulSoup
from urllib.parse import urlsplit, urlunsplit

# ==========================================
# CONFIGURATION
# ==========================================

INPUT = Path("data/interim/cdx_inventory_2012_2026.csv")

OUTPUT = Path(
    "data/interim/print_url_probe_2016_audit.csv"
)

UA = {
    "User-Agent": "Mozilla/5.0 (Academic Research)"
}

DATE_RE = re.compile(
    r"(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)"
    r",?\s+(\d{1,2}\s+[A-Za-z]+\s+\d{4})",
    re.IGNORECASE
)

# ==========================================
# CANONICAL URL
# ==========================================

def canonicalize(url):

    p = urlsplit(str(url).strip())

    hostname = (p.hostname or "").lower()

    if not hostname:
        return None

    # Remove default ports only
    netloc = hostname

    if p.port and p.port not in (80, 443):
        netloc = f"{hostname}:{p.port}"

    return urlunsplit((
        "https",
        netloc,
        p.path,
        p.query,
        ""
    ))

# ==========================================
# LOAD INVENTORY
# ==========================================

if not INPUT.exists():
    raise FileNotFoundError(INPUT)

df = pd.read_csv(
    INPUT,
    dtype=str
).fillna("")

print("=" * 65)
print("FINANCIAL EXPRESS PRINT URL PROBE")
print("=" * 65)

print("Inventory rows:", len(df))

# Select print URLs
pr = df[
    df["original"].str.contains(
        "/print/",
        regex=False,
        na=False
    )
].copy()

pr["canon"] = pr["original"].apply(canonicalize)

pr = pr.dropna(subset=["canon"])

pr = pr.drop_duplicates("canon")

print("Unique canonical print URLs:", len(pr))

if pr.empty:
    print("No print URLs found.")
    raise SystemExit(1)

# ==========================================
# STRATIFIED SAMPLE
# ==========================================

# Sample across capture years rather than allowing
# recent years to dominate the sample.

samples = []

for year, group in pr.groupby("capture_year"):

    n = min(6, len(group))

    samples.append(
        group.sample(
            n=n,
            random_state=42
        )
    )

sample = pd.concat(
    samples,
    ignore_index=True
)

# Maximum 60 URLs
if len(sample) > 60:
    sample = sample.sample(
        n=60,
        random_state=42
    )

print("\nSample size:", len(sample))

print("\nCapture-year sample distribution:")
print(
    sample["capture_year"]
    .value_counts()
    .sort_index()
    .to_string()
)

# ==========================================
# REQUEST SESSION
# ==========================================

session = requests.Session()
session.headers.update(UA)

results = []

# ==========================================
# FETCH AND EXTRACT
# ==========================================

for i, (_, row) in enumerate(sample.iterrows(), 1):

    url = row["canon"]

    print(f"\n[{i}/{len(sample)}] {url}")

    status = None
    publish_date = None
    headline = ""
    error = ""

    try:

        response = session.get(
            url,
            timeout=30
        )

        status = response.status_code

        if status == 200:

            soup = BeautifulSoup(
                response.text,
                "html.parser"
            )

            h1 = soup.select_one(
                "h1.single-heading"
            )

            if h1:
                headline = h1.get_text(
                    " ",
                    strip=True
                )

            # Search page text for publication date
            text = soup.get_text(
                " ",
                strip=True
            )

            # Prioritize byline area where available
            byline_candidates = []

            for element in soup.select(
                "#post-content p"
            )[:8]:

                byline_candidates.append(
                    element.get_text(" ", strip=True)
                )

            search_text = " ".join(
                byline_candidates
            )

            match = DATE_RE.search(search_text)

            # Fallback to page text
            if not match:
                match = DATE_RE.search(text[:10000])

            if match:
                publish_date = pd.to_datetime(
                    match.group(1),
                    format="%d %B %Y",
                    errors="coerce"
                )

                if pd.notna(publish_date):
                    publish_date = publish_date.date()

            print("HTTP:", status)
            print("Headline:", headline[:100])
            print("Publication date:", publish_date)

        else:
            error = f"HTTP {status}"
            print(error)

    except Exception as e:

        error = repr(e)[:200]
        print("ERROR:", error)

    results.append({

        "capture_year": row["capture_year"],
        "url": url,
        "http_status": status,
        "headline": headline,
        "publish_date": publish_date,
        "publish_year": (
            publish_date.year
            if publish_date
            else None
        ),
        "error": error,

    })

    time.sleep(2.5)

# ==========================================
# SAVE RESULTS
# ==========================================

out = pd.DataFrame(results)

OUTPUT.parent.mkdir(
    parents=True,
    exist_ok=True
)

out.to_csv(
    OUTPUT,
    index=False,
    encoding="utf-8-sig"
)

# ==========================================
# FINAL REPORT
# ==========================================

print("\n" + "=" * 65)
print("PROBE SUMMARY")
print("=" * 65)

print("Total tested:", len(out))

print(
    "HTTP 200:",
    (out["http_status"] == 200).sum()
)

print(
    "Publication dates found:",
    out["publish_date"].notna().sum()
)

print("\nPublication-year distribution:")

print(
    out["publish_year"]
    .value_counts(dropna=False)
    .sort_index()
    .to_string()
)

print("\nCapture year vs publication year:")

print(
    out.groupby(
        ["capture_year", "publish_year"],
        dropna=False
    ).size().to_string()
)

print("\nUndated pages:")

print(
    out.loc[
        out["publish_date"].isna(),
        ["capture_year", "http_status", "headline", "url"]
    ].to_string(index=False)
)

print("\nSaved:", OUTPUT)

print("\nProbe completed.")

