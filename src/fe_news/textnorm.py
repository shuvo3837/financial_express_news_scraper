"""Text normalisation shared by extraction and tagging."""

from __future__ import annotations

import re
import unicodedata

# Common UTF-8-read-as-cp1252 mojibake seen in FE pages (e.g. "Bangladeshâ€™s").
_MOJIBAKE = {
    "â€™": "'", "â€˜": "'", "â€œ": '"',
    "â€\u009d": '"', "â€“": "-", "â€”": "-",
    "â€¦": "...", "Â ": " ",
}
_QUOTES = str.maketrans({
    "‘": "'", "’": "'", "‚": "'", "‛": "'",
    "“": '"', "”": '"', "„": '"', "´": "'",
    "–": "-", "—": "-", "‐": "-", "‑": "-", "‒": "-", "−": "-",
    " ": " ", "​": "", "﻿": "",
})


def normalize_text(value: str | None) -> str:
    """NFKC, repair common mojibake, straighten quotes/dashes, collapse spaces.

    Case is preserved (case-sensitive aliases depend on it). Paragraph breaks
    (blank lines) are preserved; other whitespace runs collapse to one space.
    """
    if not value:
        return ""
    text = str(value)
    for bad, good in _MOJIBAKE.items():
        if bad in text:
            text = text.replace(bad, good)
    text = unicodedata.normalize("NFKC", text).translate(_QUOTES)
    paragraphs = re.split(r"\n\s*\n", text)
    paragraphs = [re.sub(r"\s+", " ", p).strip() for p in paragraphs]
    return "\n\n".join(p for p in paragraphs if p)


def fold(value: str) -> str:
    """Lower-case, alphanumeric-only fold used for headline comparison."""
    value = normalize_text(value).casefold().replace("&", " and ")
    value = re.sub(r"[^a-z0-9]+", " ", value)
    return re.sub(r"\s+", " ", value).strip()
