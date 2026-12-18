# Handover to DSE Research Model 2

From: the Financial Express news dataset project (this repository, standalone).
Updated 2026-12-16 with the **approved Model 2 methodology** (DECISION_LOG D-14 … D-19; full text in `docs/MODEL_2_METHODOLOGY.md`).

Scope boundary: this project delivers **news-side features only**. It has not touched Model 1, has not trained Model 2, and has not merged any market data. **Do not merge news with market data until the final corrected news rebuild is verified.** That needs both collection complete (`PROJECT_STATUS.md`) and `data/processed/leakage_audit.csv` all PASS.

## 1. Primary news period (approved)

| Period | Status | Use in Model 2 |
|---|---|---|
| **2014-01-01 → 2026-01-22** | Primary: live FE archive with business sections, verified DSE calendar | **Primary training and evaluation**, on rows with valid, usable market and news features |
| 2013 | Partial archive: Wayback-limited until October, live from 2013-11-01 | Excluded from primary training. Exploratory or clearly labelled robustness analysis only. |
| 2012 | Sampled business-news archive (Wayback captures) | Excluded. Historical reference only. |
| After 2026-01-22 | No market data, no verified calendar | Excluded from the benchmark. Kept in the news archive; sessions `unresolved`. |

**Why 2012–2013 are excluded:**
- Their business news exists mainly as Wayback captures of the legacy site, a non-random sample of what was published.
- Daily news volume there is structurally lower, which would create a break in the feature distribution.
- They are not complete coverage and must not be described as such (`reports/ARCHIVE_FEASIBILITY_REPORT.md`).

Every daily row carries `primary_period` (True from 2014-01-01). Filter on it.

## 2. Information cutoff and session alignment (approved: 14:30 Asia/Dhaka)

- All timestamps are normalised to Asia/Dhaka. `feature_day_primary` is the session an article belongs to:
  - ≤ 14:30 on session T → T;
  - after 14:30 → the next session;
  - weekend or holiday → the next session;
  - **date-only** (most of the print edition) → the first session after the publication date, never assumed available before 14:30;
  - missing or unreliable date → excluded and kept in the review dataset;
  - outside the verified calendar → `calendar_status = unresolved`, excluded.
- Archive capture timestamps are never publication times.
- `daily_*.date` is session T. Join it to the market row of the same session T, whose features are observed at the 14:30 cutoff, and predict the target defined by Model 1 **after** T. No further lag is needed for leakage safety.
- Leakage audit: every build recounts every feature row from the articles assigned to it. It checks that no article after its session's cutoff contributes and that recency windows use only sessions ≤ T. It fails on any violation.

## 3. Files to import

### 3.1 The one file Model 2 uses (frozen feature set, Gate B, D-21)

**`data/model2/fe_news_features_model2.csv`**, with its manifest `fe_news_features_model2_manifest.json` (SHA-256, coverage, density).

