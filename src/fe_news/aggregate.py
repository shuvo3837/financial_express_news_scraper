"""Step 17: daily (date, ticker) news features. Plan v3: company, sector and
market news counts and mean sentiment; a has-news flag so that no news is not
read as neutral; 1, 3 and 7-day windows and an exponentially weighted sentiment;
no more than about 20 news features.

Input: article-level rows with feature_day_* (from timing.feature_day), tags,
relevance and a sentiment score in [-1, 1] (P(pos) - P(neg) of the selected
model). Windows are in TRADING days and only look backwards: the 3-day window
for day t covers trading days t-2..t, so no feature uses an article mapped to a
later day.

19 features (all prefixed news_):
  company: has_1d, count_1d, sent_1d, count_3d, sent_3d, count_7d, sent_7d, sent_ewm
  sector : has_1d, count_1d, sent_3d, sent_7d, sent_ewm
  market : has_1d, count_1d, sent_1d, sent_3d, sent_7d, sent_ewm   -> 8 + 5 + 6 = 19
Mean sentiment with no articles in the window is 0 and must be read together
with the matching count / has flag.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

EWM_HALFLIFE_DAYS = 3.0   # trading days; fixed a priori (not tuned on test data)
SECTOR_EXCLUDED: set[str] = set()   # 12-stock universe: every stock is in sector analysis (BEXIMCO no longer in the panel)

FEATURES = [
    "news_company_has_1d", "news_company_count_1d", "news_company_sent_1d", "news_company_count_3d",
    "news_company_sent_3d", "news_company_count_7d", "news_company_sent_7d", "news_company_sent_ewm",
    "news_sector_has_1d", "news_sector_count_1d", "news_sector_sent_3d", "news_sector_sent_7d", "news_sector_sent_ewm",
    "news_market_has_1d", "news_market_count_1d", "news_market_sent_1d", "news_market_sent_3d", "news_market_sent_7d",
    "news_market_sent_ewm",
]


def _split(s) -> list[str]:
    if s is None or (isinstance(s, float) and np.isnan(s)):
        return []
    return [x.strip() for x in str(s).replace(",", ";").split(";") if x.strip()]


def _daily_stats(days: pd.DatetimeIndex, rows: pd.DataFrame) -> pd.DataFrame:
    """rows: columns day, sentiment. Returns per trading day: n, sum."""
    g = rows.groupby("day")["sentiment"].agg(["count", "sum"]) if len(rows) else pd.DataFrame(columns=["count", "sum"])
    return g.reindex(days, fill_value=0).astype(float)


def _windows(st: pd.DataFrame, prefix: str, which: dict) -> pd.DataFrame:
    out = pd.DataFrame(index=st.index)
    for w in (1, 3, 7):
        n = st["count"].rolling(w, min_periods=1).sum()
        s = st["sum"].rolling(w, min_periods=1).sum()
        if f"count_{w}d" in which:
            out[f"{prefix}_count_{w}d"] = n
        if f"sent_{w}d" in which:
            out[f"{prefix}_sent_{w}d"] = np.where(n > 0, s / n.where(n > 0, 1), 0.0)
    if "has_1d" in which:
        out[f"{prefix}_has_1d"] = (st["count"] > 0).astype(int)
    if "sent_ewm" in which:
        # EWM of the daily mean, carried through no-news days with decay toward 0
        alpha = 1 - 0.5 ** (1 / EWM_HALFLIFE_DAYS)
        daily_mean = np.where(st["count"] > 0, st["sum"] / st["count"].where(st["count"] > 0, 1), 0.0)
        e, acc = np.zeros(len(st)), 0.0
        for i, v in enumerate(daily_mean):
            acc = (1 - alpha) * acc + alpha * v
            e[i] = acc
        out[f"{prefix}_sent_ewm"] = e
    return out


def build_daily_features(articles: pd.DataFrame, trading_days: list, tickers: list[str], sector_of: dict[str, str],
                         rule: str = "primary") -> pd.DataFrame:
    """articles needs: feature_day_primary, feature_day_same_day_sensitivity, company_tags, sector_tags,
    market_wide, financial_relevance, sentiment. Only financially relevant articles are used."""
    col = "feature_day_primary" if rule == "primary" else "feature_day_same_day_sensitivity"
    days = pd.DatetimeIndex(sorted(pd.to_datetime(pd.Series(trading_days)).unique()))
    a = articles[(articles["financial_relevance"] == "relevant") & articles[col].astype(str).str.len().gt(0)].copy()
    a["day"] = pd.to_datetime(a[col])
    a = a[a["day"].isin(days)]
    a["sentiment"] = a["sentiment"].astype(float).clip(-1, 1)
    comp, sect = [], []
    for _, r in a.iterrows():
        for t in _split(r["company_tags"]):
            comp.append((t, r["day"], r["sentiment"]))
        for s in _split(r["sector_tags"]):
            sect.append((s, r["day"], r["sentiment"]))
    comp = pd.DataFrame(comp, columns=["key", "day", "sentiment"])
    sect = pd.DataFrame(sect, columns=["key", "day", "sentiment"])
    mkt = a[a["market_wide"].astype(str).str.lower().isin(("true", "1", "yes"))][["day", "sentiment"]]
    mw = _windows(_daily_stats(days, mkt), "news_market", {"has_1d", "count_1d", "sent_1d", "sent_3d", "sent_7d", "sent_ewm"})
    sector_cache = {}
    frames = []
    for t in tickers:
        cw = _windows(_daily_stats(days, comp[comp["key"] == t]), "news_company",
                      {"has_1d", "count_1d", "sent_1d", "count_3d", "sent_3d", "count_7d", "sent_7d", "sent_ewm"})
        sec = sector_of.get(t)
        if t in SECTOR_EXCLUDED or not sec:
            sw = pd.DataFrame(0.0, index=days, columns=["news_sector_has_1d", "news_sector_count_1d", "news_sector_sent_3d",
                                                         "news_sector_sent_7d", "news_sector_sent_ewm"])
        else:
            if sec not in sector_cache:
                sector_cache[sec] = _windows(_daily_stats(days, sect[sect["key"] == sec]), "news_sector",
                                             {"has_1d", "count_1d", "sent_3d", "sent_7d", "sent_ewm"})
            sw = sector_cache[sec]
        f = pd.concat([cw, sw, mw], axis=1)
        f.insert(0, "Ticker", t)
        f.index.name = "Date"
        frames.append(f.reset_index())
    out = pd.concat(frames, ignore_index=True)
    out = out[["Date", "Ticker"] + FEATURES]
    int_cols = [c for c in FEATURES if "_has_" in c or "_count_" in c]
    out[int_cols] = out[int_cols].astype(int)
    return out
