"""End-to-end dataset build (`fe_pipeline.py build-dataset`): registry -> raw -> clean ->
sentiment -> daily features. Re-runnable at any point of the progressive crawl; every
output states what it covers. Never deletes raw HTML or registry rows.

Steps
  1. process   every fetched page (fetch_state=done) -> data/interim/build/all_extracted.csv
  2. clean     dedup + timing + cleaning -> data/clean/{final_news_2012_2026,rejected_news,review_news}.csv
  3. sentiment LM + FinBERT on the final articles, cached by (article_id, body_sha1) in
               data/interim/build/sentiment_cache.csv, so a re-run scores only new / changed articles
  4. raw       data/raw/all_news_raw.csv (every extracted record, incl. duplicates and rejects),
               data/raw/failed_articles.csv, data/raw/crawl_checkpoint.json
  5. features  data/processed/{article_sentiment,daily_stock_sentiment,daily_sector_sentiment,
               daily_market_sentiment,daily_coverage}.csv
"""

from __future__ import annotations

import json
import logging
import sqlite3
from datetime import date, datetime, timezone
from pathlib import Path

import pandas as pd

from . import project_path, settings
from .clean import FINAL_COLUMNS, SOURCE_NAME
from .clean import run as clean_run
from .features import FEATURES_VERSION, build_features
from .finalize import load_calendar
from .process import process
from .sentiment_run import score_frame

log = logging.getLogger(__name__)

BUILD_VERSION = "build-1.0"
MAX_ATTEMPTS = 3                                  # = collect default --max-attempts
LIVE_BUSINESS_SECTIONS_FROM = date(2013, 11, 1)  # today-host business sections: none on sampled 2013-10-17, present every day from 2013-11-01
RAW_COLUMNS = ["article_id", "source", "original_url", "canonical_url", "archive_url", "archive_capture_timestamp",
               "headline", "article_body", "author", "section", "publication_date", "publication_timestamp",
               "company_names", "tickers", "sector", "article_type", "financial_relevance", "relevance_confidence",
               "sentiment_label", "sentiment_score", "extraction_status",
               "source_host", "fetch_via", "retrieval_timestamp", "raw_html_path", "body_sha1",
               "merge_decision", "duplicate_group_id", "in_final_dataset", "reject_reason"]
SENT_COLS = ["sentiment_lm_label", "sentiment_lm_score", "lm_positive", "lm_negative",
             "sentiment_finbert_label", "sentiment_finbert_score", "finbert_p_pos", "finbert_p_neg", "finbert_p_neu"]
ARTICLE_SENTIMENT_COLUMNS = ["article_id", "publication_date", "feature_day_primary", "feature_day_same_day_sensitivity",
                             "feature_day_calendar_verified", "timing_rule", "headline", "tickers", "sector",
                             "is_stock_news", "is_sector_news", "is_market_news", "is_macro_news", "news_level",
                             "article_type", "financial_relevance", "relevance_confidence",
                             "sentiment_label", "sentiment_score", "sentiment_method"] + SENT_COLS


# ---------------------------------------------------------------- coverage evidence
def crawled_dates(con: sqlite3.Connection) -> tuple[set[date], set[date], dict]:
    """(crawled, limited, stats).

    crawled: edition dates that were collected:
      * live archive: crawl_days.status = 'complete'
      * legacy domain (Wayback): dates whose every registered legacy URL is terminal (done/failed)
    limited: crawled dates whose business news depends on an incomplete source, i.e. dates before
      LIVE_BUSINESS_SECTIONS_FROM (legacy Wayback captures only). Features on days fed by
      a limited date are at best `partial`.
    """
    live = {date.fromisoformat(d) for (d,) in con.execute("SELECT day FROM crawl_days WHERE status='complete'")}
    # per article key (collect fetches one variant per key): terminal = some variant done, or a
    # variant failed MAX_ATTEMPTS times (the collector's own retry limit)
    rows = con.execute("""SELECT d, COUNT(*), SUM(term) FROM (
                            SELECT substr(u.legacy_date,1,10) AS d, COALESCE(u.article_key, u.canonical_url) AS k,
                                   MAX(CASE WHEN s.status='done' OR (s.status='failed' AND s.n_attempts >= ?)
                                       THEN 1 ELSE 0 END) AS term
                            FROM urls u LEFT JOIN fetch_state s ON s.canonical_url = u.canonical_url
                            WHERE u.host_key = 'legacy' AND u.is_article_candidate = 1
                              AND COALESCE(u.priority, 9) <= 9 AND u.legacy_date >= '2012'
                            GROUP BY 1, 2) GROUP BY d""", (MAX_ATTEMPTS,)).fetchall()
    legacy = set()
    for d, n, term in rows:
        try:
            dd = date.fromisoformat(d[:10])
        except ValueError:
            continue
        if n and term == n:
            legacy.add(dd)
    crawled = live | legacy
    limited = {d for d in crawled if d < LIVE_BUSINESS_SECTIONS_FROM}
    stats = {"live_complete_days": len(live), "legacy_terminal_days": len(legacy), "crawled_days": len(crawled),
             "limited_days": len(limited)}
    return crawled, limited, stats


