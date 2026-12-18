# Financial Express news features for DSE Model 2: findings note

| | |
|---|---|
| File | `fe_news_features_model2.csv`, with `fe_news_features_model2_manifest.json` in this folder |
| Built | 2026-12-18 21:08, final verified rebuild (DECISION_LOG D-25) |
| SHA-256 | `c02bf128b6dbf65e1cb2b8b6fd5e5ae449970c406dc68fc8ec49af02582913ea` |
| Full report | `reports/FINAL_DATASET_REPORT.md` |

> **Validation caveat.** All accuracy figures below compare the classifiers and FinBERT with AI-generated labels: two blind Claude passes plus an adjudicator. **No human annotator has been used yet** (Plan v4 P6 is not met). Report the sentiment features as "validated against AI labels only" until the human round in `docs/HUMAN_ANNOTATION_ROUND.md` is done.

---

## 1. What the file is

- **One row per DSE trading session per stock:** 2,877 verified sessions × 12 tickers = **34,524 rows**. Each (date, ticker) appears once.
- **Period:** 2014-01-01 → 2026-01-22, the Model 2 primary period. 2012–2013 are excluded (D-14).
- **Join to Model 2:** `date` = `trading_date`, plus `ticker`. Nothing from price or market data is in this file.

### Universe and sectors

| Sector | Tickers |
|---|---|
| Banking | BRACBANK, CITYBANK, PRIMEBANK |
| Pharmaceuticals | SQURPHARMA, RENATA, ACI |
| Fuel & Power | JAMUNAOIL, PADMAOIL, TITASGAS |
| Engineering | AFTABAUTO, BDWELDING, BSRMSTEEL |

### Columns

- **Keys:** `date`, `ticker`, `sector`.
- **15 features**, one set of 5 for each scope: `stock_`, `sector_` and `market_`. Each feature name is the scope prefix plus the measure below.

  | Measure | Meaning |
  |---|---|
  | `news_volume` | Articles assigned to the session |
  | `has_news` | 1 if `news_volume` > 0 |
  | `avg_sentiment` | Mean FinBERT score (positive − negative probability, in −1 … +1) |
  | `recency_weighted_sentiment` | Backward exponentially weighted mean over the last 7 sessions, half-life 3 |
  | `recency_window_volume` | Articles in the last 7 sessions, including today |

- **Flags:**
  - `news_coverage_status`: `complete` or `not_crawled`;
  - `news_features_available`: 1 or 0.

### How articles are assigned to sessions (no look-ahead)

- **The 14:30 Asia/Dhaka cutoff:**
  - an article with a verified page time at or before 14:30 counts for that session;
  - an article published after 14:30, or on a holiday, counts for the next session.
- **Date-only articles** (99.8% of the corpus) always count for the **next** session. They are never assumed to be published before 14:30.
- **Capture timestamps** (Wayback) are never used.

## 2. Key findings

### 2.1 Coverage is complete for the primary period

- The FE live archive was crawled for **every day from 2014-01-01 to 2026-01-31** (4,413 days).
- **34,500 of 34,524 rows (99.93%) are `complete`.**
- Only 24 rows (2 sessions × 12 tickers) are `not_crawled`, and all their features are NaN:
  - **2014-01-01:** its news window includes 2013-12-31, which was not crawled;
  - **2014-08-20:** its window includes 2014-08-19, where 1 of 35 articles could not be fetched. This is treated conservatively as missing.
- **Do not fill these NaNs with 0.** Drop or mask them.

### 2.2 The corpus behind the features

| Stage | Articles |
|---|---|
| Pages downloaded and extracted | 125,306 |
| Clean final articles (2012–2026) | 118,182 |
| Contributing to primary-period sessions | 111,083 |
| Relevant or uncertain for DSE (scored with FinBERT) | 37,932 |
| Irrelevant (sports, politics, etc.; not scored) | 73,151 |

FinBERT labels on the primary-period scored articles:

| Label | Articles | Share |
|---|---|---|
| Neutral | 22,098 | 58% |
| Positive | 8,347 | 22% |
| Negative | 7,487 | 20% |

### 2.3 Stock-level news is sparse; sector and market news is dense

Share of complete sessions with at least one article:

| Scope | Share of sessions with news |
|---|---|
| Stock (all 12 tickers) | **10.7%** |
| Sector | **63.9%** |
| Market | **94.6%** |

#### Per stock

Articles are summed over the primary period.

| Ticker | Sector | Days with news | Articles |
|---|---|---|---|
| BRACBANK | Banking | 33.7% | 1,311 |
| PRIMEBANK | Banking | 21.8% | 729 |
| CITYBANK | Banking | 19.1% | 660 |
| SQURPHARMA | Pharmaceuticals | 16.9% | 635 |
| TITASGAS | Fuel & Power | 10.7% | 360 |
| ACI | Pharmaceuticals | 10.3% | 330 |
| RENATA | Pharmaceuticals | 4.9% | 156 |
| BSRMSTEEL | Engineering | 3.7% | 123 |
| PADMAOIL | Fuel & Power | 2.6% | 78 |
| JAMUNAOIL | Fuel & Power | 2.6% | 83 |
| AFTABAUTO | Engineering | 1.4% | 41 |
| BDWELDING | Engineering | 0.9% | 27 |

#### Per sector

| Sector | Days with news |
|---|---|
| Banking | 92.0% |
| Fuel & Power | 86.7% |
| Pharmaceuticals | 42.5% |
| Engineering | 34.2% |

