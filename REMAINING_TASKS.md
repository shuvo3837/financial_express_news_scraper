# Remaining tasks

Updated 2026-12-18. **Section A is DONE**: the final rebuild of 2026-12-18 is verified, and the Model 2 file is `data/model2/fe_news_features_model2.csv`. Ordered by importance for a research-grade dataset. The status of what is finished is in `PROJECT_STATUS.md`.

## A. Collection: must finish before final use (✅ DONE 2026-12-18 for the primary period)

A1 is done: the live crawl covers 2014-01-01 → 2026-01-31; 2014-08-19 is incomplete (34 of 35 articles). A4 is done: 607 fetches failed after retries. A5 is done: the final rebuild passed 12 / 12. A6 is done, consolidated into `reports/FINAL_DATASET_REPORT.md`. A2 and A3 (the 2012–2013 legacy completeness and the CDX retries) remain optional, because those years are outside the primary period (D-14).


| # | Task | How | Effort |
|---|---|---|---|
| A1 | **Finish the live crawl**, 2012-01 → 2026-12 (all 180 months). **Priority: 2014-01 → 2026-01 (the primary period, D-14)**. 2012–2013 and post-2026-01 are archive-only. | Keep the 3 `crawl` workers running (README). They resume from `crawl_days`. | About 27 h of polite crawling in total |
| A2 | **Finish the legacy Wayback collection**, 2012–2013 | `crawl-legacy --start 2012-01 --end 2013-12`. Wayback 503s slow it; rerun until `crawl_checkpoint.json` → `legacy_months` shows terminal = keys. | About 11k articles × about 7 s, so about 22 h |
| A3 | **Finish the CDX inventory** and retry the 6 failed legacy batches (2014-02/03/09/11, 2015-01/05). Query the today-host CDX for 2016 again (it failed with 503 earlier). | `cdx` (resumable). Then rebuild `data/archive_inventory` and re-run the feasibility gate. | Hours, depending on Wayback |
| A4 | Retry failed fetches with attempts left; try alternative captures for empty Wayback pages | `collect --where ...`, `refetch-alt` | Small |
| A5 | **Rebuild everything** after A1–A4 | `build-dataset --end <last day>`. FinBERT scores only new articles. | About 1.5 s per new article |
| A6 | Re-write the number sections of: `FULL_COLLECTION_REPORT`, `DATA_CLEANING_REPORT`, `FINAL_DATASET_QUALITY_REPORT`, `FINAL_DATASET_REPORT`, `ARCHIVE_COVERAGE_REPORT` | From `data/interim/build/build_result.json` and `crawl_checkpoint.json` | Small |

## B. Validation: needed before claims in a thesis

| # | Task | Why |
|---|---|---|
| B1 | **Human review (Plan v4 P6: two annotators, 295 articles; see `docs/HUMAN_ANNOTATION_ROUND.md`)** of a random subset (≥ 50 articles) of `data/annotated/human_annotated_news.csv`: fill the `human_reviewer_*` columns, then compute human–AI κ | All current labels are AI-produced. Human agreement is NOT MEASURED. |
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

## D. Decisions for the researcher

| # | Decision | Status |
|---|---|---|
| D1 | Model 2 primary training start | ✅ **CONFIRMED 2026-12-16: 2014-01-01** (DECISION_LOG D-14). 2012–2013 are kept in the archive and excluded from primary training. Model 1 is unchanged. |
| D2 | Prediction cutoff | ✅ **CONFIRMED 2026-12-16: 14:30 Asia/Dhaka** (D-15). Implemented in `timing.feature_day`, with automated leakage audit and tests (D-18). |
| D3 | Authoritative DSE holiday calendar for dates outside the price calendar (before 2012-10-01, after 2026-01-22) | ⏳ **PENDING.** Until then these dates are `calendar_status = unresolved`, with no invented sessions (D-16). Not needed for the primary period. |

## D′. Follow-ups from the approved methodology

| # | Task | Status |
|---|---|---|
| M1 | Verify the corrected rebuild: leakage audit all PASS, coverage snapshot consistent | ✅ **Done 2026-12-18:** the final rebuild passes 12 / 12. |
| M2 | **Do not merge news with market data** until M1 passes on the final rebuild | M1 passed. The merge may now be done in the Model 2 project. |
| M3 | Model 2 (separate project): build the common-date comparison set (Model 1 eligible dates ∩ `primary_period` ∩ usable news) and fix the coverage-mask rule before evaluation | Model 2 project |
| M4 | Re-check `ARCHIVE_FEASIBILITY_REPORT.md` §4: superseded by D-14 | Done (noted in D-14) |

## E. Housekeeping

| # | Task |
|---|---|
| E1 | Committed 2026-12-16 on branch `fe-dataset-12stock-2026-12-16` (pushed). Raw HTML, article text, the registry and `.venv` are excluded via `.gitignore`. Open items: merge to `main`; untrack the `.venv` files and old article-text CSVs already in the first commit (the repository is **public**). |
| E2 | Optionally move the retired root-level v8–v9.4 scripts into `legacy/`. They were kept in place to avoid breaking old report references. |
