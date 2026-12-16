# News feature engineering (daily stock, sector and market sentiment)

Version `features-1.0`, 2026-12-16. Code: `src/fe_news/features.py`, `src/fe_news/timing.py`. Tests: `tests/test_features.py`, `tests/test_timing.py`.
Outputs, written by `fe_pipeline.py build-dataset`:
- `data/processed/article_sentiment.csv`
- `daily_stock_sentiment.csv`
- `daily_sector_sentiment.csv`
- `daily_market_sentiment.csv`

This project produces **news-side features only**. No prices are read: only the `Date` column of the Model 1 price files, for the trading calendar. Nothing is merged with market data here (master prompt restriction). The join to prices happens in Model 2.

## 1. Prediction time and the leakage rule

- Prediction time for trading day *t* is the DSE close of *t*. This is 14:30 Asia/Dhaka, configurable in `config/settings.json` → `timing.market_close_local`. The 14:30 value is the end of the continuous session and should be confirmed by the researcher.
- Each article gets `feature_day_primary`: the **first trading day whose cutoff is at or after the moment the article was available**. The daily row for *t* aggregates only articles with `feature_day_primary == t`. Recency features look back only, using days ≤ *t*.
- **Timed articles** (online edition, with an exact timestamp):
  - published at or before 14:30 on a trading day → that day;
  - published after the close, or on a non-trading day → the next trading day.
- **Date-only articles** (the print edition, almost all of the corpus):
  - **primary rule `previous_day`**: an article dated *D* is first used on the first trading day **after** *D*. This is conservative. The print edition is on sale on the morning of *D*, but its web publication time is unknown, so no same-day use is assumed.
  - A sensitivity column, `feature_day_same_day_sensitivity` (the first trading day ≥ *D*), is kept for robustness checks. **It must not be used for the main model.**
- **Weekend and holiday news** (DSE trades Sunday–Thursday) rolls forward to the next session automatically, because the calendar holds trading days only.
- **Never used for timing:** archive capture timestamps (Wayback) and URL epochs. These only show when a crawler saw the page.

## 2. Trading calendar

| Range | Source | `calendar_verified` |
|---|---|---|
| 2012-10-01 → 2026-01-22 | Dates present in the 12 Model 1 price files (Date column only) | `True` |
| 2012-01-01 → 2012-09-30 and 2026-01-23 → 2026-12-31 | Every Sunday–Thursday is added (DECISION_LOG D-07) | `False`: public holidays in these ranges are unknown. A holiday is treated as a trading day, so its news would be assigned to that holiday row. |

Model 2 should drop or re-map rows with `calendar_verified = False` once real trading dates are known.

## 3. Article inclusion

An article contributes to features only when all of these hold:
- it is in `data/clean/final_news_2012_2026.csv`: de-duplicated, valid date, not rejected;
- `financial_relevance == "relevant"`;
- it has a sentiment label in {positive, negative, neutral} from the selected method (FinBERT, DECISION_LOG D-11);
- its `feature_day_primary` falls inside the calendar range.

`uncertain` articles are excluded. That is a precision choice. Their count can be rebuilt from `article_sentiment.csv` if wanted.

## 4. Levels (kept separate: DECISION_LOG D-03)

| File | Key | An article counts when… |
|---|---|---|
| `daily_stock_sentiment.csv` | `date`, `ticker` (12) | the ticker is in `tickers` (primary-subject companies only, tagger v2.1) |
| `daily_sector_sentiment.csv` | `date`, `sector` (4) | the sector is in `sectors` (company sector, peer company, or strong sector evidence) |
| `daily_market_sentiment.csv` | `date` | `market_*`: `is_market_news`; `financial_*`: all relevant articles; `macro_*`: `is_macro_news` |

Market-wide and macro news is **never copied into stock rows**. Model 2 can combine levels explicitly if it wants to.

## 5. Feature definitions (per key and trading day *t*)

| Column | Definition |
|---|---|
| `news_volume` | Number of contributing articles |
| `positive_count`, `negative_count`, `neutral_count` | Counts by FinBERT label |
| `avg_sentiment` | Mean FinBERT score, where score = p(positive) − p(negative) ∈ [−1, 1] |
| `net_sentiment` | (pos − neg) / news_volume |
| `pos_neg_balance` | (pos − neg) / (pos + neg); NaN if there are no polar articles |
| `sentiment_intensity` | Mean of the absolute score |
| `recency_weighted_sentiment` | Exponentially weighted mean of article scores over the last 7 trading days (≤ *t*), with weight 0.5^(age/3). The window and half-life were fixed a priori, not tuned. |
| `recency_window_volume` | Number of articles in that 7-day window |
| `has_news` | 1 if news_volume > 0 |
| `source_days_total` | Number of calendar dates whose editions feed day *t* under the primary rule: (previous trading day, *t* − 1] |
| `source_days_crawled` | How many of those dates were fully collected |
| `coverage_status` | `complete` / `partial` / `not_crawled` |
| `calendar_verified` | See §2 |
| `features_version` | `features-1.0` |

## 6. Missing data is not "no news"

The collection is progressive (DECISION_LOG D-04): not every month of 2012–2026 has been crawled yet. For a day whose source dates were **not crawled**:
- `news_volume`, the counts, `has_news` and `recency_window_volume` are **NaN, not 0**;
- the sentiment means are NaN.

Only `complete` days may be read as "no news" when `news_volume == 0`. On `partial` days, counts are lower bounds. Model 2 must filter or mask on `coverage_status`.

Crawl state is **snapshotted immediately before extraction** (`data/interim/build/coverage_snapshot.json`), so every day counted as crawled has all its pages in the extracted file. A day counts as "crawled" when:
- **Live archive (2014+ business sections and selected other sections):** its `crawl_days.status = complete`. Discovery succeeded and every selected article was fetched, or definitively failed with HTTP 404/410.
- **Legacy domain (2012–2013):** every legacy article key with that URL date is terminal: some variant fetched, or 3 failed attempts. Wayback coverage of the legacy domain is itself incomplete. See `reports/ARCHIVE_COVERAGE_REPORT.md`.

## 7. Known limitations

- Date-only timing loses intraday information. Same-day market reactions to morning print news are not captured under the primary rule. Use the sensitivity column only for robustness checks.
- Sentiment is FinBERT inference on headline + lead (up to 8 sentences). Validation against AI-adjudicated labels gives macro-F1 0.64 (`reports/SENTIMENT_VALIDATION_REPORT.md`). Daily averages are noisy at low volume, so check `news_volume`.
- Stock-level news is sparse: most stock-days have no stock-specific article. Sector and market levels are denser.
