
import requests
from bs4 import BeautifulSoup
import re

URLS = [
    "https://today.thefinancialexpress.com.bd/first-page/larger-pcbs-see-fall-in-operating-profits-in-‘13",
    "https://today.thefinancialexpress.com.bd/first-page/uncertainties-loom-over-economy-says-mcci",
    "https://today.thefinancialexpress.com.bd/first-page/another-nbfi-on-the-anvil-1661880898",
]

session = requests.Session()
session.headers.update({
    "User-Agent": "Mozilla/5.0 Chrome/124.0.0.0 Safari/537.36"
})

for url in URLS:
    print("\n" + "=" * 80)
    print("URL:", url)

    response = session.get(url, timeout=35)
    print("HTTP:", response.status_code)

    soup = BeautifulSoup(response.text, "html.parser")
    container = soup.select_one("#post-content")

    if not container:
        print("POST CONTENT NOT FOUND")
        continue

    print("\n--- HEADINGS ---")
    for h in container.find_all(["h1", "h2"]):
        print(h.name, repr(h.get_text(" ", strip=True)))

    print("\n--- ALL PARAGRAPHS ---")
    for i, p in enumerate(container.find_all("p")):
        text = " ".join(p.get_text(" ", strip=True).split())
        if text:
            print(f"P{i}: {text[:350]}")

    print("\n--- POSSIBLE AUTHOR ELEMENTS ---")
    for tag in container.find_all(
        ["span", "div", "strong", "a", "small"]
    ):
        text = " ".join(tag.get_text(" ", strip=True).split())
        if text and (
            re.search(r"report|correspondent|islam|kabir|editor", text, re.I)
            or "|" in text
        ):
            if len(text) < 250:
                print(tag.name, tag.get("class"), repr(text))

    print("\n--- DATE METADATA ---")
    for tag in soup.find_all("meta"):
        name = tag.get("name") or tag.get("property") or ""
        if any(x in name.lower() for x in ["date", "author", "published"]):
            print(name, tag.get("content"))

    print("\n--- END ---")