- **Grain:** one row per (session, ticker), primary period only (2014-01-01 → 2026-01-22), 12 tickers.
- **Join:** `date == trading_date` and `ticker`. A left join from Model 2's own rows. No extra lag: `date` = session T, and the news preceded T's 14:30 close.
- **15 features:**

  | Level | Features |
  |---|---|
  | Stock | `stock_news_volume`, `stock_has_news`, `stock_avg_sentiment`, `stock_recency_weighted_sentiment`, `stock_recency_window_volume` |
  | Sector | the same five, prefixed `sector_` (the ticker's own sector) |
  | Market | the same five, prefixed `market_` |

- **Flags:** `news_coverage_status` and `news_features_available`.
- **No news on a crawled session:** counts are 0 and sentiment is 0 (neutral), with `*_has_news` = 0. This is a constant structural fill, not fitted, so it can't leak.
- **Uncrawled session:** every feature is NaN and `news_features_available` = 0. Never treat it as zero news.
- Regenerate with `fe_pipeline.py export-model2`. It refuses to run unless the leakage audit is all PASS.

### 3.2 Underlying audited files (for audits and alternative aggregations)

| File | Grain | Merge key | Use |
|---|---|---|---|
| `data/processed/daily_stock_sentiment.csv` | session × 12 tickers | **`trading_date + ticker`** | Stock-specific news features (primary merge) |
| `data/processed/daily_sector_sentiment.csv` | session × 4 sectors | `trading_date + sector` | Join through the ticker's sector (`mappings/stock_mapping.csv`) |
| `data/processed/daily_market_sentiment.csv` | session | `trading_date` | Market-wide, all-financial and macro news |
| `data/processed/daily_coverage.csv` | session | `trading_date` | Coverage mask (also in every daily file) |
| `data/processed/leakage_audit.csv` | check | — | Must be all PASS before use |
| `data/processed/article_sentiment.csv` | article | `article_id` | Audits, alternative aggregations |

**Never merge article rows directly with market rows.**

## 4. Model 1 comparison: common dates

- Model 1 is frozen.
- The comparison uses Model 1's **12-stock universe, target definition, eligible comparison dates, walk-forward folds and test periods**, with the same leakage requirements.
- Comparison set = Model 1's eligible dates ∩ `primary_period == True` ∩ sessions with usable news features. Run Model 1 (market-only) and Model 2 (market + news) on **exactly the same rows**.
- Decide **before** evaluation how non-`complete` coverage rows are treated, and apply that identically in every fold. The options:
  - restrict to `complete`;
  - keep `partial` with a coverage indicator;
  - mask `not_crawled` with a missing indicator.

  Never fill coverage NaN (`not_crawled`) with 0. The only zero fill is the structural one in §3.1: no article on a crawled session.
- No claim that news improves prediction is made until the comparison results establish it.

## 5. Must-dos and cautions

1. **Coverage.** `not_crawled` rows are missing data, not zero news. `partial` rows are lower bounds.
2. **Sparse stock news.** Most stock-sessions have no stock-specific article. Consider sector, market or `recency_weighted_sentiment` (a 7-session backward EWM, half-life 3).
3. **Use `feature_day_primary` only.** The same-day sensitivity column is for robustness checks.
4. **Holidays outside the price calendar** remain unverified. They are not relevant inside the primary period.

## 6. Quality you can cite (with the caveat)

All figures are against **AI-adjudicated labels (not human)**, on a 124-article held-out sample:

| Component | Figure | Caveat |
|---|---|---|
| Ticker tagging | P 0.91 / R 0.81 on annotator-visible text | Full-text lower bound P 0.60. Per-ticker support is small. |
| Sector tagging | P 0.87 / R 0.69 visible text | Engineering recall 0.22 |
| Market-wide flag | Accuracy 0.90, recall 0.95 | Includes some single-issuer capital-market items |
| Relevance filter | Accuracy 0.84 | |
| Sentiment (FinBERT) | Macro-F1 0.56; under-calls polarity | Shrinks scores towards 0 |
| Article type | Accuracy 0.52 | **Do not use as a feature** |

Detail: `reports/CLASSIFICATION_FINDINGS.md`, `reports/SENTIMENT_VALIDATION_REPORT.md`, `reports/ANNOTATION_AGREEMENT_REPORT.md`.

## 7. Current snapshot

**Final (2026-12-18 21:08).** The collection is complete for 2014-01-01 → 2026-01-22. The final rebuild passes the leakage audit, 12 / 12. Model 2 should import `data/model2/fe_news_features_model2.csv` (SHA-256 `c02bf128…913ea`, 34,524 rows) and check the hash against its manifest. Numbers and density are in `PROJECT_STATUS.md` and `reports/FINAL_DATASET_REPORT.md`. The merge with market data may now be done in the Model 2 project (D-19). A future rebuild uses `fe_pipeline.py build-dataset` followed by `export-model2`, and re-runs the audit. The schema is stable (`features-1.0`). Re-import whole files; never mix builds.

## 8. Do not

- Modify or retrain Model 1.
- Use 2012–2013 in primary training.
- Treat missing timestamps as availability before 14:30.
- Use capture timestamps as publication times.
- Treat not-crawled dates as zero news.
- Train or fine-tune on FE article text (`ai-train=no`), or redistribute it.
