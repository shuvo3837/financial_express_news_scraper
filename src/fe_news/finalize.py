"""Turn extracted + de-duplicated article CSVs into deliverable tables (Step 14 pilot,
Step 16 corpus): adds leakage-safe timing columns, provenance labels and an
explicit inclusion decision. Nothing is deleted: excluded rows stay in the file
with `include_in_corpus=False` and an `exclusion_reason`.
"""

from __future__ import annotations

import glob
from datetime import time
from pathlib import Path

import pandas as pd

from . import settings
from .timing import TradingCalendar, feature_day


def load_calendar(extend: bool = True) -> TradingCalendar:
    """Trading days observed in the Model 1 price files (dates only; no prices are read into
    this project's outputs), extended with unverified Sun-Thu days to the configured range."""
    from datetime import date
    t = settings().get("timing", {})
    src = t.get("trading_calendar_source", "")
    hh, mm = (int(x) for x in t.get("market_close_local", "14:30").split(":"))
    files = [Path(p) for p in glob.glob(src.split(" (")[0])]
    cal = TradingCalendar.from_price_csvs(files, time(hh, mm))
    ext = t.get("calendar_extension")
    if extend and ext and ext.get("enabled", True):
        cal = cal.extended(date.fromisoformat(ext["start"]), date.fromisoformat(ext["end"]))
    return cal


def exclusion_reason(r: pd.Series) -> str:
    reasons = []
    if r.get("merge_decision") == "merged_duplicate":
        reasons.append("duplicate_of:" + str(r.get("canonical_record_id")))
    if r.get("date_conflict"):
        reasons.append("listing_vs_page_date_conflict")
    if not r.get("publication_date"):
        reasons.append("no_page_publication_date")
    if r.get("extraction_status") != "ok":
        reasons.append("extraction_" + str(r.get("extraction_status")))
    return ";".join(reasons)


def finalize(articles_csv: Path, dup_map_csv: Path | None, out_csv: Path, cal: TradingCalendar | None = None) -> dict:
    cal = cal or load_calendar()
    a = pd.read_csv(articles_csv, dtype=str, keep_default_na=False)
    if dup_map_csv and Path(dup_map_csv).exists():
        m = pd.read_csv(dup_map_csv, dtype=str, keep_default_na=False)
        a = a.merge(m[["article_id", "duplicate_group_id", "canonical_record_id", "duplicate_reason", "merge_decision"]],
                    on="article_id", how="left")
    for c in ("duplicate_group_id", "canonical_record_id", "duplicate_reason", "merge_decision"):
        if c not in a.columns:
            a[c] = ""
        a[c] = a[c].fillna("")
    timing = a.apply(lambda r: feature_day(cal, r["publication_date"], r["publication_time"], r["publication_datetime"]),
                     axis=1, result_type="expand")
    a = pd.concat([a, timing], axis=1)
    a["timestamp_interpretation"] = a.apply(
        lambda r: ("page datetime, Asia/Dhaka (UTC+6)" + (" converted from UTC" if "utc_converted" in r["time_source"] else ""))
        if r["publication_time"] else ("date only (page); no time - previous-day rule" if r["publication_date"] else "no page date"),
        axis=1)
    a["archive_url"] = a.apply(lambda r: r["fetch_url"] if str(r["fetch_via"]).startswith("wayback") else "", axis=1)
    a["feature_day_calendar_verified"] = a["feature_day_primary"].apply(
        lambda d: "" if not d else str(cal.is_verified(__import__("datetime").date.fromisoformat(d))))
    a["extraction_method"] = a["layout"] + "@" + a["extractor_version"]
    a["retrieval_timestamp"] = a["collection_timestamp"]
    a["exclusion_reason"] = a.apply(exclusion_reason, axis=1)
    a["include_in_corpus"] = a["exclusion_reason"] == ""
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    a.to_csv(out_csv, index=False, encoding="utf-8-sig")
    inc = a[a.include_in_corpus]
    return {"rows": len(a), "included": len(inc), "excluded": int((~a.include_in_corpus).sum()),
            "exclusion_reasons": a.loc[~a.include_in_corpus, "exclusion_reason"].str.split(";").explode()
                                   .str.split(":").str[0].value_counts().to_dict(),
            "timing_rules": inc["timing_rule"].value_counts().to_dict(),
            "calendar": f"{cal.first}..{cal.last} ({len(cal.days)} days, close {cal.close_local})"}
