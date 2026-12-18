"""Daily stock / sector / market sentiment features (news side only; no prices).

Alignment (leakage-safe; see docs/NEWS_FEATURE_ENGINEERING.md):
  * every article carries feature_day_primary = the first DSE trading day t whose
    prediction cutoff (market close 14:30 Asia/Dhaka) is at or after the moment the
    article was available (fe_news.timing.feature_day). Date-only articles use the
    previous-day rule (usable from the first trading day AFTER the publication date).
    Weekend / holiday news therefore lands on the next trading session.
  * the row for trading day t aggregates only articles with feature_day_primary == t;
    windowed / recency features use feature days <= t only.
  * archive capture timestamps and URL epochs are never used.

Coverage: for trading day t the contributing publication dates are
  (previous trading day, t - 1]  (primary rule). source_days_crawled counts those
dates whose edition was fully collected. coverage_status = complete | partial |
not_crawled. Rows with not_crawled carry NULL sentiment AND NULL counts: missing
data is never reported as "no news".
"""

from __future__ import annotations

import math
from datetime import date, timedelta

import numpy as np
import pandas as pd

from .timing import TradingCalendar

FEATURES_VERSION = "features-1.0"
RECENCY_WINDOW = 7          # trading days, including t
RECENCY_HALFLIFE = 3.0      # trading days; fixed a priori

STOCK_COLS = ["date", "ticker", "sector", "news_volume", "positive_count", "negative_count", "neutral_count",
              "avg_sentiment", "net_sentiment", "pos_neg_balance", "sentiment_intensity",
              "recency_weighted_sentiment", "recency_window_volume", "has_news",
              "source_days_total", "source_days_crawled", "coverage_status", "calendar_verified", "primary_period",
              "features_version"]


def _split(v) -> list[str]:
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return []
    return [x.strip() for x in str(v).split(";") if x.strip()]


def _truthy(v) -> bool:
    return str(v).strip().lower() in ("true", "1", "yes")


def coverage_table(cal: TradingCalendar, crawled_dates: set[date], start: date, end: date,
                   limited_dates: set[date] | None = None, primary_start: date | None = None) -> pd.DataFrame:
    """limited_dates: dates that were collected but whose SOURCE is known to be incomplete
    (2012-2013 legacy domain: only what the Wayback Machine captured). They count as crawled,
    but a day that depends on one can be at best `partial`, never `complete`."""
    limited_dates = limited_dates or set()
    rows = []
    days = [d for d in cal.days if start <= d <= end]
    prev = None
    for t in days:
        # primary rule: an article dated D maps to the first trading day > D, i.e. D in [prev, t-1]
        src = []
        d = prev if prev else t - timedelta(days=1)
        while d <= t - timedelta(days=1):
            src.append(d)
            d += timedelta(days=1)
        n_c = sum(1 for x in src if x in crawled_dates)
        status = "complete" if src and n_c == len(src) else ("not_crawled" if n_c == 0 else "partial")
        if status == "complete" and any(x in limited_dates for x in src):
            status = "partial"
        rows.append({"date": t.isoformat(), "source_days_total": len(src), "source_days_crawled": n_c,
                     "coverage_status": status, "calendar_verified": cal.is_verified(t),
                     "primary_period": bool(primary_start is not None and t >= primary_start)})
        prev = t
    return pd.DataFrame(rows)


def _agg(g: pd.DataFrame) -> dict:
    n = len(g)
    pos = int((g.sentiment_label == "positive").sum())
    neg = int((g.sentiment_label == "negative").sum())
    neu = n - pos - neg
    s = g.sentiment_score.astype(float)
    return {"news_volume": n, "positive_count": pos, "negative_count": neg, "neutral_count": neu,
            "avg_sentiment": round(float(s.mean()), 4) if n else np.nan,
            "net_sentiment": round((pos - neg) / n, 4) if n else np.nan,
            "pos_neg_balance": round((pos - neg) / (pos + neg), 4) if (pos + neg) else np.nan,
            "sentiment_intensity": round(float(s.abs().mean()), 4) if n else np.nan}


def _recency(day_index: dict[str, int], days: list[str], per_day_scores: dict[str, list[float]]) -> dict[str, tuple]:
    """EWM over the last RECENCY_WINDOW trading days (<= t): weight 0.5 ** (age / half-life)."""
    out = {}
    for t in days:
        i = day_index[t]
        num = den = 0.0
        vol = 0
        for age in range(RECENCY_WINDOW):
            j = i - age
            if j < 0:
                break
            sc = per_day_scores.get(days[j])
            if not sc:
                continue
            w = 0.5 ** (age / RECENCY_HALFLIFE)
            num += w * sum(sc)
            den += w * len(sc)
            vol += len(sc)
        out[t] = (round(num / den, 4) if den else np.nan, vol)
    return out


