# Remaining tasks

Updated 2026-12-16. Ordered by importance for a research-grade dataset. The status of what is finished is in `PROJECT_STATUS.md`.

## A. Collection: must finish before final use

| # | Task | How | Effort |
|---|---|---|---|
| A1 | **Finish the live crawl**, 2012-01 → 2026-12 (all 180 months) | Keep the 3 `crawl` workers running (README). They resume from `crawl_days`. | About 27 h of polite crawling in total |
| A2 | **Finish the legacy Wayback collection**, 2012–2013 | `crawl-legacy --start 2012-01 --end 2013-12`. Wayback 503s slow it; rerun until `crawl_checkpoint.json` → `legacy_months` shows terminal = keys. | About 11k articles × about 7 s, so about 22 h |
| A3 | **Finish the CDX inventory** and retry the 6 failed legacy batches (2014-02/03/09/11, 2015-01/05). Query the today-host CDX for 2016 again (it failed with 503 earlier). | `cdx` (resumable). Then rebuild `data/archive_inventory` and re-run the feasibility gate. | Hours, depending on Wayback |
| A4 | Retry failed fetches with attempts left; try alternative captures for empty Wayback pages | `collect --where ...`, `refetch-alt` | Small |
| A5 | **Rebuild everything** after A1–A4 | `build-dataset --end <last day>`. FinBERT scores only new articles. | About 1.5 s per new article |
| A6 | Re-write the number sections of: `FULL_COLLECTION_REPORT`, `DATA_CLEANING_REPORT`, `FINAL_DATASET_QUALITY_REPORT`, `FINAL_DATASET_REPORT`, `ARCHIVE_COVERAGE_REPORT` | From `data/interim/build/build_result.json` and `crawl_checkpoint.json` | Small |

## B. Validation: needed before claims in a thesis

| # | Task | Why |
|---|---|---|
| B1 | **Human review** of a random subset (≥ 50 articles) of `data/annotated/human_annotated_news.csv`: fill the `human_reviewer_*` columns, then compute human–AI κ | All current labels are AI-produced. Human agreement is NOT MEASURED. |
| B2 | Annotate the **full article text** for company tags on the held-out sample | Resolves the 0.60–0.91 precision interval (truncation at 1,800 characters) |
| B3 | Guideline v2.1: a precise round-up tagging rule, sentiment of irrelevant articles, a type decision table | Main sources of label noise (`ANNOTATION_AGREEMENT_REPORT.md`) |

## C. Classifier improvements (each needs a NEW held-out sample afterwards)

| # | Task | Evidence |
|---|---|---|
| C1 | Bare "BSRM" / BSRM Ltd versus BSRM Steels: tag BSRMSTEEL only when BSRM Steels is the subject | Held-out H056 |
| C2 | Engineering sector: peer list (Walton, Runner, BSRM Ltd, …) and industry vocabulary (motorcycle, electronics, steel re-rolling) | Engineering recall 0.22 |
| C3 | Single-issuer capital-market items (IPO subscription, rights offer of one firm) should not be market-wide | Market-wide precision 0.64 |
| C4 | Article type: simplify, or drop it as a feature | Accuracy 0.52 |
| C5 | Relevance: an `uncertain` class for foreign-economy and single non-universe firm news | `uncertain` recall 0.37 |

## D. Decisions for the researcher (not made here)

| # | Decision | Notes |
|---|---|---|
| D1 | Model 2 training start: 2012-10 (all), 2013-11-01 (live business sections) or 2014-01-01 | A change requires re-running Model 1 on the same window. Model 1 was not touched. |
| D2 | Confirm the prediction cutoff of 14:30 Dhaka (`config/settings.json` → `timing.market_close_local`) | |
| D3 | Provide DSE holidays for 2012-01…09 and 2026-01-23 onward, or extend the price files | Days there are `calendar_verified=False` |

## E. Housekeeping

| # | Task |
|---|---|
| E1 | Commit the project. The working tree is uncommitted apart from the first commit. `.venv/` should be in `.gitignore`: `git status` shows site-packages as untracked. |
| E2 | Optionally move the retired root-level v8–v9.4 scripts into `legacy/`. They were kept in place to avoid breaking old report references. |
