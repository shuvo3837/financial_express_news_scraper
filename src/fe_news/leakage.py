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


# --------------------------------------------------------------------------------------------
# Feature-level audit (Model 2 methodology 2026-12-16): every daily feature row must be
# reproducible from articles available by that session's 14:30 Asia/Dhaka cutoff.
def contributing_articles(articles: pd.DataFrame, dates: set[str]) -> pd.DataFrame:
    """The article subset build_features() aggregates (same filters)."""
    a = articles.fillna("")
    a = a[(a["feature_day_primary"].astype(str) != "") & (a["financial_relevance"] == "relevant")]
    a = a[a["sentiment_label"].isin(["positive", "negative", "neutral"])]
    return a[a["feature_day_primary"].isin(dates)]


def audit_features(articles: pd.DataFrame, frames: dict[str, pd.DataFrame], cal: TradingCalendar,
                   window: int = 7) -> list[dict]:
    """articles: the scored final articles (with publication_datetime/publication_time when timed;
    `sectors` column). frames: build_features() output. Returns PASS/FAIL rows."""
    rows = []

    def add(name, v, desc):
        v = list(v)
        rows.append({"check": name, "description": desc, "violations": len(v), "examples": ";".join(map(str, v[:5])),
                     "result": "PASS" if not v else "FAIL"})

    cov = frames["coverage"]
    dates = set(cov["date"])
    contrib = contributing_articles(articles, dates)
    # 1. each contributing article was available by the cutoff of the session it feeds
    for r in audit_articles(contrib, cal):
        r = dict(r)
        r["check"] = "contributing_" + r["check"]
        rows.append(r)
    # 2. no feature row on a date outside the verified calendar
    add("feature_row_outside_verified_calendar",
        [d for d in dates if not cal.is_verified(date.fromisoformat(d))],
        "daily feature row on a date that is not a verified DSE trading day")
    days = sorted(dates)
    idx = {d: i for i, d in enumerate(days)}

    def split(v):
        return [x for x in str(v).split(";") if x]

    def recount(frame, key_col, art_keys):
        bad_vol, bad_rec = [], []
        per = {}
        for fd, keys in zip(contrib["feature_day_primary"], art_keys):
            for k in keys:
                per[(fd, k)] = per.get((fd, k), 0) + 1
        for r in frame.itertuples(index=False):
            k = getattr(r, key_col) if key_col else "ALL"
            exp = per.get((r.date, k), 0)
            vol = getattr(r, "news_volume" if key_col else "market_news_volume")
            if vol != vol and r.coverage_status != "not_crawled":
                bad_vol.append(f"{r.date}/{k}:NaN on {r.coverage_status} row")
            got = 0 if (vol != vol) else int(vol)          # NaN (not crawled, no news) == 0 observed
            if got != exp:
                bad_vol.append(f"{r.date}/{k}:{got}!={exp}")
            i = idx[r.date]
            exp_w = sum(per.get((days[j], k), 0) for j in range(max(0, i - window + 1), i + 1))
            rv = getattr(r, "recency_window_volume" if key_col else "market_recency_window_volume")
            if rv != rv:
                # NaN = window total unknown because session T's own sources were not crawled;
                # allowed ONLY on not_crawled rows (no future information involved)
                if r.coverage_status != "not_crawled":
                    bad_rec.append(f"{r.date}/{k}:NaN on {r.coverage_status} row")
            elif int(rv) != exp_w:
                bad_rec.append(f"{r.date}/{k}:{int(rv)}!={exp_w}")
        return bad_vol, bad_rec

    tick_keys = [split(v) for v in contrib.get("tickers", pd.Series([""] * len(contrib)))]
    sv, sr = recount(frames["stock"], "ticker", tick_keys)
    add("stock_volume_not_reproducible", sv, "stock news_volume differs from a recount of articles assigned to that session")
    add("stock_recency_uses_other_than_past_window", sr,
        f"recency_window_volume differs from a recount over the {window} sessions ending at t (future or wrong days)")
    sec_keys = [split(v) for v in contrib.get("sectors", pd.Series([""] * len(contrib)))]
    cv, cr = recount(frames["sector"], "sector", sec_keys)
    add("sector_volume_not_reproducible", cv, "sector news_volume differs from recount")
    add("sector_recency_uses_other_than_past_window", cr, "sector recency window differs from recount")
    mk_keys = [["ALL"] if str(v).strip().lower() in ("true", "1", "yes") else [] for v in contrib.get("is_market_news", [])]
    mv, mr = recount(frames["market"], None, mk_keys)
    add("market_volume_not_reproducible", mv, "market_news_volume differs from recount")
    add("market_recency_uses_other_than_past_window", mr, "market recency window differs from recount")
    return rows