def _panel(arts: pd.DataFrame, keys: list[str], key_name: str, cov: pd.DataFrame, extra: dict | None = None) -> pd.DataFrame:
    days = cov["date"].tolist()
    day_index = {d: i for i, d in enumerate(days)}
    rows = []
    for k in keys:
        a = arts[arts["_key"] == k]
        by_day = {d: g for d, g in a.groupby("feature_day_primary")}
        rec = _recency(day_index, days, {d: g.sentiment_score.astype(float).tolist() for d, g in by_day.items()})
        for c in cov.itertuples(index=False):
            g = by_day.get(c.date, a.iloc[0:0])
            r = {"date": c.date, key_name: k, **(extra or {}).get(k, {}), **_agg(g)}
            r["recency_weighted_sentiment"], r["recency_window_volume"] = rec[c.date]
            r["has_news"] = int(r["news_volume"] > 0)
            r.update({"source_days_total": c.source_days_total, "source_days_crawled": c.source_days_crawled,
                      "coverage_status": c.coverage_status, "calendar_verified": c.calendar_verified,
                      "primary_period": c.primary_period,
                      "features_version": FEATURES_VERSION})
            if c.coverage_status == "not_crawled" and r["news_volume"] == 0:
                for f in ("news_volume", "positive_count", "negative_count", "neutral_count", "has_news",
                          "recency_window_volume"):
                    r[f] = np.nan          # unknown, not zero
            rows.append(r)
    return pd.DataFrame(rows)


def build_features(articles: pd.DataFrame, cal: TradingCalendar, crawled_dates: set[date], start: date, end: date,
                   tickers: dict[str, str], limited_dates: set[date] | None = None,
                   primary_start: date | None = None) -> dict[str, pd.DataFrame]:
    """articles: included, de-duplicated rows with sentiment. tickers: ticker -> sector."""
    a = articles.copy()
    a = a[(a["feature_day_primary"].astype(str) != "") & (a["financial_relevance"] == "relevant")]
    a = a[a["sentiment_label"].isin(["positive", "negative", "neutral"])]
    cov = coverage_table(cal, crawled_dates, start, end, limited_dates, primary_start)
    a = a[a["feature_day_primary"].isin(set(cov["date"]))]

    st = a.assign(_key=a["tickers"].apply(_split)).explode("_key")
    st = st[st["_key"].isin(tickers)]
    stock = _panel(st, sorted(tickers), "ticker", cov, {t: {"sector": s} for t, s in tickers.items()})
    stock = stock[STOCK_COLS]

    sectors = sorted(set(tickers.values()))
    se = a.assign(_key=a["sectors"].apply(_split)).explode("_key")
    se = se[se["_key"].isin(sectors)]
    sector = _panel(se, sectors, "sector", cov)
    sector = sector[["date", "sector"] + [c for c in STOCK_COLS if c not in ("date", "ticker", "sector")]]

    mk = a[a["is_market_news"].apply(_truthy)].assign(_key="MARKET")
    market = _panel(mk, ["MARKET"], "scope", cov).drop(columns=["scope"])
    market = market.rename(columns={c: f"market_{c}" for c in market.columns
                                    if c not in ("date", "source_days_total", "source_days_crawled",
                                                 "coverage_status", "calendar_verified", "primary_period",
                                                 "features_version")})
    fin = _panel(a.assign(_key="ALL"), ["ALL"], "scope", cov).drop(columns=["scope"])
    mac = _panel(a[a["is_macro_news"].apply(_truthy)].assign(_key="MACRO"), ["MACRO"], "scope", cov).drop(columns=["scope"])
    keep = ["news_volume", "positive_count", "negative_count", "avg_sentiment", "pos_neg_balance"]
    market = market.merge(fin[["date"] + keep].rename(columns={c: f"financial_{c}" for c in keep}), on="date")
    market = market.merge(mac[["date", "news_volume", "avg_sentiment"]].rename(
        columns={"news_volume": "macro_news_volume", "avg_sentiment": "macro_avg_sentiment"}), on="date")
    return {"stock": stock, "sector": sector, "market": market, "coverage": cov}