def checkpoint(con: sqlite3.Connection, crawl_stats: dict) -> dict:
    q = lambda sql: [list(r) for r in con.execute(sql).fetchall()]  # noqa: E731
    return {
        "written_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "build_version": BUILD_VERSION,
        "note": ("Snapshot of crawl state. The registry data/interim/checkpoints/fe_registry.sqlite is the "
                 "authoritative, resumable checkpoint (tables crawl_days, fetch_state, cdx_batches); "
                 "re-running `crawl` / `crawl-legacy` / `cdx` resumes from it."),
        "coverage": crawl_stats,
        "fetch_state": dict(q("SELECT status, COUNT(*) FROM fetch_state GROUP BY 1")),
        "crawl_days_by_status": dict(q("SELECT status, COUNT(*) FROM crawl_days GROUP BY 1")),
        "crawl_months": [{"month": m, "days": n, "complete": c} for m, n, c in
                         q("SELECT substr(day,1,7), COUNT(*), SUM(status='complete') FROM crawl_days GROUP BY 1 ORDER BY 1")],
        "legacy_months": [{"month": m, "urls": n, "terminal": t} for m, n, t in q(
            """SELECT substr(u.legacy_date,1,7), COUNT(*), SUM(CASE WHEN s.status IN ('done','failed') THEN 1 ELSE 0 END)
               FROM urls u LEFT JOIN fetch_state s ON s.canonical_url=u.canonical_url
               WHERE u.host_key='legacy' AND u.legacy_date >= '2012' AND u.legacy_date < '2014' GROUP BY 1 ORDER BY 1""")],
        "cdx_batches_by_status": dict(q("SELECT status, COUNT(*) FROM cdx_batches GROUP BY 1")),
    }


# ---------------------------------------------------------------- sentiment with cache
def finbert_scope() -> set[str]:
    """financial_relevance classes that get FinBERT (settings sentiment.finbert_scope). LM runs on all."""
    return set(settings().get("sentiment", {}).get("finbert_scope", ["relevant", "uncertain"]))


