"""Reproducible cleaning: extracted articles -> final / rejected / review tables.

Steps (all deterministic; inputs are never modified):
  1. five-level de-duplication (fe_news.dedup): exact URL, URL variants, identical
     headline+date, headline similarity, body shingles. Merges need body evidence.
  2. timing + provenance (fe_news.finalize): leakage-safe feature day, archive URL,
     inclusion decision with reasons.
  3. text cleaning: HTML-artifact removal, entity unescaping, whitespace and
     boilerplate normalisation of headline and body (original text kept in the raw file).
  4. split:
       rejected  -> not an article we can use (duplicate, non-article page, no page
                    date, slug collision, outside 2012-01-01..END, body too short)
       review    -> usable but flagged for a human check (weekday mismatch: EXCLUDED
                    from final; unresolved duplicate candidate / ambiguous entity:
                    kept in final and listed here with in_final=True)
       final     -> everything else, one row per unique article
Missing values stay empty (explicit null), never guessed.
"""

from __future__ import annotations

import html
import re
from datetime import date
from pathlib import Path

import pandas as pd

from .dedup import deduplicate
from .finalize import finalize

CLEAN_VERSION = "clean-1.0"
SOURCE_NAME = "The Financial Express (Bangladesh)"
MIN_BODY_CHARS = 150
PERIOD_START = date(2012, 1, 1)
_TAG = re.compile(r"<[^>]{1,200}>")
_WS = re.compile(r"[ \t ​]+")
BOILERPLATE = [re.compile(p, re.I) for p in (
    r"^\s*(share|share this|share on)\s*(news|article)?\s*:?\s*$",
    r"^\s*(follow us on|subscribe to)\b.*$",
    r"^\s*(read more|also read)\s*:.*$",
    r"^\s*advertisement\s*$",
)]

FINAL_COLUMNS = [
    "article_id", "source", "original_url", "canonical_url", "archive_url", "archive_capture_timestamp",
    "headline", "article_body", "author", "section", "publication_date", "publication_timestamp",
    "publication_timestamp_utc", "timestamp_interpretation", "date_source", "company_names", "tickers", "sector",
    "article_type", "news_level", "is_stock_news", "is_sector_news", "is_market_news", "is_macro_news",
    "financial_relevance", "relevance_confidence", "classification_reason",
    "sentiment_label", "sentiment_score", "sentiment_method", "extraction_status",
    "feature_day_primary", "feature_day_same_day_sensitivity", "feature_day_calendar_verified", "timing_rule",
    "timestamp_status", "calendar_status", "alignment_reason", "date_raw",
    "source_host", "url_family", "fetch_via", "retrieval_timestamp", "later_edit_risk", "body_sha1",
    "article_text_length", "duplicate_group_id", "n_duplicates_merged", "review_flags", "non_panel_entities",
    "dictionary_version", "extractor_version", "classify_version", "clean_version",
]


def clean_text(s: str) -> str:
    if not s:
        return ""
    s = html.unescape(_TAG.sub(" ", s)).replace("\\'", "'").replace('\\"', '"')
    lines = []
    for line in s.splitlines():
        line = _WS.sub(" ", line).strip()
        if not line or any(rx.match(line) for rx in BOILERPLATE):
            continue
        lines.append(line)
    return "\n".join(lines)


def clean_headline(s: str) -> str:
    return _WS.sub(" ", html.unescape(_TAG.sub(" ", s or ""))).strip().strip("|").strip()


def reject_reason(r: pd.Series, end: date) -> str:
    reasons = [x for x in str(r.get("exclusion_reason", "")).split(";") if x]
    d = r.get("publication_date") or ""
    if d:
        try:
            dd = date.fromisoformat(d[:10])
            if dd < PERIOD_START or dd > end:
                reasons.append("outside_target_period")
        except ValueError:
            reasons.append("unparseable_publication_date")
    if r.get("extraction_status") == "ok" and len(r.get("article_body") or "") < MIN_BODY_CHARS:
        reasons.append("body_too_short")
    return ";".join(dict.fromkeys(reasons))


