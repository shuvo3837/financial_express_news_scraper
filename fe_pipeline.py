#!/usr/bin/env python3
"""Financial Express Model 2 pipeline (Steps 11-16) -- single entry point.

Run from the project root with the project venv, e.g.
    .venv\\Scripts\\python.exe fe_pipeline.py test
    .venv\\Scripts\\python.exe fe_pipeline.py discover --mode test
    .venv\\Scripts\\python.exe fe_pipeline.py discover --mode full --confirm-full

Every command writes a JSON run manifest (configuration, inputs, outputs, row
counts) to data/logs/<stage>/. Nothing ever overwrites raw data.
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from fe_news import PIPELINE_VERSION, project_path, settings  # noqa: E402
from fe_news import registry  # noqa: E402

STAMP = datetime.now().strftime("%Y%m%dT%H%M%S")


def setup_logging(stage: str) -> Path:
    d = project_path(settings()["paths"]["logs"]) / stage
    d.mkdir(parents=True, exist_ok=True)
    logfile = d / f"{stage}_{STAMP}.log"
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s",
                        handlers=[logging.FileHandler(logfile, encoding="utf-8"), logging.StreamHandler(sys.stdout)])
    return logfile


def manifest(stage: str, args: argparse.Namespace, result: dict, inputs: list[str], outputs: list[str], t0: float) -> Path:
    d = project_path(settings()["paths"]["logs"]) / stage
    d.mkdir(parents=True, exist_ok=True)
    m = {"stage": stage, "pipeline_version": PIPELINE_VERSION, "started": STAMP,
         "duration_seconds": round(time.time() - t0, 1), "arguments": {k: v for k, v in vars(args).items() if k != "func"},
         "inputs": inputs, "outputs": outputs, "result": result, "settings_http": settings()["http"]}
    p = d / f"{stage}_{STAMP}_manifest.json"
    p.write_text(json.dumps(m, indent=2, default=str), encoding="utf-8")
    logging.getLogger("fe_pipeline").info("manifest: %s", p.relative_to(ROOT))
    return p


def cmd_test(args):
    import unittest
    suite = unittest.defaultTestLoader.discover(str(ROOT / "tests"), top_level_dir=str(ROOT))
    res = unittest.TextTestRunner(verbosity=2 if args.verbose else 1).run(suite)
    return {"tests_run": res.testsRun, "failures": len(res.failures), "errors": len(res.errors),
            "ok": res.wasSuccessful()}, [], []


def cmd_dictionary(args):
    from fe_news.dictionary_validation import run, write_mapping_table
    out = project_path("reports/step11/dictionary_test_report.csv")
    rows = run(out)
    mt = project_path("reports/step11/company_sector_mapping_table.csv")
    n = write_mapping_table(mt)
    fails = [r["case_id"] for r in rows if r["pass_fail"] == "FAIL"]
    return {"cases": len(rows), "failed": fails, "mapping_rows": n}, ["tests/fixtures/step11_cases.json"], [str(out), str(mt)]


def cmd_import_legacy_cdx(args):
    from fe_news.inventory import import_legacy_cdx_csv
    con = registry.connect()
    r = import_legacy_cdx_csv(con)
    return r, [settings()["paths"]["legacy_cdx_inventory"]], [str(registry.db_path())]


def cmd_discover(args):
    from fe_news.discovery import discover_day, resolve_dates
    from fe_news.httpclient import PoliteClient
    if args.mode == "full" and not args.confirm_full:
        raise SystemExit("Refusing full-range discovery without --confirm-full (use --mode test or sample first).")
    days = resolve_dates(args.mode, args.start, args.end, args.per_year)
    if args.max_days:
        days = days[: args.max_days]
    con = registry.connect()
    client = PoliteClient("live_site_delay_seconds")
    out = {"days_requested": len(days), "done": 0, "skipped": 0, "failed": 0, "links": 0}
    log = logging.getLogger("discover")
    for i, d in enumerate(days, 1):
        r = discover_day(con, client, d, force=args.force)
        if r.get("skipped"):
            out["skipped"] += 1
        elif r.get("ok"):
            out["done"] += 1
            out["links"] += r["links"]
        else:
            out["failed"] += 1
        log.info("[%d/%d] %s %s", i, len(days), d, {k: v for k, v in r.items() if k != "task"})
    return out, [f"live archive {args.mode}"], [str(registry.db_path())]


def cmd_cdx(args):
    from fe_news.cdx import export_batch_logs, run_targets
    con = registry.connect()
    res = run_targets(con, args.hosts, args.start, args.end, args.max_batches, args.force)
    logs = export_batch_logs(con, project_path("data/logs/discovery"))
    summ = {"batches_attempted": sum(1 for r in res if not r.get("skipped")),
            "ok": sum(1 for r in res if r.get("ok")), "failed": sum(1 for r in res if r.get("ok") is False),
            "rows": sum(r.get("rows", 0) for r in res), **logs}
    return summ, ["Wayback CDX API"], [str(registry.db_path()), "data/logs/discovery/cdx_batch_log.csv",
                                         "data/logs/discovery/cdx_failed_queries.csv"]


def cmd_export_inventory(args):
    from fe_news.inventory import export_inventory
    con = registry.connect()
    r = export_inventory(con)
    return r, [str(registry.db_path())], [settings()["paths"]["normalized_urls"]]


def cmd_collect(args):
    from fe_news.collect import collect
    if args.full and not args.confirm_full:
        raise SystemExit("Refusing unbounded collection without --confirm-full. Use --limit for a test batch first.")
    if not args.full and not args.limit and not args.where:
        raise SystemExit("Specify --limit N (test batch), --where, or --full --confirm-full.")
    con = registry.connect()
    r = collect(con, args.where or "", tuple(args.param or ()), args.limit, args.max_attempts,
                args.all_variants, args.max_priority)
    return r, [str(registry.db_path())], [settings()["paths"]["raw_html"]]


def cmd_process(args):
    from fe_news.process import process
    con = registry.connect()
    out = project_path(args.out or "data/processed/articles/financial_express_articles_extracted.csv")
    lg = project_path(args.log or "data/logs/extraction/financial_express_extraction_log.csv")
    r = process(con, out, lg, args.where or "", tuple(args.param or ()))
    return r, [str(registry.db_path()), settings()["paths"]["raw_html"]], [str(out), str(lg)]


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("test", help="run all unit tests"); s.add_argument("-v", "--verbose", action="store_true"); s.set_defaults(func=cmd_test)
    s = sub.add_parser("dictionary", help="Step 11 dictionary validation report + mapping table"); s.set_defaults(func=cmd_dictionary)
    s = sub.add_parser("import-legacy-cdx", help="register the existing cdx_inventory_2012_2026.csv (read-only)"); s.set_defaults(func=cmd_import_legacy_cdx)
    s = sub.add_parser("discover", help="FE live-archive discovery")
    s.add_argument("--mode", choices=["test", "sample", "full"], default="test")
    s.add_argument("--start"); s.add_argument("--end"); s.add_argument("--per-year", type=int, default=4)
    s.add_argument("--max-days", type=int); s.add_argument("--force", action="store_true")
    s.add_argument("--confirm-full", action="store_true"); s.set_defaults(func=cmd_discover)
    s = sub.add_parser("cdx", help="resumable Wayback CDX inventory")
    s.add_argument("--hosts", nargs="*"); s.add_argument("--start"); s.add_argument("--end")
    s.add_argument("--max-batches", type=int); s.add_argument("--force", action="store_true"); s.set_defaults(func=cmd_cdx)
    s = sub.add_parser("export-inventory", help="write normalized URL inventory CSVs"); s.set_defaults(func=cmd_export_inventory)
    s = sub.add_parser("collect", help="download raw HTML (resumable)")
    s.add_argument("--limit", type=int); s.add_argument("--where"); s.add_argument("--param", nargs="*")
    s.add_argument("--max-attempts", type=int, default=3); s.add_argument("--max-priority", type=int, default=3)
    s.add_argument("--all-variants", action="store_true"); s.add_argument("--full", action="store_true")
    s.add_argument("--confirm-full", action="store_true"); s.set_defaults(func=cmd_collect)
    s = sub.add_parser("process", help="extract + tag fetched raw HTML into an article CSV")
    s.add_argument("--out"); s.add_argument("--log"); s.add_argument("--where"); s.add_argument("--param", nargs="*")
    s.set_defaults(func=cmd_process)
    _register_more(sub)
    args = p.parse_args()
    setup_logging(args.cmd.replace("-", "_"))
    t0 = time.time()
    result, inputs, outputs = args.func(args)
    logging.getLogger("fe_pipeline").info("result: %s", json.dumps(result, default=str)[:2000])
    manifest(args.cmd.replace("-", "_"), args, result, inputs, outputs, t0)
    if isinstance(result, dict) and result.get("ok") is False:
        sys.exit(1)


def _register_more(sub):
    """Later-stage commands live in fe_news.cli_extra to keep this file short."""
    try:
        from fe_news import cli_extra
    except ImportError:
        return
    cli_extra.register(sub)


if __name__ == "__main__":
    main()
