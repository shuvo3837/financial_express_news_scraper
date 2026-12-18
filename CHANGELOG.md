# Changelog

Code and pipeline changes. Version strings are written into every output row (`dictionary_version`, `extractor_version`, `classify_version`, `clean_version`, `features_version`, `sentiment_method`).

## 2026-12-18 21:30: final rebuild verified (D-25)

- Final build: 118,182 articles; leakage audit 12 / 12 PASS; 207 tests pass.
- `data/model2/fe_news_features_model2.csv` exported (34,524 rows).
- Reports: `reports/FINAL_DATASET_REPORT.md` (new), `PROJECT_STATUS.md`, HANDOVER §7, `REMAINING_TASKS.md`.
- The rebuild-6 snapshot of 2026-12-16 is superseded.

## 2026-12-18: final collection, Model 2 export, human-annotation round (DECISION_LOG D-21 … D-23)

### Added
- `fe_news/model2_export.py` and CLI `export-model2`: the frozen 15-feature news panel `data/model2/fe_news_features_model2.csv`, with a manifest. It requires an all-PASS leakage audit. Tests: `tests/test_model2_export.py`.
- `annotation-merge --pass1 --pass2 --human-names`, for the human annotation round. `docs/HUMAN_ANNOTATION_ROUND.md` documents it; the blank sheets are in `data/annotated/work/human_{development,holdout}/`, which is git-ignored.

### Changed
- `process.process()`: ordered multiprocessing pool (D-22). The output is identical to the serial run.
- FinBERT: length-sorted batching, one model instance per process, and the append-only `score-sentiment` command (D-24). The scores are identical; scoring is about 2.5× faster.
- Crawl: 9 workers. The primary crawl 2014-01-01 → 2026-01-31 finished on 2026-12-17: 4,413 complete days, plus 2014-08-19 with 34 of 35 articles.

## 2026-12-16 (late evening): leakage audit NaN rule; rebuild 6 passes (DECISION_LOG D-20)

### Changed
- `leakage.audit_features`: NaN volume and recency values are accepted only on `not_crawled` rows; NaN on a `complete` or `partial` row is a FAIL. Non-NaN values must still match the recount.
- Rebuild 6 passes all 12 leakage-audit checks. The daily files in `data/processed/` were regenerated from it.

### Added
- `tests/test_leakage.py::TestFeatureAuditNaN`.

## 2026-12-16 (evening): approved Model 2 methodology (DECISION_LOG D-14 … D-19)

### Changed
- `timing.feature_day`: the 14:30 Asia/Dhaka cutoff is approved. New outputs:
  - `timestamp_status` (`verified_page_timestamp` / `date_only_no_time` / `missing_date`);
  - `calendar_status` (`verified` / `unresolved`);
  - `alignment_reason`.

  A session outside the verified calendar is now **unresolved** (no session). Before this change, a date before the calendar mapped to its first day.
- `config/settings.json`:
  - `timing.calendar_extension.enabled = false`: no invented Sunday–Thursday sessions (D-16; the old rule is kept for the record);
  - new `timing.prediction_cutoff_confirmed`;
  - new `model2.primary_start = 2014-01-01`.
- `clean.py`: articles with a missing or conflicting publication date go to `review_news.csv` with `date_unreliable`, `in_final=False`. Before, they went to `rejected_news.csv`. `FINAL_COLUMNS` gains `timestamp_status`, `calendar_status`, `alignment_reason` and `date_raw`.
- `features.py`: `primary_period` on every daily row. Feature rows exist only for verified sessions.
- `build.py`: features span the verified calendar. A leakage audit runs on every build and **fails the build** on any violation.
- Live crawl workers restarted on the primary period, 2014-01 → 2026-01. Completed days are skipped. Other months stay queued.