def score_with_cache(final: pd.DataFrame, cache_csv: Path, use_finbert: bool = True) -> pd.DataFrame:
    """Score LM for every article and FinBERT for articles in finbert_scope(); reuse the cache
    keyed by (article_id, body_sha1). An article that enters the scope later (re-tagging) but
    has only LM in the cache is re-scored."""
    key = ["article_id", "body_sha1"]
    cache = pd.read_csv(cache_csv, dtype=str, keep_default_na=False) if cache_csv.exists() else         pd.DataFrame(columns=key + SENT_COLS)
    has_fb = {(a, b) for a, b, lab in zip(cache.article_id, cache.body_sha1, cache.sentiment_finbert_label)
              if lab not in ("", "nan")}
    have = set(zip(cache.article_id, cache.body_sha1))
    scope = finbert_scope()
    in_scope = final.get("financial_relevance", pd.Series("relevant", index=final.index)).isin(scope)
    keys = list(zip(final.article_id, final.body_sha1))
    need_fb = [use_finbert and sc and k not in has_fb for k, sc in zip(keys, in_scope)]
    need_lm = [not nf and k not in have for k, nf in zip(keys, need_fb)]
    groups = [(final[need_fb], True), (final[need_lm], False)]
    log.info("sentiment: %d FinBERT+LM to score, %d LM-only to score, %d cached",
             sum(need_fb), sum(need_lm), len(final) - sum(need_fb) - sum(need_lm))
    step = 200
    for todo, fb in groups:
        for i in range(0, len(todo), step):       # checkpoint the cache every `step` articles
            part = score_frame(todo.iloc[i:i + step][["article_id", "body_sha1", "headline", "article_body"]],
                               "article_body", use_finbert=fb)
            for c in SENT_COLS:
                if c not in part.columns:
                    part[c] = ""
            cache = pd.concat([cache, part[key + SENT_COLS].astype(str)], ignore_index=True)
            cache_csv.parent.mkdir(parents=True, exist_ok=True)
            cache.to_csv(cache_csv, index=False, encoding="utf-8-sig")
            log.info("sentiment progress (finbert=%s) %d/%d", fb, min(i + step, len(todo)), len(todo))
    cache = cache.drop_duplicates(key, keep="last")
    out = final.drop(columns=[c for c in SENT_COLS if c in final.columns]).merge(cache, on=key, how="left")
    sel = settings().get("sentiment", {}).get("selected_method", "")
    from .sentiment import SENTIMENT_VERSION
    if sel in ("lm", "finbert"):
        lab = out[f"sentiment_{sel}_label"].fillna("").replace("nan", "")
        out["sentiment_label"] = lab
        out["sentiment_score"] = out[f"sentiment_{sel}_score"].where(lab != "", "")
        out["sentiment_method"] = lab.map(lambda v: f"{sel}|{SENTIMENT_VERSION}" if v else "")
    return out


