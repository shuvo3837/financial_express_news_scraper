# Master progress tracker: Financial Express Model 2 (Steps 11–20)

Last updated: 2026-12-15 23:40 (local machine time, BST = Bangladesh Standard Time, UTC+6). Status labels: NOT STARTED · IN PROGRESS · COMPLETED · COMPLETED WITH LIMITATIONS · BLOCKED · PENDING HUMAN ACTION.

Test command: `.venv/Scripts/python.exe -m unittest discover -s tests -t .`. **153 tests pass**; up from 107 at the start of this session (3 new: alternate Wayback capture).

| Step | Status | Started | Last update |
|---|---|---|---|
| Phase 0 audit | COMPLETED | 2026-12-15 | 2026-12-15 |
| 11 Dictionary | COMPLETED (real-world precision pending Step 15) | 2026-12-15 | 2026-12-15 (v1.1) |
| 12 URL / timestamp validation | COMPLETED (re-verified and corrected) | 2026-12-15 | 2026-12-15 |
| 13 CDX inventory and coverage | COMPLETED WITH LIMITATIONS (CDX still running) | 2026-12-15 | 2026-12-15 |
| 13b Live archive discovery (sample) | COMPLETED WITH LIMITATIONS (66-day sample) | 2026-12-15 | 2026-12-15 |
| 14 Pilot | COMPLETED | 2026-12-15 | 2026-12-15 |
| 15 Annotation | IN PROGRESS → PENDING HUMAN ACTION | 2026-12-15 | see below |
| 16 Full collection | IN PROGRESS (prerequisites only) / BLOCKED for completion in this session | — | — |
| 17 Sentiment and daily features | BLOCKED (needs Step 15 labels and Step 16 corpus); code ready | — | — |
| 18 Merge and leakage audit | BLOCKED (needs Model 1 panel export and Step 17); code ready | — | — |
| 19 Model 2 training | BLOCKED (needs Step 18; ML stack not installed in this environment) | — | — |
| 20 LSTM and final comparison | BLOCKED (needs Step 19) | — | — |

## Phase 0: COMPLETED
- Outputs: `reports/phase0/project_audit_report.md`, `reports/phase0/file_inventory.csv` (122 files classified, with md5).
- Decision: retired scrapers kept read-only; no deletion; no new "version" scripts.

## Step 11: COMPLETED
- Scripts: `fe_pipeline.py dictionary`. Inputs: `config/*.json`. Outputs: `reports/step11/dictionary_test_report.csv` (51/51 pass), `company_sector_mapping_table.csv` (76 rows), `step11_completion_report.md`.
- Decisions: BEXIMCO is Diversified and excluded from sector features. BXPHARMA is non-panel. v1.1 adds the e-GP veto, the BEXIMCO coreference guard and the foreign-wire sector veto.
- Blocker: real precision and recall need Step 15 human labels. Model 1 BEXIMCO sector grouping is a researcher decision (see Step 11 report §3).

## Step 12: COMPLETED
- Scripts: `fe_pipeline.py step12-validate`. Outputs: `reports/step12/url_era_validation.csv` (20 URLs; 19 HTTP 200; 11/11 dates correct), `step12_url_era_validation_report.md`.
- Correction: the report originally missed two legacy URL generations; corrected in §2 and §4b.

## Step 13: COMPLETED WITH LIMITATIONS
- Scripts: `fe_pipeline.py cdx` (background, resumable), `reparse-urls`, `step13-audit`.
- Outputs: `reports/step13/{cdx_inventory_summary, yearly_coverage_audit, host_coverage_audit, failed_requests, live_archive_discovery, live_archive_discovery_tasks}.csv`, `coverage_decision.md`, `live_archive_discovery_summary.md`, and `data/interim/financial_express/cdx_inventory_consolidated.csv.gz` (212,546 capture records).
- Counts: CDX batches 18 done, 0 failed outstanding. The two 503s (2012-03, 2012-10) were retried successfully. Registry URL index: today host 72k canonical URLs; legacy host 13.8k article URLs across three generations.
- Errors fixed: legacy gen. 1 (`more.php`) and gen. 2 (`index.php?ref=`) URLs were misclassified as non-articles. Fixed, with the registry re-linked (raw CDX files unchanged).
- Decision: test window 2016–2025 unchanged (all years pass). 2012 passes via Wayback. **2013 FAIL (provisional)**: May–Oct 2013 thin. Handling of pre-2014 training data is a researcher decision (memo §4).
- Still running: CDX inventory (legacy domain at capture month 2013-06; then the 2016 today host and the online hosts). Next: re-run `step13-audit` when finished.

