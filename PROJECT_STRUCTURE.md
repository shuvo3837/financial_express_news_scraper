# Project structure

Standalone Financial Express news dataset project, 2012–2026, for the 12-stock DSE universe. It is **not** inside the Model 2 directory and contains no prices or model code.

```
fe_pipeline.py                 single CLI entry point (all stages; `-h` lists commands)
requirements.txt               pinned dependencies (torch CPU wheel via extra index)
README.md  CHANGELOG.md  DECISION_LOG.md  PROJECT_STATUS.md  REMAINING_TASKS.md  HANDOVER_TO_MODEL_2.md

config/                        ALL vocabulary and settings (no keyword lists in code)
  company_aliases.json         12 universe companies, aliases, vetoes, excluded tickers  (universe12-2.1)
  sector_keywords.json         4 sectors: strong/generic/exclusion terms
  market_keywords.json         market anchors/terms, macro terms
  ambiguous_terms.json         context groups for ambiguous aliases, ambiguity audit
  article_types.json           article-type vocabulary and priorities
  settings.json                paths, HTTP politeness, timing (close 14:30, calendar), sentiment.selected_method
  stock_keywords.py            thin loader (asserts 12)
  archive_18stock_20261215/    previous 18-stock configuration (history; not used)

mappings/                      GENERATED from config by `export-mappings`
  stock_mapping.csv            12 universe + 6 excluded tickers
  keyword_dictionary.csv       661 dictionary rows

src/fe_news/                   pipeline package
  registry.py                  SQLite registry (urls, sightings, cdx_batches, fetches, fetch_state, crawl_days, …)
  httpclient.py                polite HTTP client (retries, back-off, honest UA)
  urls.py  inventory.py        URL parsing/normalisation for all FE URL generations
  cdx.py                       resumable Wayback CDX inventory
  discovery.py  crawl.py       live-archive discovery; progressive full crawl (bit-reversal months)
  collect.py                   raw HTML download (live / Wayback, alt captures)
  extract.py  dates.py  textnorm.py   article extraction, page dates, normalisation
  tagging.py  relevance.py  classify.py  prefilter.py   company/sector/market tagging, relevance, article type
  process.py                   raw HTML -> article CSV (extract + tag + classify)
  dedup.py  finalize.py  timing.py  leakage.py   five-level dedup, timing/feature day, leakage checks
  clean.py                     final / rejected / review split, text cleaning
  sentiment.py  sentiment_run.py  sentiment_eval.py   LM lexicon + FinBERT; evaluation helpers
  features.py  aggregate.py    daily stock/sector/market features (features-1.0); older aggregate module
  coverage.py                  data/archive_inventory tables
  build.py                     end-to-end build (`build-dataset`)
  annotation*.py               blind samples, merge, agreement, evaluation
  mapping_export.py  dictionary_validation.py  pilot.py  reports.py  step12.py  step13.py
  cli_extra.py                 later-stage CLI commands

tests/                         unittest suite (189 tests) + fixtures/step11_cases.json (51 dictionary cases)

data/
  interim/checkpoints/fe_registry.sqlite   AUTHORITATIVE crawl state / checkpoint
  raw/html/<host>/<aa>/<sha1>.html.gz      immutable raw pages (never overwritten)
  raw/all_news_raw.csv  failed_articles.csv  crawl_checkpoint.json
  clean/final_news_2012_2026.csv  rejected_news.csv  review_news.csv
  processed/article_sentiment.csv  daily_{stock,sector,market}_sentiment.csv  daily_coverage.csv
  archive_inventory/           archive_coverage, cdx_article_urls, missing_dates, archive_errors, yearly_summary
  pilot/pilot_100_articles.csv
  annotated/human_annotated_news.csv (AI labels, see label_source)  annotated/work/ (passes, adjudication, keys)
  interim/build/               build intermediates (all_extracted.csv, sentiment_cache.csv, build_result.json)
  interim/pilot/  interim/snapshots/       pilot rounds r1-r5, processed snapshots
  processed/financial_express_v*.csv       HISTORICAL outputs of the retired v3-v9.4.5 scrapers (kept, not used)
  logs/<stage>/                run manifests (JSON) and logs for every command

docs/                          methodology: STOCK_MAPPING, NEWS_CLASSIFICATION, ANNOTATION_GUIDELINE,
                               NEWS_FEATURE_ENGINEERING, DATA_DICTIONARY
reports/                       findings (ARCHIVE_*, PILOT_*, CLASSIFICATION_*, ANNOTATION_*, SENTIMENT_*,
                               FULL_COLLECTION_*, DATA_CLEANING_*, FINAL_*); validation/ (JSON evidence);
                               step11-step16/, phase0/, MASTER_PROGRESS_TRACKER.md (previous session, kept)

Legacy files at the root (financial_express_scraper_v8 … v9_4.py, *_regression.py, probe_*.py, audit_*.py,
test_*.py at root, scraper.py, config.py, stock_keywords.py): the retired single-script scrapers and probes of
earlier sessions. Kept for history (master prompt: do not delete useful experiment results); not used by
fe_pipeline.py.
```