### Added
- `leakage.audit_features`, `leakage.contributing_articles`: feature-level reproducibility and cutoff audit → `data/processed/leakage_audit.csv`.
- `docs/MODEL_2_METHODOLOGY.md`.
- Tests: `TestCutoffMethodology` (10 tests in `test_timing.py`: ±1 s boundary in Dhaka and UTC, weekend, holiday, missing time or date, unresolved before and after the calendar) and `TestFeatureAudit` (3 tests in `test_leakage.py`). 202 tests in total.

### Docs
- Updated: `DECISION_LOG.md` (D-14 … D-19 appended; D-07 superseded by D-16, kept), `HANDOVER_TO_MODEL_2.md`, `REMAINING_TASKS.md`, `docs/NEWS_FEATURE_ENGINEERING.md`, `reports/ARCHIVE_FEASIBILITY_REPORT.md` (§5 appended).

## 2026-12-16: 12-stock universe, full-scale collection, classification, sentiment and features

### Changed
- **Dictionary `universe12-2.0`** (`config/company_aliases.json`, `sector_keywords.json`, `ambiguous_terms.json`): the 18-stock panel became the 12-stock universe. EXIMBANK, BEXIMCO, SUMITPOWER, GPHISPAT, GP and ROBI moved to `non_panel_entities` (`EXCLUDED_*`). The Telecommunication sector was removed. The previous files are archived in `config/archive_18stock_20261215/`.
- `tagging.py`: the panel must equal `universe` (12) and contain no excluded tickers. A new sector rule, `non_panel_peer_company` (D-02), was added.
- `annotation.py`: the sector map is now derived from config. Telecom and BEXIMCO strata were removed.
- `aggregate.py`: `SECTOR_EXCLUDED` is now empty, because BEXIMCO is no longer in the panel.
- `config/stock_keywords.py`: now asserts 12 stocks.
- `discovery.discover_day`: new optional `requery_sections` and `always_sections` arguments. A second pass on already-discovered days re-queries only missing section listings. A failed section listing now marks the day as failed, so it is retried instead of passing silently.
- `timing.TradingCalendar`: adds a `verified` set and `extended()`, which adds unverified Sun–Thu days outside the price-file range (D-07). `finalize.load_calendar` applies `timing.calendar_extension`.
- `finalize`: `archive_url` is now set for every Wayback fetch variant (`wayback`, `wayback_fallback`, `wayback_alt`). Before, only `wayback` was covered. A new column, `feature_day_calendar_verified`, was added.
- `process.py`: classification columns (article type, news level, flags, tickers, company names, relevance confidence) were added to every extracted row.
- `config/settings.json`: added `http.crawl_live_delay_seconds` [1.0, 2.0], `timing.calendar_extension` and `sentiment.selected_method`.

### Added
- `src/fe_news/crawl.py` and `fe_pipeline.py crawl` / `crawl-status`: a progressive, resumable full crawl (month bit-reversal order, `crawl_days` table, 404/410 treated as definitive; D-04, D-05).
- `fe_pipeline.py crawl-legacy`: Wayback collection of 2012–2013 legacy-domain articles by month.
- `src/fe_news/classify.py` and `config/article_types.json`: article type, news level and relevance confidence.
- `src/fe_news/sentiment.py`, `sentiment_run.py`: Loughran–McDonald lexicon and FinBERT (CPU inference) sentiment.
- `src/fe_news/features.py`: daily stock, sector and market sentiment with coverage status (not crawled → NULL, never zero).
- `src/fe_news/clean.py`: final, rejected and review split, with text cleaning.
- `src/fe_news/mapping_export.py` and `fe_pipeline.py export-mappings`: generate `mappings/stock_mapping.csv` and `mappings/keyword_dictionary.csv`.
- `src/fe_news/annotation_sample.py`, `annotation_eval.py`: blind stratified sample, κ, adjudication merge, and classifier and sentiment evaluation.
- Tests: `test_crawl.py` (5), `test_classify.py` (6), `test_sentiment.py` (5), `test_features.py` (7), `test_clean.py` (4), plus a calendar extension test. The universe tests were rewritten.
- Dependencies: `pysentiment2==0.1.1` (LM lexicon), `torch 2.15.0+cpu`, `transformers 4.57.6` (see `requirements.txt`).

