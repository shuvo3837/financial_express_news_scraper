# Data dictionary

Version 2026-12-16. Column lists come from code: `fe_news.clean.FINAL_COLUMNS`, `fe_news.build.RAW_COLUMNS` / `ARTICLE_SENTIMENT_COLUMNS`, and `fe_news.features.STOCK_COLS`. All CSV files are UTF-8 with BOM. Empty string means null. Lists are `;`-joined. Dates are ISO `YYYY-MM-DD`. Timestamps are ISO 8601 with offset.

## 1. `data/clean/final_news_2012_2026.csv`: one row per unique article

| Column | Type | Meaning |
|---|---|---|
| `article_id` | str | Stable id `fe_<16 hex>` derived from the canonical article key |
| `source` | str | `The Financial Express (Bangladesh)` |
| `original_url` | url | URL as published (for a Wayback fetch, the original URL, not the archive URL) |
| `canonical_url` | url | Normalised URL used as the registry key |
| `archive_url` | url | Wayback URL actually fetched (`…/web/<ts>id_/<url>`). Empty for live fetches. |
| `archive_capture_timestamp` | str | Wayback capture time `YYYYMMDDhhmmss` (UTC). **Never used as publication time.** |
| `headline` | str | Cleaned headline |
| `article_body` | str | Cleaned body text: HTML artifacts, entities, boilerplate and share widgets removed. Paragraphs are separated by blank lines. |
| `author` | str | Byline, if any (about 50 % of articles) |
| `section` | str | FE section, e.g. `stock-corporate`, `trade-market`, `first-page` |
| `publication_date` | date | Edition or publication date from the page itself |
| `publication_timestamp` | ts | Exact time, Asia/Dhaka. Present only where the page gives one (online edition, some legacy pages). |
| `publication_timestamp_utc` | ts | The same in UTC |
| `timestamp_interpretation` | str | How the date or time was read |
| `date_source` | str | Where the date came from (`page_byline_section`, `jsonld_datePublished`, …) |
| `company_names`, `tickers` | list | Universe companies that are a **primary subject** (tagger v2.1) |
| `sector` | list | Banking; Pharmaceuticals; Fuel & Power; Engineering |
| `article_type` | enum | See `docs/NEWS_CLASSIFICATION_METHODOLOGY.md` §2 |
| `news_level` | enum | stock › market › sector › macro › none |
| `is_stock_news`, `is_sector_news`, `is_market_news`, `is_macro_news` | bool | Independent level flags |
| `financial_relevance` | enum | relevant / uncertain / irrelevant |
| `relevance_confidence` | enum | high / medium / low / none |
| `classification_reason` | str | Audit trail of the rules that fired |
| `sentiment_label` | enum | positive / negative / neutral, from the **selected method** (FinBERT). **Empty for `irrelevant` articles** (FinBERT not run, DECISION_LOG D-12; LM output is in `article_sentiment.csv`) |
| `sentiment_score` | float | p(pos) − p(neg) ∈ [−1, 1] |
| `sentiment_method` | str | e.g. `finbert|sentiment-1.0` |
| `extraction_status` | enum | Always `ok` in the final file (partial and failed records are rejected) |
| `feature_day_primary` | date | First trading day the article may be used for (leakage-safe; `docs/NEWS_FEATURE_ENGINEERING.md`) |
| `feature_day_same_day_sensitivity` | date | Same-day variant, for robustness checks only |
| `feature_day_calendar_verified` | bool | False outside the verified price calendar (2012-10-01…2026-01-22) |
| `timing_rule` | enum | `timed` / `date_only` |
| `source_host` | str | today / legacy / online host name |
| `url_family` | str | URL generation (e.g. `today_section_article`, `legacy_php_article`) |
| `fetch_via` | str | `live` or `wayback` (capture time in `archive_capture_timestamp`) |
| `retrieval_timestamp` | ts | When this project downloaded the page |
| `later_edit_risk` | str | Edit-risk note: e.g. `live_fetch_current_version;modified_after_publication`, or `wayback_capture_<n>d_after_publication` |
| `body_sha1` | hex | Hash of the body. Used for de-duplication and the sentiment cache. |
| `article_text_length` | int | Characters of the raw extracted body |
| `duplicate_group_id`, `n_duplicates_merged` | str, int | De-duplication group, and how many variants were merged into this row |
| `review_flags` | list | Entity or date flags that did not cause rejection |
| `non_panel_entities` | list | Masked look-alike and excluded entities found (e.g. `EXCLUDED_BEXIMCO`) |
| `dictionary_version`, `extractor_version`, `classify_version`, `clean_version` | str | Provenance |