#### What this means for Model 2

- **The three banks and SQURPHARMA** have usable stock-level news signals.
- **AFTABAUTO, BDWELDING, JAMUNAOIL and PADMAOIL** have almost none. More than 97% of their sessions have `stock_has_news = 0`, so a stock-level news effect for them cannot be estimated reliably.
- **The main news signal is expected from the sector and market features** and from the 7-session recency features, which bridge days without news.
- Following Plan v4 §8.1, keep stock-level claims descriptive. Report results per ticker, or for the dense tickers.
- **Engineering** has the weakest sector coverage. The classifier's Engineering recall is also low (0.22 against AI labels), so the Engineering sector features are probably undercounted.

### 2.4 Sentiment patterns

- **Stock news leans positive.** On sessions with stock news, the mean `stock_avg_sentiment` is +0.19 (median +0.21). 77% of those sessions are positive and 23% negative. Company news in FE is mostly results, dividends and expansion, so stock sentiment works partly as a "good news" indicator.
- **Sector sentiment is mildly positive** on news days in every sector:

  | Sector | Mean sector sentiment on news days |
  |---|---|
  | Engineering | +0.16 |
  | Banking | +0.12 |
  | Pharmaceuticals | +0.11 |
  | Fuel & Power | +0.11 |

- **Market sentiment is balanced to slightly negative:** mean −0.02, with 48% of news days positive and 52% negative.
- **Yearly mean market sentiment** follows the market mood. It was positive in 2016–2017 and 2021, and turns increasingly negative from 2022, reaching −0.13 in January 2026:

  | 2014 | 2015 | 2016 | 2017 | 2018 | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 | 2026* |
  |---|---|---|---|---|---|---|---|---|---|---|---|---|
  | −0.03 | −0.05 | +0.04 | +0.06 | −0.03 | −0.03 | −0.02 | +0.05 | −0.02 | −0.06 | −0.06 | −0.09 | −0.13 |

  \* January 2026 only.

- **News volume changes over time.** Market articles per session rose from 2.7 (2014) to 5.4 (2018), then fell back to about 2.4 in 2025–2026. Volume features are not stationary. Normalise or scale them within the training folds; don't compare raw counts across eras.

  | Year | 2014 | 2016 | 2018 | 2020 | 2022 | 2024 | 2025 |
  |---|---|---|---|---|---|---|---|
  | Market articles per session | 2.70 | 4.22 | 5.35 | 4.69 | 3.64 | 2.74 | 2.37 |

  Sessions with stock news by year:

  | Year | Sessions |
  |---|---|
  | 2014 | 133 |
  | 2015 | 169 |
  | 2016 | 302 |
  | 2017 | 359 |
  | 2018 | 374 |
  | 2019 | 337 |
  | 2020 | 309 |
  | 2021 | 278 |
  | 2022 | 292 |
  | 2023 | 321 |
  | 2024 | 362 |
  | 2025 | 432 |
  | 2026 (January) | 29 |

### 2.5 Leakage audit: no look-ahead

All 12 automated checks pass with 0 violations (`data/processed/leakage_audit.csv`):
- no contributing article was published after its session's cutoff;
- date-only articles are never mapped to their own day;
- every feature row is a verified DSE trading day;
- every volume and 7-session window reproduces exactly from the article list, using past and present sessions only.

The export refuses to run unless every check passes. 207 unit tests pass.

### 2.6 Measurement quality, against AI labels only

Held-out sample of 124 articles:

| Component | Result |
|---|---|
| Ticker tagging | Precision 0.91 / recall 0.81 on visible text. Full-text lower-bound precision 0.60 |
| Sector tagging | Precision 0.87 / recall 0.69. Engineering recall 0.22 |
| Market-wide flag | Accuracy 0.90 |
| Relevance filter | Accuracy 0.84 |
| FinBERT sentiment (selected) | Macro-F1 **0.56**. It under-calls polarity, so scores are shrunk towards 0 |
| Loughran–McDonald lexicon (baseline) | Macro-F1 0.49 |

Because FinBERT pulls scores towards neutral, measured sentiment effects in Model 2 are probably **attenuated**. A null result is weaker evidence than a positive one.

## 3. How to use it in Model 2

1. Check the file's SHA-256 against the manifest before importing.
2. Left-join on (`trading_date` = `date`, `ticker`).
3. Mask or drop rows where `news_features_available = 0` (24 rows). Never fill them with 0.
4. A 0 on a complete row is a real "no news" value. Keep it, and use `has_news` to separate "neutral news" from "no news".
5. Fit any scaling inside each training fold only. Volume features drift across years.
6. Keep the Model 1 universe, target and folds unchanged. Model 1 is frozen.
7. Report sentiment results with the AI-only validation caveat until the human annotation round is done.

## 4. Limitations

- **AI-only validation** (Plan v4 P6 not met). This is the main open item.
- **Single source:** Financial Express only. Other outlets (Daily Star, Prothom Alo, the DSE news feed) are not included.
- **Timing:** almost all articles are date-only (print-edition style), so news is shifted to the next session. Same-day intraday reactions cannot be studied.
- **Tagging recall:** ticker tagging misses some company mentions (recall 0.81). Engineering-sector tagging misses many (recall 0.22).
- **Sparse stock-level news:** four tickers are almost news-free (§2.3).
- **Article text** cannot be redistributed or used for training (FE's robots.txt: `ai-train=no`). This file contains only derived daily aggregates.
