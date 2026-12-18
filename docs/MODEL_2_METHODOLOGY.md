# Model 2 methodology: Financial Express news + DSE stock prediction

**Status:** approved methodological decisions, 16 December 2026 (DECISION_LOG D-14 … D-19).
**Scope of this repository:** the news side only. Model 1 is frozen and is not modified here. Model 2 is not trained here. News is not merged with market data here.

## 1. Primary training period

| Period | Status | Use |
|---|---|---|
| **2014-01-01 → end of market data (2026-01-22)** | Primary | Model 2 training and evaluation, subject to successful extraction and validation |
| 2013 | Partial historical archive: Wayback-limited until October, live business sections from 2013-11-01 | Exploratory or clearly labelled robustness analysis only |
| 2012 | Sampled business-news archive (Wayback captures of the legacy site) | Historical reference only |
| After 2026-01-22 | News collected, no market data, no verified calendar | Standalone news archive only; never in the benchmark dataset |

Rules:
- The primary dataset begins on or after 2014-01-01. It contains only dates with valid, usable market **and** news features.
- The end date is the intersection of available market data and validated news data.
- 2012–2013 are never described as complete coverage.

Implementation: `config/settings.json` → `model2.primary_start = 2014-01-01`. Every row of `daily_{stock,sector,market}_sentiment.csv` and `daily_coverage.csv` carries `primary_period`, which is True only on verified trading days ≥ 2014-01-01. The verified calendar ends 2026-01-22.

## 2. Prediction information cutoff: 14:30 Asia/Dhaka

All publication timestamps are normalised to **Asia/Dhaka** (UTC+6). Timestamps given in UTC, such as the online edition's JSON-LD, are converted. For trading session T:

| Article | Assigned session (`feature_day_primary`) |
|---|---|
| Reliable timestamp ≤ 14:30:00 on session T | T |
| Reliable timestamp > 14:30:00 on session T | Next trading session |
| Published on a weekend or market holiday (timed or date-only) | Next trading session |
| **Date only, no reliable time** | First trading session **after** the publication date. It is never assumed available before 14:30. |
| Missing or unreliable publication date | None: excluded from features, kept in `data/clean/review_news.csv` (`in_final=False`) |
| Session cannot be determined from the verified calendar | None: `calendar_status = unresolved`, excluded from features |

Archive (Wayback) capture timestamps and URL epochs are **never** used as publication times.

The sensitivity column `feature_day_same_day_sensitivity` (date-only article → same day) exists for robustness checks only. It must not be used in the primary specification.

### Per-article timing record

These columns are in `data/clean/final_news_2012_2026.csv`:

| Column | Content |
|---|---|
| `publication_date` | Original publication date from the page |
| `date_raw` | The raw date string as printed on the page |
| `publication_timestamp` | Original timestamp in Asia/Dhaka, where the page gives one |
| `publication_timestamp_utc` | The same instant in UTC |
| `timestamp_status` | `verified_page_timestamp` / `date_only_no_time` / `missing_date` |
| `timestamp_interpretation` | How the date/time was read |
| `feature_day_primary` | Assigned trading session |
| `calendar_status` | `verified` / `unresolved` |
| `alignment_reason` | Rule that produced the assignment, in words |

## 3. Trading calendar

- **Verified sessions:** the dates present in the 12 Model 1 price files (Date column only), 2012-10-01 → 2026-01-22. Weekdays absent from these files are treated as holidays or closures. Not every weekday is a trading day.
- **Outside that range:** no session is invented. Articles there are `calendar_status = unresolved` (DECISION_LOG D-16). This replaces the earlier Sunday–Thursday extension.
- **Outstanding:** an authoritative DSE holiday calendar for dates outside the price calendar. It is not needed for the primary period, which lies inside the verified calendar.

## 4. Daily aggregation and alignment

News is aggregated **independently** of market data into three levels:

| File | Grain | Merge key in Model 2 |
|---|---|---|
| `daily_stock_sentiment.csv` | session × ticker | **`trading_date + ticker`** (primary) |
| `daily_sector_sentiment.csv` | session × sector | `trading_date + sector` (sector of the ticker) |
| `daily_market_sentiment.csv` | session | `trading_date` |

Rules:
- Article rows are never merged directly with market rows.
- Article-level (`article_sentiment.csv`, `final_news_2012_2026.csv`) and aggregated datasets are both kept for reproducibility.
- The row for session T aggregates articles with `feature_day_primary == T`. The recency feature uses sessions ≤ T only (7-session exponentially weighted window, half-life 3).
- Market-wide and macro news are never copied into stock rows.
- `coverage_status`:
  - `not_crawled` rows have NaN counts and sentiment. They are missing data, **not zero news**.
  - `partial` rows are lower bounds.
  - Only `complete` rows may be read as "no news" when the volume is 0.

## 5. Leakage prevention

| Layer | Mechanism |
|---|---|
| Article | `feature_day` rules in §2. `audit_articles` checks every article: timed ≤ cutoff, date-only strictly after its date, session on the verified calendar, no session without a page date. |
| Feature row | `audit_features`, run in every build (`data/processed/leakage_audit.csv`). It recomputes each row's volume and 7-session recency volume from the articles assigned to it. **Any mismatch or after-cutoff article fails the build.** |
| Tests | `tests/test_timing.py` (`TestFeatureDay`, `TestCutoffMethodology`) and `tests/test_leakage.py` (`TestFeatureAudit`). They cover after-cutoff articles, ±1 s around 14:30 (Dhaka and UTC input), weekends, holidays, missing timestamps, missing dates, dates before and after the verified calendar, and injected leaks. |

No feature is computed from information after session T's 14:30 cutoff. That covers sentiment aggregates, news volume, and company, sector, market and recency features.

## 6. Benchmark comparison with Model 1

- Model 1 is **frozen**: it is not retrained and not modified.
- Model 2 uses Model 1's 12-stock universe, its **target definition**, its **eligible comparison dates**, its **walk-forward folds and test periods**, and the same leakage requirements.
- The comparison is Model 1 (market-only features) against Model 2 (market + news features) on the **exact common eligible dates**. These are dates present in Model 1's evaluation set and within the primary news period: ≥ 2014-01-01, `primary_period = True`.
- How rows whose `coverage_status` is not `complete` are treated must be fixed before evaluation, and applied identically in every fold. Options are to restrict them, or to mask them with a missing indicator.
- **No claim that news improves prediction is made until the comparison results establish it.**

## 7. Restrictions

- Do not modify or retrain Model 1.
- Do not use 2012–2013 in the primary training period.
- Do not treat missing timestamps as evidence of availability before 14:30.
- Do not use archive capture timestamps as publication timestamps.
- Do not treat not-crawled dates as zero-news dates.
- Do not merge news with market data until the final corrected news rebuild is verified (collection complete and leakage audit PASS).
