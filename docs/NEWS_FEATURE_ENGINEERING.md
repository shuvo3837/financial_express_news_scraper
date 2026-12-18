# News feature engineering (daily stock, sector and market sentiment)

Version `features-1.0`. Updated 2026-12-16 for the approved Model 2 methodology (DECISION_LOG D-14 … D-19; `docs/MODEL_2_METHODOLOGY.md`).
Code: `src/fe_news/timing.py` (session assignment), `features.py` (aggregation), `leakage.py` (audit), `build.py` (pipeline).
Tests: `tests/test_timing.py`, `tests/test_features.py`, `tests/test_leakage.py`.

Outputs of `fe_pipeline.py build-dataset`, all in `data/processed/`:
- `article_sentiment.csv`
- `daily_stock_sentiment.csv`
- `daily_sector_sentiment.csv`
- `daily_market_sentiment.csv`
- `daily_coverage.csv`
- `leakage_audit.csv`

This project produces **news-side features only**. No prices are read: only the `Date` column of the Model 1 price files, for the trading calendar. Nothing is merged with market data here. The join happens in Model 2: stock rows on `trading_date + ticker`, sector rows on date + sector, market rows on date.

## 1. Timestamp normalisation

| Source | What the page gives | Normalisation | `timestamp_status` |
|---|---|---|---|
| Online edition (`thefinancialexpress.com.bd`) | JSON-LD `datePublished` with an offset (often UTC) | Converted to Asia/Dhaka (UTC+6): `publication_timestamp`, plus `publication_timestamp_utc` | `verified_page_timestamp` |
| Legacy domain, some pages | "Published: …" with a time | Read as Asia/Dhaka | `verified_page_timestamp` |
| Print edition (`today.thefinancialexpress.com.bd`), almost the whole corpus | Date only (byline or edition ribbon) | `publication_date` only. A midnight placeholder is not treated as a time. | `date_only_no_time` |
| No trustworthy date | — | Not aligned. The article goes to the review dataset (`date_unreliable`), excluded from features. | `missing_date` |

The raw printed date string is kept in `date_raw`. **Archive capture timestamps and URL epochs are never used** as publication times. They only show when a crawler saw the page.

## 2. Cutoff and session assignment (approved: 14:30 Asia/Dhaka)

Prediction time for trading session T is **14:30 Asia/Dhaka** (`config/settings.json` → `timing.market_close_local`; approved, D-15). Each article gets `feature_day_primary`, the **first trading session whose cutoff is at or after the moment the article was available**:

| Article | Session |
|---|---|
| Timed, ≤ 14:30:00 on a trading day | That day |
| Timed, > 14:30:00 on a trading day | Next trading session |
| Timed or date-only, on a weekend or holiday | Next trading session |
| Date-only (no reliable time) | First trading session **after** the publication date. It is never assumed available before 14:30. |
| Missing date | None (excluded) |
| Session not determinable from the verified calendar | None. `calendar_status = unresolved`, excluded. |

- `alignment_reason` states the rule applied, in words.
- `feature_day_same_day_sensitivity` (a date-only article on its own day) is for robustness checks only and **must not be used in the primary specification**.

## 3. Trading calendar

| Range | Source | Treatment |
|---|---|---|
| 2012-10-01 → 2026-01-22 | Dates present in the 12 Model 1 price files | Verified sessions. Weekdays absent from the files are holidays or closures. |
| Outside that range | No verified source | **No session is invented.** Articles get `calendar_status = unresolved` and no feature row (D-16). The earlier Sunday–Thursday extension (D-07) is disabled and kept in settings for the record. |

An authoritative DSE holiday calendar for dates outside the price calendar is still outstanding (`REMAINING_TASKS.md`). The primary period lies inside the verified calendar.

## 4. Article inclusion

An article contributes to features only when all of these hold:
- it is in `data/clean/final_news_2012_2026.csv`: de-duplicated, reliable date, not rejected, not excluded by review;
- `financial_relevance == "relevant"`;
- it has a FinBERT label in {positive, negative, neutral} (DECISION_LOG D-11, D-12);
- its `feature_day_primary` is a verified session.

`uncertain` articles are excluded, as a precision choice.

## 5. Levels (kept separate: DECISION_LOG D-03)

| File | Key | An article counts when… |
|---|---|---|
| `daily_stock_sentiment.csv` | `date`, `ticker` (12) | the ticker is in `tickers` (primary-subject companies only, tagger v2.1) |
| `daily_sector_sentiment.csv` | `date`, `sector` (4) | the sector is in `sector` (company sector, peer company, or strong sector evidence) |
| `daily_market_sentiment.csv` | `date` | `market_*`: `is_market_news`; `financial_*`: all relevant articles; `macro_*`: `is_macro_news` |

