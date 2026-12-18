"""Later-stage CLI commands (registered by fe_pipeline.py)."""

from __future__ import annotations

import json

from . import project_path, settings
from . import registry


def _export_mappings(args):
    from .mapping_export import export
    r = export()
    return r, ["config/company_aliases.json", "config/sector_keywords.json", "config/market_keywords.json"], \
        ["mappings/stock_mapping.csv", "mappings/keyword_dictionary.csv"]


def _crawl(args):
    from datetime import date, timedelta
    from .crawl import run_worker
    if not args.confirm_full and not args.max_months:
        raise SystemExit("Refusing an unbounded crawl without --confirm-full (or give --max-months N).")
    con = registry.connect()
    end = date.fromisoformat(args.end) if args.end else date.today() - timedelta(days=1)
    r = run_worker(con, args.worker, args.workers, args.start, end, args.max_months)
    return r, [str(registry.db_path()), "live FE archive"], [str(registry.db_path()), settings()["paths"]["raw_html"]]


def _crawl_legacy(args):
    """Wayback collection of legacy-domain articles (2012-2013 business news), complete months in
    bit-reversal order like `crawl`. Edition month = legacy URL date (never the capture date)."""
    import logging
    from .collect import collect
    from .crawl import ordered_months
    con = registry.connect()
    months = ordered_months(args.start, args.end)
    if args.max_months:
        months = months[: args.max_months]
    log = logging.getLogger("crawl_legacy")
    tot = {"months": 0, "selected": 0, "done": 0, "failed": 0}
    for ym in months:
        r = collect(con, "u.host_key = 'legacy' AND substr(u.legacy_date, 1, 7) = ?", (ym,), None,
                    args.max_attempts, False, 9)
        for k in ("selected", "done", "failed"):
            tot[k] += r[k]
        tot["months"] += 1
        log.info("legacy month %s %s", ym, r)
    return tot, [str(registry.db_path()), "Wayback Machine"], [settings()["paths"]["raw_html"]]


def _crawl_status(args):
    from .crawl import crawl_status
    con = registry.connect()
    rows = crawl_status(con)
    return {"months": len({r["month"] for r in rows}), "rows": rows}, [str(registry.db_path())], []


def _pilot_select(args):
    from .pilot import export_pilot_urls, register_online_homepage, select
    con = registry.connect()
    added = register_online_homepage(con) if args.online_homepage else 0
    r = select(con, args.round, args.today_per_year, args.n_legacy, args.n_online, args.n_variant_keys)
    out = project_path(f"data/interim/pilot/{args.round}_urls.csv")
    r["exported"] = export_pilot_urls(con, args.round, out)
    r["online_homepage_registered"] = added
    return r, [str(registry.db_path())], [str(out)]


def _dedup(args):
    from .dedup import deduplicate
    inp = project_path(args.input)
    out = project_path(args.out)
    mp = project_path(args.map)
    rv = project_path(args.review)
    r = deduplicate(inp, out, mp, rv)
    return r, [str(inp)], [str(out), str(mp), str(rv)]


def _coverage(args):
    from .reports import inventory_coverage
    con = registry.connect()
    out = project_path(args.out)
    r = inventory_coverage(con, out, args.edition_offset_hours)
    return r, [str(registry.db_path())], [str(out)]


def _quality(args):
    from .reports import article_quality
    inp = project_path(args.input)
    out = project_path(args.out)
    dd = project_path(args.dedup) if args.dedup else None
    r = article_quality(inp, out, dd)
    return r, [str(inp)], [str(out)]


def _annotate_sample(args):
    from .annotation import build_samples
    inp = project_path(args.input)
    out = project_path(settings()["paths"]["annotations"])
    r = build_samples(inp, out, args.seed)
    return r, [str(inp)], [str(out)]


def _annotate_eval(args):
    from .annotation import evaluate
    base = project_path(settings()["paths"]["annotations"])
    r = evaluate(base / "tagging", base / "sentiment", project_path("reports/step15"))
    return r, [str(base)], ["reports/step15/annotation_evaluation.json"]


def _step12(args):
    from .step12 import run
    out = project_path("reports/step12/url_era_validation.csv")
    return run(out), ["live FE hosts", "Wayback"], [str(out)]


def _step13(args):
    from .pilot import EDITION_OFFSET_HOURS
    from .step13 import run
    con = registry.connect()
    arts = [project_path(p) for p in (args.articles or [])]
    out = project_path("reports/step13")
    cdx = project_path("data/interim/financial_express/cdx_inventory_consolidated.csv.gz")
    r = run(con, out, EDITION_OFFSET_HOURS, arts, cdx)
    return r, [str(registry.db_path())] + [str(a) for a in arts], [str(out), str(cdx)]


def _reparse(args):
    from .inventory import reparse_families
    con = registry.connect()
    r = reparse_families(con, tuple(args.families))
    return r, [str(registry.db_path())], [str(registry.db_path())]


