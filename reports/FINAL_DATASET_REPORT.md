# Final dataset report: Financial Express news for DSE Model 2

_Final rebuild: 2026-12-18 21:08 (build-1.0, features-1.0, model2-export-1.0)._

This report covers collection, cleaning, sentiment, daily features, the leakage audit and the Model 2 export. It also serves as `FULL_COLLECTION_REPORT` and `FINAL_DATASET_QUALITY_REPORT`.

Every number comes from these files:
- `data/interim/build/build_result.json`;
- the build manifest, `data/logs/build_dataset/build_dataset_20261218T204150_manifest.json`;
- the export manifest, `data/model2/fe_news_features_model2_manifest.json`;
- the outputs listed below.

**Validation caveat.** All annotation labels used to validate the classifiers and sentiment are AI-generated: two blind Claude passes and an adjudicator. No human annotator was used. The quality figures measure agreement with AI labels, not human ground truth. Plan v4 P6 (two human annotators) is **not met**; the package for it is ready in `docs/HUMAN_ANNOTATION_ROUND.md`.

## 1. The file for Model 2

| | |
|---|---|
| File | `data/model2/fe_news_features_model2.csv` |
| Manifest | `data/model2/fe_news_features_model2_manifest.json`: checksums, source hashes, density |
| SHA-256 | `c02bf128b6dbf65e1cb2b8b6fd5e5ae449970c406dc68fc8ec49af02582913ea` |
| Rows | 34,524 = 2,877 verified DSE sessions × 12 tickers; unique (date, ticker) |
| Period | 2014-01-01 → 2026-01-22, the primary period (D-14) |
| Join | `date` = Model 2 `trading_date`, plus `ticker` |
| Features | 15 = {stock, sector, market} × {news_volume, has_news, avg_sentiment, recency_weighted_sentiment, recency_window_volume} (D-21, Gate B) |
| Flags | `news_coverage_status`, `news_features_available` |
| Coverage | complete 34,500 rows; not_crawled 24 rows (2014-01-01 and 2014-08-20; all features NaN) |
| Leakage audit | **12 / 12 PASS** (`data/processed/leakage_audit.csv`) |

### Fill rules

- On covered rows, "no news" is a true 0: volume 0, has_news 0, sentiment 0.
- On not_crawled rows, every feature is NaN: missing data, not zero news.
- The 24 not_crawled rows:
  - 2014-01-01, because its window includes 2013-12-31, which is outside the crawl;
  - 2014-08-20, because the previous day, 2014-08-19, was crawled incompletely (34 of 35 articles).

## 2. Collection

| | |
|---|---|
| Live archive (today.thefinancialexpress.com.bd) | **4,413 complete crawl days, 2014-01-01 → 2026-01-31**: every day in the primary period |
| Legacy (Wayback, thefinancialexpress-bd.com) | 2012–2013 plus early 2014 legacy pages. Reference and exploratory only (D-13, D-14) |
| Fetches | 126,890 done; 607 failed after retries (`data/raw/failed_articles.csv`) |
| Raw records extracted | 125,306: 119,108 ok, 5,257 partial, 941 failed |
| Hosts | live 117,676; legacy Wayback 7,626; other 4 |

- **Politeness:** at most 9 workers with 1–2 s delays (about 3 requests per second) and backoff on 429/5xx. robots.txt was respected.
- **Contact address:** none was sent (`FE_CONTACT_EMAIL` unset).
- **No article text or HTML is redistributed:** the Content-Signal is `ai-train=no, use=reference`.

## 3. Cleaning (`data/clean/`)

| Output | Rows |
|---|---|
| `final_news_2012_2026.csv` | **118,182** |
| `rejected_news.csv` | 6,860 |
| `review_news.csv` | 4,188 (3,924 also in final; 264 date-unreliable records kept out of final, D-17) |

### Reject reasons

| Reason | Records |
|---|---|
| Partial extraction | 5,257 |
| No page publication date | 1,183 |
| Extraction failed | 941 |
| Listing vs page date conflict | 564 |
| Duplicate | 352 |
| Body too short | 205 |
| Outside the period | 109 |

### Deduplication

- 349 duplicate groups; 352 merged.
- 1,880 records have unresolved candidates; those are kept and flagged.

### Final articles by publication year

| 2012 | 2013 | 2014 | 2015 | 2016 | 2017 | 2018 | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 | 2026 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2,776 | 4,042 | 8,581 | 6,533 | 6,869 | 7,208 | 10,892 | 11,044 | 9,253 | 9,970 | 10,438 | 10,400 | 9,977 | 9,387 | 812 |

- 2012 is reference only. 2013 is partial, exploratory or robustness only. Neither is complete.
- 2026 covers January.

### Timing