### Changed (later on 2026-12-16)
- **Dictionary/tagger `universe12-2.1`** (D-10):
  - primary-subject company rule: secondary mentions go to `company_mentions_secondary`;
  - sector precision filter (`would_be_rule` evidence);
  - the "Titas … gas field" veto;
  - a slimmer `gas_utility` context.
- `config/settings.json`: `sentiment.selected_method = "finbert"` (D-11).
- `annotation_sample.build`: new `exclude_ids` / `exclude_headlines` / `id_prefix` / `seed` / `suffix` / `strata_scale` options for held-out samples. The dataset period is now restricted to 2012–2026.
- `features.coverage_table` / `build_features`: new `limited_dates` option. Days fed by archive-limited source dates (before 2013-11-01: legacy Wayback only) are at most `partial`.
- `docs/ANNOTATION_GUIDELINE.md` v2.0.1: §10 adds the adjudication clarifications. The definitions are unchanged.

### Added (later on 2026-12-16)
- `src/fe_news/build.py` and `fe_pipeline.py build-dataset` (FinBERT for relevant or uncertain articles only, D-12), an end-to-end build: process → clean → sentiment, with a cache keyed by (article_id, body_sha1) → raw, failed and checkpoint files → daily features and `daily_coverage.csv`.
- `src/fe_news/annotation_merge.py` and `fe_pipeline.py annotation-merge`: merge, agreement and evaluation for any annotation sample. It reports both frozen-tag and current-tagger metrics.
- `fe_pipeline.py annotation-sample12`: a blind sample for the 12-stock universe, with held-out exclusion.
- `annotation_eval.retag()`: evaluates the installed tagger rather than tags frozen at sampling time.
- Tests: `test_annotation_eval.py` (6), `test_build.py` (1), plus a limited-coverage test in `test_features.py`.
- A held-out annotation sample (124 articles) with two blind AI passes and AI adjudication. Reports:
  - `CLASSIFICATION_FINDINGS.md`
  - `ANNOTATION_AGREEMENT_REPORT.md`
  - `SENTIMENT_VALIDATION_REPORT.md`
  - `PILOT_EXTRACTION_REPORT.md`
  - `ARCHIVE_COVERAGE_REPORT.md`
  - `ARCHIVE_FEASIBILITY_REPORT.md`

### Fixed (later on 2026-12-16)
- `build.py`: coverage (crawled and limited dates, checkpoint, failed fetches) is now snapshotted **before** extraction into `data/interim/build/coverage_snapshot.json` and reused with `--skip-process`. Before this fix, months the running crawlers completed after extraction were marked `complete` with zero news (2020, 2024 and 2025 in a test build). That run's outputs were superseded.
- `build.py`: features read the final file's `sector` column (features expected `sectors`).
- `sentiment_eval.classification_report`: it always used the sentiment label set, so macro-F1 for market_wide, relevance and article_type was computed over the wrong classes (reported as 0). There is now a `labels=None` option for a label set derived from the data.
- `coverage._edition_date`: pandas NaN (SQL NULL) is truthy, so every URL without a listing date got a NaN edition date. **All legacy-domain URLs were dropped from the per-month counts.** Corrected; legacy 2012–2014 keys now appear (for example 4,194 in 2012).
- The previous session's statement "today-host business sections only from 2014" is corrected to **from 2013-11-01**: present on every crawled day from 2013-11-01, absent on the sampled day 2013-10-17. The 2012-01 "stock-corporate" listings are feature pages.

### Fixed
- `annotation_eval.agreement`: empty tag sets were dropped as missing by `cohen_kappa`, which overstated κ (sector tag-set κ showed 1.000 instead of 0.965). Empty sets are now encoded as `NONE`.

## 2026-12-15: Steps 11–14 pipeline
See `reports/MASTER_PROGRESS_TRACKER.md` and `reports/step14/pilot_quality_report.md` §2 (12 defects fixed, tests 107 → 153).
