"""Parallel, resumable filling of the sentiment cache (DECISION_LOG D-24).

build.score_with_cache scores in ONE process and rewrites the whole cache every 200 articles. On the full
collection (~37k FinBERT + ~74k LM-only articles) that is about 12 h on a laptop. This module produces
exactly the same cache rows (same score_frame call, same columns, same per-article inputs) with P worker
processes of T torch threads each, appending to one shard file per worker. Then it merges the shards into
data/interim/build/sentiment_cache.csv. A later `build-dataset --skip-process` finds every article cached.

Each article is scored independently, so batch composition does not change its result beyond float rounding
below the 4-decimal precision stored.
"""
from __future__ import annotations

import logging
import os
import time
from pathlib import Path

import pandas as pd

from . import project_path

log = logging.getLogger(__name__)
KEY = ["article_id", "body_sha1"]
STEP = 50


def _todo(final: pd.DataFrame, cache: pd.DataFrame, use_finbert: bool = True) -> tuple[pd.DataFrame, pd.DataFrame]:
    from .build import finbert_scope
    has_fb = {(a, b) for a, b, lab in zip(cache.article_id, cache.body_sha1, cache.sentiment_finbert_label)
              if lab not in ("", "nan")}
    have = set(zip(cache.article_id, cache.body_sha1))
    in_scope = final["financial_relevance"].isin(finbert_scope())
    keys = list(zip(final.article_id, final.body_sha1))
    need_fb = pd.Series([use_finbert and sc and k not in has_fb for k, sc in zip(keys, in_scope)], index=final.index)
    need_lm = pd.Series([not nf and k not in have for k, nf in zip(keys, need_fb)], index=final.index)
    cols = KEY + ["headline", "article_body"]
    return final.loc[need_fb, cols], final.loc[need_lm, cols]


def _worker(args: tuple) -> int:
    i, threads, fb_part, lm_part, shard = args
    os.environ["FE_TORCH_THREADS"] = str(threads)
    from .build import SENT_COLS
    from .sentiment_run import score_frame
    done = set()
    if shard.exists():
        old = pd.read_csv(shard, dtype=str, keep_default_na=False)
        done = set(zip(old.article_id, old.body_sha1))
    n = 0
    for todo, fb in ((fb_part, True), (lm_part, False)):
        todo = todo[[k not in done for k in zip(todo.article_id, todo.body_sha1)]]
        for s in range(0, len(todo), STEP):
            t = time.time()
            part = score_frame(todo.iloc[s:s + STEP], "article_body", use_finbert=fb)
            for c in SENT_COLS:
                if c not in part.columns:
                    part[c] = ""
            part[KEY + SENT_COLS].astype(str).to_csv(shard, mode="a", header=not shard.exists(), index=False,
                                                     encoding="utf-8")
            n += len(part)
            log.info("shard %d finbert=%s %d/%d (%.1fs/%d)", i, fb, min(s + STEP, len(todo)), len(todo),
                     time.time() - t, len(part))
    return n


def merge_shards(cache_csv: Path, shard_dir: Path) -> int:
    from .build import SENT_COLS
    cache = pd.read_csv(cache_csv, dtype=str, keep_default_na=False) if cache_csv.exists() else \
        pd.DataFrame(columns=KEY + SENT_COLS)
    parts = [pd.read_csv(p, dtype=str, keep_default_na=False) for p in sorted(shard_dir.glob("shard_*.csv"))]
    allc = pd.concat([cache] + parts, ignore_index=True).drop_duplicates(KEY, keep="last")
    allc.to_csv(cache_csv, index=False, encoding="utf-8-sig")
    return len(allc)


def run(procs: int = 4, threads: int = 3, limit: int = 0, final_csv: Path | None = None) -> dict:
    import multiprocessing as mp
    work = project_path("data/interim/build")
    cache_csv, shard_dir = work / "sentiment_cache.csv", work / "sentiment_shards"
    shard_dir.mkdir(parents=True, exist_ok=True)
    final = pd.read_csv(final_csv or project_path("data/clean/final_news_2012_2026.csv"), dtype=str,
                        keep_default_na=False)
    cache = pd.read_csv(cache_csv, dtype=str, keep_default_na=False)
    for p in shard_dir.glob("shard_*.csv"):          # resume: count shard rows as cached
        cache = pd.concat([cache, pd.read_csv(p, dtype=str, keep_default_na=False)], ignore_index=True)
    fb, lm = _todo(final, cache)
    if limit:
        fb, lm = fb.head(limit), lm.head(0)
    log.info("parallel sentiment: %d FinBERT+LM, %d LM-only, %d procs x %d threads", len(fb), len(lm), procs, threads)
    jobs = [(i, threads, fb.iloc[i::procs], lm.iloc[i::procs], shard_dir / f"shard_{i}.csv") for i in range(procs)]
    t = time.time()
    with mp.get_context("spawn").Pool(procs) as pool:
        n = sum(pool.map(_worker, jobs))
    el = time.time() - t
    total = merge_shards(cache_csv, shard_dir) if not limit else None
    return {"scored": n, "seconds": round(el, 1), "finbert_articles": len(fb), "lm_only": len(lm),
            "per_min": round(n / el * 60, 1) if el else None, "cache_rows": total}


__all__ = ["run", "merge_shards"]