## Step 14: COMPLETED
- Scripts: `pilot-select`, `collect`, `process`, `dedup`, `quality`, `finalize`.
- Outputs: `data/processed/pilot_articles.csv` (139 rows; **110 included unique articles, 2012–2026**), `reports/step14/pilot_quality_report.md`, `pilot_failed_urls.csv`, `pilot_leakage_check.csv` (5/5 PASS), `pilot_manual_qa_ai_assisted.csv` (35 articles; reviewer = AI, not human).
- Fetch: 141/141 OK. Extraction (final round): 125 ok, 14 partial (non-articles), 0 failed.
- Defects fixed: 12 (see report §2). Supplementary round `pilot_r2_ref`: 8 gen. 2 legacy articles, giving 5 ok, 1 non-article, 1 empty Wayback capture, and 1 superseded print capture.

## Step 15: IN PROGRESS → PENDING HUMAN ACTION
- Done: `data/annotations/ANNOTATION_GUIDELINES.md`, `reports/step15/sentiment_model_comparison_plan.md`, annotation and kappa code (`annotation.py`, tested).
- Running: bounded annotation batch collection (3,146 articles listed on the 66 sampled days; log `data/logs/download/annotation_batch_collect_stdout.log`).
- Next: `process` the batch, then `annotate-sample`, which writes the blind files. **Then two human annotators.** Kappa is **not available** and will not be estimated.

## Step 16: IN PROGRESS (prerequisites)
- Done: pilot gate passed; coverage decision written; collection, dedup and finalize code tested on the pilot.
- Added: alternate-capture retry for empty or failed Wayback captures (`refetch-alt`, `collect.alternate_captures`; 3 tests). Tried on the one empty gen. 2 capture: no other capture exists, so it stays failed.
- Not done: full live discovery (about 4,900 days, roughly 2 days of polite crawling) and full article collection (120k–300k pages, several days). Both are resumable; commands are in the final report §F.
- Will be started after the annotation batch so the live site never sees two concurrent crawlers.

## Steps 17–20: BLOCKED
- Code ready and tested: `timing.py` (feature-day mapping; 10 tests), `aggregate.py` (19 news features; 7 tests), `leakage.py` (article and merge audits; 3 tests), `finalize.py`.
- Blockers:
  1. Human sentiment labels (Step 15) are required to select the sentiment model.
  2. Full corpus (Step 16).
  3. **Model 1 feature panel is not on disk.** The notebooks compute it in memory, so it must be exported by the Model 1 notebook itself (no re-implementation).
  4. sklearn, xgboost, shap and torch are not installed in this environment. Model 1 ran elsewhere.
  5. Discrepancy: `Model_A_v2_Improved_Pipeline.ipynb` sets `TEST_YEARS = 2016–2022`, but the Model 1 findings report used 2016–2025.

## Data locations (as of 2026-12-15 23:45 BST)
**Final dataset: NOT YET PRODUCED.** `data/processed/model2_dataset.csv`, `article_sentiment.csv` and `daily_news_features.csv` do not exist yet (Steps 16–18 not complete).

| What | Path | Status |
|---|---|---|
| Final Model 2 dataset (planned) | `data/processed/model2_dataset.csv` | not created (Step 18) |
| Article sentiment (planned) | `data/processed/article_sentiment.csv` | not created (Step 17) |
| Daily news features (planned) | `data/processed/daily_news_features.csv` | not created (Step 17) |
| Pilot articles (validated) | `data/processed/pilot_articles.csv` | 139 rows, 110 included |
| Annotation batch (being collected) | raw HTML in `data/raw/html/`; extracted CSV will be `data/interim/financial_express/annotation_batch_articles.csv` | in progress |
| CDX capture inventory | `data/interim/financial_express/cdx_inventory_consolidated.csv.gz` | 212,546 records (CDX job still running) |
| URL / fetch registry (checkpoint) | `data/interim/checkpoints/fe_registry.sqlite` | live |
| Raw HTML (never overwritten) | `data/raw/html/<host>/<aa>/<sha1>.html.gz` | live |
| Old scraper outputs (retired, not final) | `data/processed/financial_express_v*.csv`, `financial_express_news.csv` | kept read-only; do not use as the final data |