Market-wide and macro news is **never copied into stock rows**.

## 6. Feature definitions (per key and session T)

| Column | Definition |
|---|---|
| `news_volume` | Number of contributing articles assigned to T |
| `positive_count`, `negative_count`, `neutral_count` | Counts by FinBERT label |
| `avg_sentiment` | Mean FinBERT score, where score = p(positive) − p(negative) ∈ [−1, 1] |
| `net_sentiment` | (pos − neg) / news_volume |
| `pos_neg_balance` | (pos − neg) / (pos + neg); NaN if there are no polar articles |
| `sentiment_intensity` | Mean of the absolute score |
| `recency_weighted_sentiment` | Exponentially weighted mean of article scores over the 7 sessions ending at T (sessions ≤ T only), weight 0.5^(age/3). Window and half-life were fixed a priori. |
| `recency_window_volume` | Articles in that window |
| `has_news` | 1 if news_volume > 0 |
| `source_days_total` | Calendar dates whose editions feed T under the primary rule: (previous session, T − 1] |
| `source_days_crawled` | How many of those dates were collected |
| `coverage_status` | `complete` / `partial` / `not_crawled` (§7) |
| `calendar_verified` | Always True: rows exist only for verified sessions |
| `primary_period` | True if T ≥ 2014-01-01, the approved primary training start (D-14) |
| `features_version` | `features-1.0` |

## 7. Missing data is not "no news"

Collection is progressive (DECISION_LOG D-04). Crawl state is **snapshotted immediately before extraction** (`data/interim/build/coverage_snapshot.json`), so every date counted as crawled has all its pages in the extracted file.

A source date counts as crawled when:
- **Live archive:** its `crawl_days.status = complete`. Discovery succeeded and every selected article was fetched, or definitively failed with HTTP 404/410.
- **Legacy domain (2012–2013):** every legacy article key with that URL date is terminal: some variant fetched, or 3 failed attempts.
- Dates before 2013-11-01 are **archive-limited**: their business news comes from Wayback captures only. A session fed by such a date is at best `partial`.

| `coverage_status` | Meaning |
|---|---|
| `complete` | All source dates crawled. `news_volume == 0` means no news. |
| `partial` | Some source dates crawled, or archive-limited. Counts are lower bounds. |
| `not_crawled` | No source date crawled. Counts, `has_news` and sentiment are **NaN, not 0**. A not-crawled session that still has a collected article (for example from the pilot) reports its observed counts. |

## 8. Leakage tests

**In every build** (`leakage.audit_features` → `data/processed/leakage_audit.csv`), any FAIL stops the build:

| Check | Verifies |
|---|---|
| `contributing_timed_article_after_cutoff` | No timed article published after 14:30 on its session feeds that session |
| `contributing_date_only_not_previous_day` | No date-only article feeds the session of its own publication date |
| `contributing_feature_day_not_trading_day` / `feature_row_outside_verified_calendar` | Sessions and rows are verified trading days |
| `contributing_feature_day_without_page_date` | No session is derived from capture or URL time |
| `{stock,sector,market}_volume_not_reproducible` | Each row's volume equals an independent recount of the articles assigned to that session |
| `{stock,sector,market}_recency_uses_other_than_past_window` | The recency volume equals a recount over the 7 sessions ending at T, so no future session contributes |

**Unit tests:**
- `tests/test_timing.py`:
  - 14:29:59 / 14:30:00 / 14:30:01 in Dhaka time, and the same boundary from UTC input;
  - after-cutoff before a holiday;
  - weekend and holiday date-only articles;
  - a missing time with a midnight placeholder;
  - a missing date;
  - unresolved sessions before and after the verified calendar.
- `tests/test_leakage.py` (`TestFeatureAudit`): a clean build passes; an after-cutoff article pushed into a session fails; a future count injected into a recency window fails.
- `tests/test_features.py`: market news is not copied to stocks; no future leakage in recency; not-crawled gives NaN; archive-limited gives partial.

## 9. Known limitations

- Date-only timing loses intraday information. Same-day reactions to morning print news are not captured under the primary rule.
- Sentiment is FinBERT inference. Held-out macro-F1 is 0.56 against AI-adjudicated labels (`reports/SENTIMENT_VALIDATION_REPORT.md`). Daily averages are noisy at low volume.
- Stock-level news is sparse. Sector and market levels are denser.