# ---------------------------------------------------------------- build
def build(end: date | None = None, use_finbert: bool = True, skip_process: bool = False) -> dict:
    end = end or date.today()
    from . import registry
    con = registry.connect()
    work = project_path("data/interim/build")
    work.mkdir(parents=True, exist_ok=True)
    ext = work / "all_extracted.csv"
    res: dict = {"build_version": BUILD_VERSION, "end": end.isoformat()}

    # Coverage evidence is snapshotted BEFORE extraction, so a day counted as crawled has all its
    # pages in this extraction (the crawlers keep running; a later read would mark days complete
    # whose articles are not in the extracted file -> false "no news").
    snap = work / "coverage_snapshot.json"
    if not (skip_process and ext.exists() and snap.exists()):
        crawled, limited, cstats = crawled_dates(con)
        snap.write_text(json.dumps({"crawled": sorted(d.isoformat() for d in crawled),
                                    "limited": sorted(d.isoformat() for d in limited), "stats": cstats,
                                    "checkpoint": checkpoint(con, cstats)}, indent=1), encoding="utf-8")
        res["process"] = process(con, ext, work / "extraction_log.csv")
    sj = json.loads(snap.read_text(encoding="utf-8"))
    crawled = {date.fromisoformat(d) for d in sj["crawled"]}
    limited = {date.fromisoformat(d) for d in sj["limited"]}
    cstats = sj["stats"]
    res["clean"] = clean_run(ext, work / "clean_work", project_path("data/clean"), end)

    # sentiment on the final articles; write back into final_news
    fin_p = project_path("data/clean/final_news_2012_2026.csv")
    final = pd.read_csv(fin_p, dtype=str, keep_default_na=False)
    scored = score_with_cache(final, work / "sentiment_cache.csv", use_finbert=use_finbert)
    scored[FINAL_COLUMNS].to_csv(fin_p, index=False, encoding="utf-8-sig")
    proc = project_path("data/processed")
    proc.mkdir(parents=True, exist_ok=True)
    scored[ARTICLE_SENTIMENT_COLUMNS].to_csv(proc / "article_sentiment.csv", index=False, encoding="utf-8-sig")
    res["sentiment"] = {"articles": len(scored),
                        "labelled": int((scored.sentiment_label != "").sum()),
                        "distribution": scored.sentiment_label.value_counts().to_dict()}

    # raw: every extracted record (incl. duplicates / rejects), with inclusion status
    fz = pd.read_csv(work / "clean_work" / "finalized.csv", dtype=str, keep_default_na=False)
    rej = pd.read_csv(project_path("data/clean/rejected_news.csv"), dtype=str, keep_default_na=False)
    raw = fz.assign(source=SOURCE_NAME, article_body=fz["full_article_text"], section=fz["source_section"],
                    sector=fz["sectors"],
                    publication_timestamp=fz["publication_datetime"].where(fz["publication_time"] != "", ""))
    raw = raw.drop(columns=[c for c in ("sentiment_label", "sentiment_score") if c in raw.columns])
    raw = raw.merge(scored[["article_id", "sentiment_label", "sentiment_score"]], on="article_id", how="left")
    raw["in_final_dataset"] = raw.article_id.isin(set(scored.article_id))
    raw = raw.merge(rej[["article_id", "reject_reason"]].drop_duplicates("article_id"), on="article_id", how="left")
    for c in RAW_COLUMNS:
        if c not in raw.columns:
            raw[c] = ""
    rawdir = project_path("data/raw")
    raw[RAW_COLUMNS].to_csv(rawdir / "all_news_raw.csv", index=False, encoding="utf-8-sig")

    failed_fetch = pd.read_sql_query(
        """SELECT s.canonical_url, u.host_key AS source_host, u.legacy_date, u.listing_date, s.status AS fetch_status,
                  s.n_attempts, s.detail, s.updated_at FROM fetch_state s JOIN urls u ON u.canonical_url=s.canonical_url
           WHERE s.status != 'done' AND s.updated_at <= ?""", con, params=(sj["checkpoint"]["written_at_utc"],))
    failed_fetch.insert(0, "failure_stage", "fetch")
    bad_ext = fz[fz.extraction_status != "ok"][["canonical_url", "source_host", "publication_date",
                                                  "extraction_status", "extraction_error"]].assign(failure_stage="extraction")
    failed = pd.concat([failed_fetch, bad_ext], ignore_index=True)
    failed.to_csv(rawdir / "failed_articles.csv", index=False, encoding="utf-8-sig")
    res["raw"] = {"records": len(raw), "failed_fetch": len(failed_fetch), "failed_or_partial_extraction": len(bad_ext)}

    # features
    (rawdir / "crawl_checkpoint.json").write_text(json.dumps(sj["checkpoint"], indent=1), encoding="utf-8")
    cal = load_calendar()
    from .tagging import get_tagger
    tickers = {t: c["panel_sector"] for t, c in get_tagger().companies.items()}
    m2 = settings().get("model2", {})
    primary_start = date.fromisoformat(m2["primary_start"]) if m2.get("primary_start") else None
    feat_in = scored.assign(sectors=scored["sector"])            # final file names it `sector`
    f = build_features(feat_in, cal, crawled, max(date(2012, 1, 1), cal.first),
                       min(end, date(2026, 12, 31), cal.last), tickers, limited, primary_start)
    # leakage audit (methodology 2026-12-16): every feature row must be reproducible from
    # articles available by its session's 14:30 cutoff; the build FAILS on any violation
    from .features import RECENCY_WINDOW
    from .leakage import audit_features
    audit = pd.DataFrame(audit_features(
        feat_in.assign(publication_datetime=feat_in["publication_timestamp"],
                       publication_time=feat_in["publication_timestamp"]), f, cal, RECENCY_WINDOW))
    audit.to_csv(proc / "leakage_audit.csv", index=False, encoding="utf-8-sig")
    res["leakage_audit"] = dict(zip(audit.check, audit.result))
    if (audit.result != "PASS").any():
        (work / "build_result.json").write_text(json.dumps(res, indent=1, default=str), encoding="utf-8")
        raise RuntimeError("leakage audit FAILED: " + "; ".join(audit[audit.result != "PASS"].check))
    for name, fn in (("stock", "daily_stock_sentiment.csv"), ("sector", "daily_sector_sentiment.csv"),
                     ("market", "daily_market_sentiment.csv"), ("coverage", "daily_coverage.csv")):
        f[name].to_csv(proc / fn, index=False, encoding="utf-8-sig")
    cov = f["coverage"]
    res["features"] = {"version": FEATURES_VERSION, "trading_days": len(cov),
                       "calendar": f"{cal.first}..{cal.last}", "primary_start": str(primary_start),
                       "primary_coverage_status": cov[cov.primary_period].coverage_status.value_counts().to_dict(),
                       "coverage_status": cov.coverage_status.value_counts().to_dict(), **cstats,
                       "stock_days_with_news": int((f["stock"].news_volume.fillna(0) > 0).sum())}
    (work / "build_result.json").write_text(json.dumps(res, indent=1, default=str), encoding="utf-8")
    return res
