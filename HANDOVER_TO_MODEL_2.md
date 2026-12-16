# Handover to DSE Research Model 2

From: the Financial Express news dataset project (this repository, standalone). Date: 2026-12-16.
Scope boundary: this project delivers **news-side features only**. It has not touched Model 1, has not trained Model 2, and has not merged any market data. The join with prices is Model 2's job.

## 1. Files to import

| File | Grain | Key | Use |
|---|---|---|---|
| `data/processed/daily_stock_sentiment.csv` | trading day × 12 tickers | (`date`, `ticker`) | Stock-specific news features |
| `data/processed/daily_sector_sentiment.csv` | trading day × 4 sectors | (`date`, `sector`) | Sector news features; join through the ticker's sector |
| `data/processed/daily_market_sentiment.csv` | trading day | `date` | Market-wide, all-financial and macro news features |
| `data/processed/daily_coverage.csv` | trading day | `date` | Coverage mask (also repeated in every daily file) |
| `data/processed/article_sentiment.csv` | article | `article_id` | Audits, alternative aggregations |
| `mappings/stock_mapping.csv` | ticker | `ticker` | Ticker ↔ sector ↔ company name |

Join rule: `daily_*.date` is the **trading day *t* whose prediction cutoff (DSE close, 14:30 Dhaka) the news preceded**. Join it to the price row of the same date *t*, and use it to predict returns **after** *t*. No further lag is needed for leakage safety. A further lag is a modelling choice.

## 2. Must-dos for Model 2

1. **Mask by coverage.** Use rows with `coverage_status == "complete"` as observed. `partial` rows are lower bounds. `not_crawled` rows have NaN counts and NaN sentiment: they are **missing, not zero news**. Do not fill them with 0. Add a missing indicator, or restrict the sample.
2. **2012 to 2013-10 is archive-limited.** Business news then exists only as Wayback captures of the legacy site, so coverage is at best `partial`. News volume is structurally lower. Run the main specification from 2013-11-01 (or 2014-01-01), and include earlier years only as a sensitivity check. **Any window change also requires re-running Model 1 on the same window; this project did not do that.**
3. **`calendar_verified == False`** marks dates outside the Model 1 price calendar (before 2012-10-01 and after 2026-01-22). These are Sun–Thu days that may include holidays. Prices will not join there anyway. Re-map if new price files extend the calendar.
4. Use `feature_day_primary` only. `feature_day_same_day_sensitivity` is a robustness alternative that assumes morning print news is usable the same day.
5. Low volume is noisy. Most stock-days have no stock-specific article (`has_news == 0` on complete days). Consider sector or market features, or `recency_weighted_sentiment` (a 7-trading-day backward EWM, half-life 3).

## 3. Quality you can cite (with the caveat)

All figures are against **AI-adjudicated labels (not human)**, on a 124-article held-out sample:

| Component | Figure | Caveat |
|---|---|---|
| Ticker tagging | P 0.91 / R 0.81 on annotator-visible text | Full-text lower bound P 0.60. Per-ticker support is small; Fuel & Power and Engineering tickers are barely evaluated. |
| Sector tagging | P 0.87 / R 0.69 visible text | Engineering recall 0.22: Engineering sector features are weak |
| Market-wide flag | Accuracy 0.90, recall 0.95 | Includes some single-issuer capital-market items (IPO and rights notices) |
| Relevance filter | Accuracy 0.84 | |
| Sentiment (FinBERT) | Macro-F1 0.56; under-calls polarity | Shrinks daily scores towards 0 rather than flipping sign |
| Article type | Accuracy 0.52 | **Do not use as a feature** |

Full detail is in `reports/CLASSIFICATION_FINDINGS.md`, `reports/SENTIMENT_VALIDATION_REPORT.md` and `reports/ANNOTATION_AGREEMENT_REPORT.md`.

## 4. What the current snapshot covers

See `reports/FINAL_DATASET_REPORT.md` §2 for the exact numbers of the delivered build: articles, crawled days, and coverage status by year. The crawl continues. To refresh, run `fe_pipeline.py build-dataset`. The output schema is stable (`features-1.0`). Re-import the CSVs; do not merge old and new builds.

## 5. Things Model 2 must not do with this data

- Do not train or fine-tune any model on FE article text (`ai-train=no`). Numeric features are fine.
- Do not redistribute the article text.
- Do not reinterpret `archive_capture_timestamp` as a publication time.