def run(articles_csv: Path, work_dir: Path, out_dir: Path, end: date) -> dict:
    work_dir.mkdir(parents=True, exist_ok=True)
    out_dir.mkdir(parents=True, exist_ok=True)
    dd = work_dir / "dedup.csv"
    mp = work_dir / "duplicate_map.csv"
    rv = work_dir / "dedup_review.csv"
    fin = work_dir / "finalized.csv"
    dstats = deduplicate(articles_csv, dd, mp, rv)
    fstats = finalize(articles_csv, mp, fin)
    a = pd.read_csv(fin, dtype=str, keep_default_na=False)
    a["headline"] = a["headline"].map(clean_headline)
    a["article_body"] = a["full_article_text"].map(clean_text)
    a["section"] = a["source_section"]
    a["source"] = SOURCE_NAME
    a["sector"] = a["sectors"]
    a["publication_timestamp"] = a.apply(lambda r: r["publication_datetime"] if r["publication_time"] else "", axis=1)
    a["publication_timestamp_utc"] = a.apply(lambda r: r["publication_datetime_utc"] if r["publication_time"] else "", axis=1)
    sizes = a[a.duplicate_group_id != ""].groupby("duplicate_group_id").size()
    a["n_duplicates_merged"] = a.apply(lambda r: str(int(sizes.get(r["duplicate_group_id"], 1)) - 1)
                                       if r["duplicate_group_id"] and r["merge_decision"] != "merged_duplicate" else "0",
                                       axis=1)
    for c in ("sentiment_label", "sentiment_score", "sentiment_method"):
        a[c] = a[c] if c in a.columns else ""
    a["clean_version"] = CLEAN_VERSION
    a["reject_reason"] = a.apply(lambda r: reject_reason(r, end), axis=1)
    # Methodology 2026-12-16: an otherwise valid article whose publication date is missing or
    # unreliable is kept in the REVIEW dataset (excluded from final / features), not rejected.
    DATE_UNRELIABLE = {"no_page_publication_date", "listing_vs_page_date_conflict", "unparseable_publication_date"}
    rs = a.reject_reason.str.split(";").map(lambda xs: {x.split(":")[0] for x in xs if x})
    date_review = rs.map(lambda s: bool(s) and s <= DATE_UNRELIABLE) & (a.extraction_status == "ok")
    a.loc[date_review, "reject_reason"] = ""
    a["date_review_flag"] = date_review.map(lambda v: "date_unreliable" if v else "")
    rej = a[a.reject_reason != ""].copy()
    ok = a[a.reject_reason == ""].copy()

    rv_df = pd.read_csv(rv, dtype=str, keep_default_na=False) if rv.exists() else pd.DataFrame(columns=["article_id"])
    dup_review_ids = set(rv_df.article_id) | set(rv_df.get("related_article_id", pd.Series(dtype=str)))
    review_rows = []
    for r in ok.itertuples(index=False):
        reasons, exclude = [], False
        if r.date_review_flag:
            reasons.append("date_unreliable:" + (str(getattr(r, "exclusion_reason", "")) or "date"))
            exclude = True
        if str(getattr(r, "weekday_mismatch", "")).lower() in ("true", "1"):
            reasons.append("weekday_mismatch_in_page_date")
            exclude = True
        if r.article_id in dup_review_ids:
            reasons.append("unresolved_duplicate_candidate")
        if r.review_flags:
            reasons.append("entity_flag:" + r.review_flags)
        if reasons:
            review_rows.append({"article_id": r.article_id, "review_reason": ";".join(reasons), "in_final": not exclude})
    review_idx = pd.DataFrame(review_rows, columns=["article_id", "review_reason", "in_final"])
    excluded = set(review_idx[~review_idx.in_final.astype(bool)].article_id) if len(review_idx) else set()
    final = ok[~ok.article_id.isin(excluded)]
    review = ok.merge(review_idx, on="article_id", how="inner")

    final[FINAL_COLUMNS].to_csv(out_dir / "final_news_2012_2026.csv", index=False, encoding="utf-8-sig")
    rej_cols = ["article_id", "reject_reason", "canonical_url", "original_url", "headline", "publication_date",
                "section", "extraction_status", "duplicate_group_id", "canonical_record_id", "duplicate_reason",
                "article_text_length", "fetch_via", "raw_html_path"]
    rej[[c for c in rej_cols if c in rej.columns]].to_csv(out_dir / "rejected_news.csv", index=False, encoding="utf-8-sig")
    review[["review_reason", "in_final"] + FINAL_COLUMNS].to_csv(out_dir / "review_news.csv", index=False,
                                                                 encoding="utf-8-sig")
    reasons = rej.reject_reason.str.split(";").explode().str.split(":").str[0].value_counts().to_dict()
    return {"input_rows": len(a), "final": len(final), "rejected": len(rej), "review": len(review),
            "review_excluded_from_final": len(excluded), "reject_reasons": reasons, "dedup": dstats,
            "finalize_calendar": fstats.get("calendar")}
