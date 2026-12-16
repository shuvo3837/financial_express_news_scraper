"""Financial Express English news pipeline (Model 2, Steps 11-16).

Stages are deliberately separate modules:
    urls        URL parsing, host/family classification, canonicalisation
    dates       byline / metadata / URL-epoch date parsing with provenance
    extract     HTML -> article fields (headline, dates, author, body, section)
    tagging     company / sector / market tagging (authoritative dictionary)
    relevance   financial relevance (NOT sentiment)
    httpclient  polite HTTP with retries, backoff, robots awareness
    registry    SQLite registry for resumable discovery / download / extraction
    cdx         resumable Wayback CDX inventory
    discovery   FE live-archive + dated section listing discovery
    collect     raw HTML download (never overwrites)
    process     extraction + tagging over the raw HTML store
    dedup       five-level de-duplication with a mapping table
"""

from __future__ import annotations

import json
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
CONFIG_DIR = PROJECT_ROOT / "config"
PIPELINE_VERSION = "fe-news-1.0.0"


def load_json(name: str) -> dict:
    with open(CONFIG_DIR / name, encoding="utf-8") as fh:
        return json.load(fh)


def settings() -> dict:
    return load_json("settings.json")


def project_path(rel: str) -> Path:
    p = PROJECT_ROOT / rel
    return p
