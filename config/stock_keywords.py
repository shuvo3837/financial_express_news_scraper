"""Backward-compatible view of the AUTHORITATIVE dictionary.

The single source of truth is config/company_aliases.json (plus
sector_keywords.json, market_keywords.json, ambiguous_terms.json). This module
only *derives* the old STOCK_KEYWORDS / SECTORS shapes from those files so that
any legacy code expecting them reads the same dictionary. Do not edit lists
here; edit the JSON files.

For tagging, never match these lists directly: use
    from fe_news.tagging import get_tagger; get_tagger().tag(headline, body)
which applies word boundaries, case rules, context requirements, vetoes and
non-panel masking. Raw substring matching of these lists reproduces the
false positives documented in reports/step11.
"""

from __future__ import annotations

import json
from pathlib import Path

_DIR = Path(__file__).resolve().parent


def _load(name: str) -> dict:
    return json.loads((_DIR / name).read_text(encoding="utf-8"))


_CA = _load("company_aliases.json")
_SEC = _load("sector_keywords.json")

PANEL = {c["ticker"]: c for c in _CA["companies"]}
STOCK_KEYWORDS: dict[str, list[str]] = {}
for _a in _CA["aliases"]:
    STOCK_KEYWORDS.setdefault(_a["ticker"], []).append(_a["alias"])

SECTOR_OF = {t: c["analysis_sector"] for t, c in PANEL.items()}
PANEL_SECTOR_AS_FILED = {t: c["panel_sector"] for t, c in PANEL.items()}
SECTORS = {name: s["strong_terms"] + s.get("strong_terms_cs", []) for name, s in _SEC["sectors"].items()}
SECTOR_GENERIC_TERMS = {name: s["generic_terms"] for name, s in _SEC["sectors"].items()}

assert len(PANEL) == 12, "the research universe must contain exactly 12 stocks (2026-12-16)"