def _finalize(args):
    from .finalize import finalize
    inp, out = project_path(args.input), project_path(args.out)
    mp = project_path(args.map) if args.map else None
    r = finalize(inp, mp, out)
    return r, [str(inp)] + ([str(mp)] if mp else []), [str(out)]


def _refetch_alt(args):
    import pandas as pd
    from .collect import refetch_alternate
    inp = project_path(args.input)
    df = pd.read_csv(inp, dtype=str).fillna("")
    via = df.get("fetch_via", df.get("via", pd.Series([""] * len(df))))
    mask = via.str.startswith("wayback") & df["extraction_status"].isin(["failed", "partial"])
    if args.only_failed:
        mask &= df["extraction_status"].eq("failed")
    urls = sorted(set(df.loc[mask, "canonical_url"]))
    con = registry.connect()
    r = refetch_alternate(con, urls[: args.limit] if args.limit else urls)
    r["candidates"] = len(urls)
    return r, [str(inp), str(registry.db_path())], [str(registry.db_path())]


def _annotation_sample12(args):
    """Blind stratified sample for the 12-stock universe; --exclude-labels makes it a held-out set."""
    from pathlib import Path
    import pandas as pd
    from .annotation_sample import build
    excl, excl_h = set(), set()
    for f in args.exclude_keys or []:
        k = pd.read_csv(project_path(f), dtype=str, keep_default_na=False)
        excl |= set(k.article_id)
        excl_h |= set(k.headline.str.strip().str.lower() + "|" + k.publication_date)
    r = build([project_path(x) for x in args.input], project_path(args.out), exclude_ids=excl, exclude_headlines=excl_h,
              id_prefix=args.id_prefix, seed=args.seed, strata_scale=args.scale)
    r["excluded_article_ids"] = len(excl)
    return r, list(args.input) + list(args.exclude_keys or []), [args.out]


def _annotation_merge(args):
    """Merge two AI/human passes + adjudication, write the label CSV and the evaluation JSON."""
    from .annotation_merge import run, write_disagreements
    w = project_path(args.work)
    if args.disagreements_only:
        n = write_disagreements(w, args.pass1, args.pass2)
        return {"disagreements": n}, [args.work], [args.work + "/disagreements.csv"]
    r = run(w, project_path(args.key), project_path(args.labels_out), project_path(args.json_out),
            args.date, args.sample_name, args.pass1, args.pass2, args.human_names)
    short = {"n": r["n"], "n_adjudicated": r["n_adjudicated"],
             "agreement": {a["field"]: a["cohen_kappa"] for a in r["agreement"] if ":" not in a["field"]}}
    return short, [args.work, args.key], [args.labels_out, args.json_out]


def _build_dataset(args):
    from datetime import date
    from .build import build
    r = build(date.fromisoformat(args.end) if args.end else None, use_finbert=not args.no_finbert,
              skip_process=args.skip_process)
    return r, [str(registry.db_path()), settings()["paths"]["raw_html"]],         ["data/raw", "data/clean", "data/processed", "data/interim/build"]


def _export_model2(args):
    from pathlib import Path
    from .model2_export import export
    r = export(Path(args.out) if args.out else None)
    return r, ["data/processed"], ["data/model2"]


def _score_sentiment(args):
    from .sentiment_parallel import run
    return run(procs=args.procs, threads=args.threads), ["data/clean/final_news_2012_2026.csv"], \
        ["data/interim/build/sentiment_cache.csv", "data/interim/build/sentiment_shards"]


