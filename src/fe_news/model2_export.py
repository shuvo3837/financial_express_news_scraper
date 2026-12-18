"""Model 2 hand-off: the frozen news feature set (Gate B of DSE Research Plan v4 §4.3 / P7).

Reads ONLY the audited daily news files in data/processed/ and writes data/model2/:

  fe_news_features_model2.csv   one row per (date, ticker), primary period only (2014-01-01 onward),
                                15 frozen news features (5 stock + 5 sector + 5 market) + availability flags
  fe_news_features_model2_manifest.json   sources, SHA-256, row counts, coverage and news-density summary

Rules (DECISION_LOG D-21):
  * the export refuses to run unless data/processed/leakage_audit.csv is all PASS;
  * news-only: nothing from the market/price data is read or written (D-19). Model 2 joins this file to its
    own rows on (date == trading_date, ticker);
  * `date` is the DSE session T whose 14:30 Asia/Dhaka cutoff the news preceded; it is the row of the
    prediction made at the close of T for the T -> T+1 direction. No further lag is needed or allowed;
  * on sessions whose sources were crawled (complete/partial), "no news" is structural: counts are 0 and the
    sentiment features are filled with 0 (neutral). This fill is a constant, not fitted on any data, so it
    cannot leak. `*_has_news` tells the model the 0 means "no article";
  * on not_crawled sessions every feature stays NaN and news_features_available = 0 (never zero news).
"""
from __future__ import annotations

import hashlib
import json
import logging
from datetime import datetime
from pathlib import Path

import pandas as pd

from . import project_path, settings

log = logging.getLogger(__name__)

EXPORT_VERSION = "model2-export-1.0"
BASE = ["news_volume", "has_news", "avg_sentiment", "recency_weighted_sentiment", "recency_window_volume"]
SENTIMENT = ["avg_sentiment", "recency_weighted_sentiment"]
COUNTS = ["news_volume", "has_news", "recency_window_volume"]
FEATURES = [f"{lvl}_{b}" for lvl in ("stock", "sector", "market") for b in BASE]
KEYS = ["date", "ticker", "sector"]
FLAGS = ["news_coverage_status", "news_features_available"]


def _rel(p: Path) -> str:
    try:
        return p.resolve().relative_to(project_path(".").resolve()).as_posix()
    except ValueError:
        return str(p)


def _sha(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def _level(df: pd.DataFrame, prefix: str, src_prefix: str = "") -> pd.DataFrame:
    return df.rename(columns={f"{src_prefix}{b}": f"{prefix}_{b}" for b in BASE})


def _fill(df: pd.DataFrame, prefix: str, observed: pd.Series) -> pd.DataFrame:
    for b in COUNTS:
        c = f"{prefix}_{b}"
        df.loc[observed, c] = df.loc[observed, c].fillna(0)
    for b in SENTIMENT:
        c = f"{prefix}_{b}"
        df.loc[observed, c] = df.loc[observed, c].fillna(0.0)
    return df


def build_panel(stock: pd.DataFrame, sector: pd.DataFrame, market: pd.DataFrame, primary_start: str) -> pd.DataFrame:
    st = _level(stock[KEYS + BASE + ["coverage_status"]], "stock")
    se = _level(sector[["date", "sector"] + BASE], "sector")
    mk = _level(market[["date"] + [f"market_{b}" for b in BASE]], "market", "market_")
    out = st.merge(se, on=["date", "sector"], how="left", validate="many_to_one")
    out = out.merge(mk, on="date", how="left", validate="many_to_one")
    out = out[out["date"] >= primary_start].copy()
    out = out.rename(columns={"coverage_status": "news_coverage_status"})
    observed = out["news_coverage_status"].isin(["complete", "partial"])
    for p in ("stock", "sector", "market"):
        out = _fill(out, p, observed)
    out.loc[~observed, FEATURES] = float("nan")      # unknown session: never report a value
    out["news_features_available"] = observed.astype(int)
    out = out[KEYS + FEATURES + FLAGS].sort_values(["date", "ticker"]).reset_index(drop=True)
    if out.duplicated(["date", "ticker"]).any():
        raise RuntimeError("duplicate (date, ticker) rows in the Model 2 news panel")
    return out


def export(out_dir: Path | None = None) -> dict:
    proc = project_path("data/processed")
    audit = pd.read_csv(proc / "leakage_audit.csv", dtype=str)
    if audit.empty or (audit["result"] != "PASS").any():
        raise RuntimeError("leakage audit is not all PASS: refusing to export Model 2 features")
    primary_start = settings().get("model2", {}).get("primary_start", "2014-01-01")
    srcs = {k: proc / f"daily_{k}_sentiment.csv" for k in ("stock", "sector", "market")}
    frames = {k: pd.read_csv(p, dtype={"date": str}) for k, p in srcs.items()}
    panel = build_panel(frames["stock"], frames["sector"], frames["market"], primary_start)

    out_dir = out_dir or project_path("data/model2")
    out_dir.mkdir(parents=True, exist_ok=True)
    out_csv = out_dir / "fe_news_features_model2.csv"
    panel.to_csv(out_csv, index=False, encoding="utf-8")

    avail = panel[panel.news_features_available == 1]
    by_year = (panel.assign(year=panel.date.str[:4])
               .groupby("year").agg(rows=("ticker", "size"), available=("news_features_available", "sum"),
                                    stock_news_days=("stock_has_news", lambda s: int((s == 1).sum())))
               .reset_index().to_dict(orient="records"))
    man = {
        "export_version": EXPORT_VERSION, "created": datetime.now().isoformat(timespec="seconds"),
        "file": _rel(out_csv), "sha256": _sha(out_csv),
        "join_key": "date == Model 2 trading_date, ticker", "primary_start": primary_start,
        "date_range": [panel.date.min(), panel.date.max()], "rows": int(len(panel)),
        "tickers": sorted(panel.ticker.unique().tolist()), "features": FEATURES, "flags": FLAGS,
        "coverage_rows": panel.news_coverage_status.value_counts().to_dict(),
        "density_on_available_rows": {
            "stock_has_news_share": round(float((avail.stock_has_news == 1).mean()), 4) if len(avail) else None,
            "sector_has_news_share": round(float((avail.sector_has_news == 1).mean()), 4) if len(avail) else None,
            "market_has_news_share": round(float((avail.market_has_news == 1).mean()), 4) if len(avail) else None,
            "stock_has_news_by_ticker": avail.groupby("ticker").stock_has_news.mean().round(4).to_dict(),
        },
        "by_year": by_year,
        "sources": {k: {"file": _rel(p), "sha256": _sha(p)} for k, p in srcs.items()},
        "leakage_audit": {"file": "data/processed/leakage_audit.csv", "sha256": _sha(proc / "leakage_audit.csv"),
                          "all_pass": True},
        "sentiment_validation": "AI-adjudicated labels only (no human annotators); see reports/SENTIMENT_VALIDATION_REPORT.md",
    }
    (out_dir / "fe_news_features_model2_manifest.json").write_text(json.dumps(man, indent=1, default=str),
                                                                   encoding="utf-8")
    log.info("model2 export: %d rows -> %s", len(panel), out_csv)
    return man


__all__ = ["export", "build_panel", "FEATURES", "FLAGS", "EXPORT_VERSION"]
