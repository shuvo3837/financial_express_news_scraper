"""URL pre-filter by headline text in the slug (plan Section 5.3: 'pre-filter by
headline text in the URL, then fetch').

This is a recall-oriented PRIORITY score, never a deletion rule:
  tier 1  slug names a panel company (ambiguous short names included on purpose)
  tier 2  slug carries market / sector / macro vocabulary
  tier 3  none of the above (kept in the inventory, fetched last / deferred)
  tier 0  no slug text (legacy numeric IDs) -> unknown, kept at priority 2
Priority 1 = tier 1 or a stock/trade/economy section; 2 = tier 0/2 or other
priority section; 3 = everything else.
"""

from __future__ import annotations

import re
from functools import lru_cache

from . import load_json, settings

TIER2_WORDS = {
    "stock", "stocks", "share", "shares", "dse", "cse", "bsec", "sec", "ipo", "ipos", "bourse", "bourses",
    "index", "dsex", "turnover", "investor", "investors", "dividend", "dividends", "profit", "profits", "loss",
    "earnings", "eps", "listed", "listing", "market", "markets", "capital", "bond", "bonds", "sukuk",
    "bank", "banks", "banking", "loan", "loans", "deposit", "deposits", "credit", "npl", "npls", "lending",
    "pharma", "pharmaceutical", "pharmaceuticals", "drug", "drugs", "medicine", "medicines", "api",
    "telecom", "telecommunication", "mobile", "operator", "operators", "spectrum", "btrc", "4g", "5g",
    "power", "electricity", "gas", "energy", "fuel", "oil", "lng", "lpg", "diesel", "petrobangla", "bpdb", "bpc",
    "steel", "cement", "rod", "auto", "automobile", "automobiles", "engineering", "welding",
    "economy", "economic", "inflation", "taka", "dollar", "remittance", "remittances", "reserve", "reserves",
    "export", "exports", "import", "imports", "budget", "revenue", "tax", "vat", "nbr", "gdp", "imf",
    "tariff", "price", "prices", "trade", "investment", "invest", "fdi", "company", "companies", "firm", "firms",
}
PRIORITY1_SECTIONS = {"stock-corporate", "trade-market", "detailed-dse-trading", "stock", "economy", "trade",
                      "trade-commodities", "budget"}


@lru_cache(maxsize=1)
def _company_slug_patterns() -> list[re.Pattern]:
    ca = load_json("company_aliases.json")
    pats = set()
    for a in ca["aliases"]:
        slug = re.sub(r"[^a-z0-9]+", "-", a["alias"].lower()).strip("-")
        if slug:
            pats.add(slug)
    return [re.compile(r"(?:^|-)" + re.escape(p) + r"(?:-|$)") for p in sorted(pats, key=len, reverse=True)]


def slug_tier(slug: str) -> int:
    if not slug:
        return 0
    s = re.sub(r"-\d{10}$", "", slug.lower())
    if not re.search(r"[a-z]", s):
        return 0
    for rx in _company_slug_patterns():
        if rx.search(s):
            return 1
    words = set(s.split("-"))
    return 2 if words & TIER2_WORDS else 3


def priority_for(tier: int, section: str) -> int:
    sec = (section or "").lower()
    prio_sections = set(settings()["collection"]["priority_sections"])
    if tier == 1 or sec in PRIORITY1_SECTIONS:
        return 1
    if tier in (0, 2) or sec in prio_sections:
        return 2
    return 3