def register(sub):
    s = sub.add_parser("export-mappings", help="write mappings/stock_mapping.csv and keyword_dictionary.csv from config")
    s.set_defaults(func=_export_mappings)
    s = sub.add_parser("crawl", help="progressive resumable full-scale crawl (one worker of N)")
    s.add_argument("--worker", type=int, default=0); s.add_argument("--workers", type=int, default=1)
    s.add_argument("--start", default="2012-01"); s.add_argument("--end", help="last day YYYY-MM-DD (default yesterday)")
    s.add_argument("--max-months", type=int); s.add_argument("--confirm-full", action="store_true")
    s.set_defaults(func=_crawl)
    s = sub.add_parser("crawl-legacy", help="Wayback collection of legacy-domain articles by month (2012-2013)")
    s.add_argument("--start", default="2012-01"); s.add_argument("--end", default="2013-12")
    s.add_argument("--max-months", type=int); s.add_argument("--max-attempts", type=int, default=3)
    s.set_defaults(func=_crawl_legacy)
    s = sub.add_parser("crawl-status", help="per-month crawl completeness"); s.set_defaults(func=_crawl_status)
    s = sub.add_parser("annotation-sample12", help="blind stratified annotation sample (12-stock); held-out via --exclude-keys")
    s.add_argument("--input", nargs="+", required=True); s.add_argument("--out", required=True)
    s.add_argument("--exclude-keys", nargs="*"); s.add_argument("--id-prefix", default="A")
    s.add_argument("--seed", type=int, default=20261216); s.add_argument("--scale", type=float, default=1.0)
    s.set_defaults(func=_annotation_sample12)
    s = sub.add_parser("annotation-merge", help="merge two annotation passes + adjudication; agreement + evaluation")
    s.add_argument("--work", required=True); s.add_argument("--key"); s.add_argument("--labels-out")
    s.add_argument("--json-out"); s.add_argument("--date", default="2026-12-16"); s.add_argument("--sample-name", default="")
    s.add_argument("--disagreements-only", action="store_true")
    s.add_argument("--pass1", default="ai_annotator_1.csv"); s.add_argument("--pass2", default="ai_annotator_2.csv")
    s.add_argument("--human-names", default="", help="set for HUMAN passes, e.g. 'annotator A; annotator B'")
    s.set_defaults(func=_annotation_merge)
    s = sub.add_parser("build-dataset", help="end-to-end: process -> clean -> sentiment -> raw/clean/processed files + daily features")
    s.add_argument("--end", help="last publication date to keep (default today)")
    s.add_argument("--no-finbert", action="store_true", help="LM only (fast smoke run; selected method then has no labels)")
    s.add_argument("--skip-process", action="store_true", help="reuse data/interim/build/all_extracted.csv")
    s.set_defaults(func=_build_dataset)
    s = sub.add_parser("score-sentiment", help="fill the sentiment cache for the current final file (resumable; D-24)")
    s.add_argument("--procs", type=int, default=1); s.add_argument("--threads", type=int, default=10)
    s.set_defaults(func=_score_sentiment)
    s = sub.add_parser("export-model2", help="frozen 15-feature news panel for Model 2 (requires an all-PASS leakage audit)")
    s.add_argument("--out", help="output folder (default data/model2)")
    s.set_defaults(func=_export_model2)
    s = sub.add_parser("refetch-alt", help="fetch an alternate Wayback capture for URLs whose capture held no article")
    s.add_argument("--input", required=True, help="extracted article CSV (process output)")
    s.add_argument("--only-failed", action="store_true")
    s.add_argument("--limit", type=int, default=0)
    s.set_defaults(func=_refetch_alt)
    s = sub.add_parser("finalize", help="add timing/provenance/inclusion columns to an extracted article CSV")
    s.add_argument("--input", required=True); s.add_argument("--map"); s.add_argument("--out", required=True)
    s.set_defaults(func=_finalize)
    s = sub.add_parser("reparse-urls", help="re-run URL parsing for registered families after a parser fix")
    s.add_argument("--families", nargs="+", default=["legacy_other"])
    s.set_defaults(func=_reparse)
    s = sub.add_parser("step12-validate", help="Step 12 URL / host / era validation")
    s.set_defaults(func=_step12)
    s = sub.add_parser("step13-audit", help="Step 13 consolidated CDX inventory + coverage audit")
    s.add_argument("--articles", nargs="*", help="processed article CSVs supplying page publication dates")
    s.set_defaults(func=_step13)
    s = sub.add_parser("pilot-select", help="Step 14 stratified pilot selection")
    s.add_argument("--round", default="pilot_r1"); s.add_argument("--today-per-year", type=int, default=5)
    s.add_argument("--n-legacy", type=int, default=15); s.add_argument("--n-online", type=int, default=12)
    s.add_argument("--n-variant-keys", type=int, default=15); s.add_argument("--online-homepage", action="store_true")
    s.set_defaults(func=_pilot_select)
    s = sub.add_parser("dedup", help="five-level de-duplication")
    s.add_argument("--input", default="data/processed/articles/financial_express_articles_extracted.csv")
    s.add_argument("--out", default="data/processed/deduplicated/financial_express_articles_dedup_all_records.csv")
    s.add_argument("--map", default="data/processed/deduplicated/financial_express_duplicate_map.csv")
    s.add_argument("--review", default="data/processed/deduplicated/financial_express_duplicate_review_candidates.csv")
    s.set_defaults(func=_dedup)
    s = sub.add_parser("coverage", help="Step 13 inventory / coverage tables")
    s.add_argument("--out", default="reports/step13"); s.add_argument("--edition-offset-hours", type=float, default=6.0)
    s.set_defaults(func=_coverage)
    s = sub.add_parser("quality", help="per-year x host article QA tables")
    s.add_argument("--input", required=True); s.add_argument("--out", required=True); s.add_argument("--dedup")
    s.set_defaults(func=_quality)
    s = sub.add_parser("annotate-sample", help="Step 15 annotation samples (blind files)")
    s.add_argument("--input", required=True); s.add_argument("--seed", type=int, default=20261215)
    s.set_defaults(func=_annotate_sample)
    s = sub.add_parser("annotate-eval", help="Step 15 kappa / tagging accuracy (after human annotation)")
    s.set_defaults(func=_annotate_eval)