## 2. `data/clean/rejected_news.csv` and `review_news.csv`

- **rejected:** `article_id`, `reject_reason` (`;`-list: `duplicate_of:<id>`, `extraction_partial`, `no_page_publication_date`, `listing_vs_page_date_conflict`, `outside_target_period`, `body_too_short`, …), plus URL, headline, date, section, status, duplicate fields, length, fetch route and raw HTML path.
- **review:** `review_reason`, `in_final` (True means the article is still in the final file), plus every final column.

## 3. `data/raw/all_news_raw.csv`: every extracted record (before de-duplication)

These are the required fields of the master prompt, plus `canonical_url`, `source_host`, `fetch_via`, `retrieval_timestamp`, `raw_html_path` (gzip under `data/raw/html/`), `body_sha1`, `merge_decision`, `duplicate_group_id`, `in_final_dataset` (bool) and `reject_reason`.
- `article_body` here is the **uncleaned** extracted text.
- `sentiment_*` is filled only for rows in the final dataset. Duplicates inherit nothing.

## 4. `data/raw/failed_articles.csv`

| Column | Meaning |
|---|---|
| `failure_stage` | `fetch` (HTTP failure after retries; 404/410 are definitive) or `extraction` (`partial` / `failed` parse) |
| URL, host, dates | Identify the article |
| `fetch_status`, `n_attempts`, `detail`, `extraction_status`, `extraction_error` | Failure details |

## 5. `data/raw/crawl_checkpoint.json`

Snapshot of the crawl state:
- `fetch_state` counts;
- `crawl_days` by status, and per month;
- legacy months: URLs vs terminal keys;
- CDX batches by status;
- coverage counts used for features.

The authoritative resumable checkpoint is the SQLite registry.

## 6. `data/processed/article_sentiment.csv`

One row per final article. Columns:
- `article_id`, the timing columns, `headline`, `tickers`, `sector`, the level flags, `news_level`, `article_type`, `financial_relevance`, `relevance_confidence`;
- the selected `sentiment_label` / `score` / `method`;
- both methods' raw outputs:
  - `sentiment_lm_label`, `sentiment_lm_score`, `lm_positive`, `lm_negative` (LM word hits);
  - `sentiment_finbert_label`, `sentiment_finbert_score`, `finbert_p_pos`, `finbert_p_neg`, `finbert_p_neu`.

## 7. Daily feature files

| File | Key | Columns |
|---|---|---|
| `daily_stock_sentiment.csv` | `date` × `ticker` (12) | `sector`, `news_volume`, `positive_count`, `negative_count`, `neutral_count`, `avg_sentiment`, `net_sentiment`, `pos_neg_balance`, `sentiment_intensity`, `recency_weighted_sentiment`, `recency_window_volume`, `has_news`, `source_days_total`, `source_days_crawled`, `coverage_status`, `calendar_verified`, `features_version` |
| `daily_sector_sentiment.csv` | `date` × `sector` (4) | Same columns, without `ticker` |
| `daily_market_sentiment.csv` | `date` | The same set prefixed `market_` (market-wide articles), plus `financial_news_volume`, `financial_positive_count`, `financial_negative_count`, `financial_avg_sentiment`, `financial_pos_neg_balance` (all relevant articles), `macro_news_volume`, `macro_avg_sentiment`, and the coverage columns |
| `daily_coverage.csv` | `date` | `source_days_total`, `source_days_crawled`, `coverage_status`, `calendar_verified` |

Definitions are in `docs/NEWS_FEATURE_ENGINEERING.md` §5. `date` is a DSE trading day: verified from the price files, or Sun–Thu where `calendar_verified=False`. **NaN counts mean "not collected", not "no news".**

## 8. Annotation files

`data/annotated/human_annotated_news.csv` (development + held-out samples):

| Columns | Meaning |
|---|---|
| `ann_id`, `sample` | `development` / `holdout` |
| `article_id`, URL, date, section, headline | Identify the article |
| `ai_annotator_1_*`, `ai_annotator_2_*` | Blind AI passes |
| `final_*` | Agreed or adjudicated label |
| `adjudicated`, `adjudication_note` | Adjudication record |
| `label_source` | States that these are **AI labels, not human** |
| `human_reviewer_*` | Empty, reserved for later human review |