- 117,911 articles are date-only and map to the **next** session (never assumed to be before 14:30).
- 271 have a verified page timestamp and use the 14:30 Asia/Dhaka cutoff.
- Capture timestamps are never used.
- 2,457 articles fall outside the verified calendar (2012 before 2012-10-01, and 2026 after 2026-01-22). They are `unresolved` and contribute to no feature (D-16).

## 4. Classification and sentiment

Classification and sentiment cover the 111,083 articles whose primary feature day is inside 2014-01-01 → 2026-01-22.

**Relevance:**

| Relevance | Articles |
|---|---|
| Relevant | 30,675 |
| Uncertain | 7,257 |
| Irrelevant | 73,151 (no sentiment) |

**FinBERT sentiment** (ProsusAI/finbert, headline × 2 plus the first 8 sentences) on relevant and uncertain articles:

| Label | Articles |
|---|---|
| Neutral | 22,098 |
| Positive | 8,347 |
| Negative | 7,487 |

**Stock-tagged articles, whole corpus:**

| Ticker | Articles |
|---|---|
| BRACBANK | 1,331 |
| PRIMEBANK | 742 |
| CITYBANK | 664 |
| SQURPHARMA | 645 |
| TITASGAS | 374 |
| ACI | 337 |
| RENATA | 157 |
| BSRMSTEEL | 124 |
| JAMUNAOIL | 88 |
| PADMAOIL | 82 |
| AFTABAUTO | 45 |
| BDWELDING | 27 |

**Sector-tagged articles:**

| Sector | Articles |
|---|---|
| Banking | 10,784 |
| Fuel & Power | 8,478 |
| Pharmaceuticals | 1,893 |
| Engineering | 1,359 |

**Market-wide:** 11,263. **Macro:** 11,686.

**Quality, held-out, against AI labels only:**

| Component | Result |
|---|---|
| Ticker tagging | P 0.91 / R 0.81 on visible text; full-text lower-bound P 0.60 |
| Relevance | Accuracy 0.84 |
| FinBERT | Macro-F1 0.56 |
| Loughran–McDonald | Macro-F1 0.49 |

Details are in `SENTIMENT_VALIDATION_REPORT.md` and `CLASSIFICATION_FINDINGS.md`.

## 5. News density in the Model 2 file (covered rows)

| Scope | Share of sessions with ≥ 1 article |
|---|---|
| Stock (all 12) | 0.107 |
| Sector | 0.639 |
| Market | 0.946 |

**Per stock:**

| Ticker | Share | Ticker | Share | Ticker | Share |
|---|---|---|---|---|---|
| BRACBANK | 0.337 | ACI | 0.103 | PADMAOIL | 0.026 |
| PRIMEBANK | 0.218 | TITASGAS | 0.107 | JAMUNAOIL | 0.026 |
| CITYBANK | 0.191 | RENATA | 0.049 | AFTABAUTO | 0.014 |
| SQURPHARMA | 0.169 | BSRMSTEEL | 0.037 | BDWELDING | 0.009 |

**Interpretation (Plan v4 §8.1):**
- Stock-level news is sparse for most tickers. It is essentially absent for AFTABAUTO, BDWELDING, JAMUNAOIL and PADMAOIL.
- Sector and market features are dense.
- Stock-level claims should be descriptive. The main news signal for Model 2 is expected from the sector and market features and from the recency features.

## 6. Leakage audit (final rebuild)

All 12 checks PASS with 0 violations:
1. No contributing article published after its session's cutoff.
2. Date-only articles are never mapped to their own day.
3. No feature day without a page publication date.
4. Every feature day is a verified trading day.
5. Same-day sensitivity is never later than the primary day.
6. No feature row is outside the verified calendar.
7. Stock, sector and market volumes reproduce exactly from article counts (3 checks).
8. The 7-session recency windows use only past and present sessions (3 checks).

The export refuses to run unless every check passes.

Note: 47 articles have their feature day on their publication date. All 47 have a verified page timestamp at or before 14:30, which is allowed by D-15.

## 7. Tests

207 tests pass: `PYTHONPATH=src python -m unittest discover -s tests`.

## 8. Not done or open

- **Human annotation (Plan v4 P6).** Two human annotators should label 295 articles: 171 development and 124 held-out (`docs/HUMAN_ANNOTATION_ROUND.md`). Until then, all accuracy figures are AI-agreement only.
- **News–market merge.** Not done here by design (D-19). It is Model 2's step, now unblocked because the final rebuild is verified.
- **Holiday calendar outside 2012-10-01 … 2026-01-22.** Unverified. Not needed for the primary period.
- **Classifier improvements C1–C5** (`REMAINING_TASKS.md`). Each needs a new held-out sample.
