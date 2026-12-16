"""Step 18 leakage audit: independent re-checks of article timing and of the
Model 1 + news merge. Each check returns a row with check name, n violations,
and PASS/FAIL. Nothing here modifies data.
"""

from __future__ import annotations

from datetime import date, datetime

import pandas as pd

from .timing import DHAKA, TradingCalendar


def _dt(s: str):
    if not s:
        return None
    d = datetime.fromisoformat(s)
    return (d if d.tzinfo else d.replace(tzinfo=DHAKA)).astimezone(DHAKA)


def audit_articles(articles: pd.DataFrame, cal: TradingCalendar) -> list[dict]:
    rows = []
    a = articles.fillna("")
    v_close, v_dateonly, v_capture, v_cal, v_sens = [], [], [], [], []
    trading = set(cal.days)
    for _, r in a.iterrows():
        fd = r.get("feature_day_primary", "")
        if not fd:
            continue
        fdd = date.fromisoformat(fd)
        if fdd not in trading:
            v_cal.append(r["article_id"])
        pub = _dt(r.get("publication_datetime", "")) if r.get("publication_time", "") else None
        if pub is not None:
            if pub > cal.close_dt(fdd):
                v_close.append(r["article_id"])
        elif r.get("publication_date", ""):
            if fd <= r["publication_date"][:10]:
                v_dateonly.append(r["article_id"])
        else:
            v_capture.append(r["article_id"])   # a feature day without a page date can only come from capture/epoch
        sd = r.get("feature_day_same_day_sensitivity", "")
        if sd and sd > fd:
            v_sens.append(r["article_id"])
    for name, v, desc in [
        ("timed_article_after_cutoff", v_close, "publication_datetime later than close of its feature day"),
        ("date_only_not_previous_day", v_dateonly, "date-only article mapped to its own publication day under the primary rule"),
        ("feature_day_without_page_date", v_capture, "feature day assigned without a page publication date (capture/epoch leak)"),
        ("feature_day_not_trading_day", v_cal, "feature day absent from the trading calendar"),
        ("sensitivity_later_than_primary", v_sens, "same-day sensitivity day later than primary day"),
    ]:
        rows.append({"check": name, "description": desc, "violations": len(v), "examples": ";".join(map(str, v[:5])),
                     "result": "PASS" if not v else "FAIL"})
    return rows


def audit_merge(model1: pd.DataFrame, news: pd.DataFrame, merged: pd.DataFrame, news_cols: list[str],
                model1_feature_cols: list[str]) -> list[dict]:
    rows = []

    def add(name, n, desc, ex=""):
        rows.append({"check": name, "description": desc, "violations": int(n), "examples": ex,
                     "result": "PASS" if n == 0 else "FAIL"})

    add("duplicate_keys_model1", model1.duplicated(["Date", "Ticker"]).sum(), "duplicate (Date, Ticker) in Model 1 table")
    add("duplicate_keys_news", news.duplicated(["Date", "Ticker"]).sum(), "duplicate (Date, Ticker) in news features")
    add("duplicate_keys_merged", merged.duplicated(["Date", "Ticker"]).sum(), "duplicate (Date, Ticker) after merge")
    add("row_count_changed", abs(len(merged) - len(model1)), "merged rows differ from Model 1 rows (multiplication or loss)")
    changed = 0
    m = model1.set_index(["Date", "Ticker"]).sort_index()
    g = merged.set_index(["Date", "Ticker"]).sort_index()
    g = g[~g.index.duplicated()]          # duplicates are reported by their own check
    m = m[~m.index.duplicated()]
    for c in model1_feature_cols:
        if c in g.columns and m.index.isin(g.index).all():
            a, b = m[c], g.loc[m.index, c]
            changed += int(((a != b) & ~(a.isna() & b.isna())).sum())
        else:
            changed += len(m)
    add("model1_features_modified", changed, "Model 1 feature values changed by the merge")
    add("news_missing_after_merge", int(merged[news_cols].isna().any(axis=1).sum()),
        "rows with missing news features (should be filled 0 with has-news=0 inside the news window)")
    return rows
