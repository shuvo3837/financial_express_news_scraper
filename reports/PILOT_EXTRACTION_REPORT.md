# Pilot extraction report (100-article pilot)

**Status: VERIFIED for extraction, timing and cleaning. Classification and sentiment: measured; see the caveats in §5.**
Date: 2026-12-16. Deliverable: `data/pilot/pilot_100_articles.csv`, 110 articles (pilot round 5, tagger `universe12-2.1`).

## 1. What the pilot is

- **Selection:** the stratified pilot of the previous session (`reports/step14/pilot_quality_report.md`). 141 URLs were spread over **every year 2012–2026** and over all three FE hosts and URL generations:
  - today host: section pages and print pages;
  - legacy domain: `more.php`, `index.php?ref=` and `/YYYY/MM/DD/id`;
  - online Next.js site.

  The selection covers all sections, **not** only business sections. It was designed to stress the extractor, so most articles are not financial (§4).
- **Rounds:** r1 to r4 (2026-12-15/16) fixed extractor, timing and dictionary problems. Each round is kept in `data/interim/pilot/`. **Round 5** (this report) re-processes the same raw HTML with the 12-stock tagger v2.1 (DECISION_LOG D-10) and the cleaning stage `clean-1.0`. No page was re-downloaded: raw HTML is immutable.
- **Commands** (reproducible):
  ```
  .venv\Scripts\python.exe fe_pipeline.py process --out data/interim/pilot/pilot_r5_articles.csv --log data/interim/pilot/pilot_r5_extraction_log.csv --where "u.canonical_url IN (SELECT canonical_url FROM pilot WHERE pilot_round='pilot_r1')"
  python: fe_news.clean.run(pilot_r5_articles.csv, r5_clean_work/, r5_clean/, end=2026-12-15)
  python: fe_news.sentiment_run.run(r5_clean/final_news_2012_2026.csv, r5_clean/final_with_sentiment.csv)
  ```

## 2. Funnel

| Stage | Count | Notes |
|---|---|---|
| Pilot URLs | 141 | 2 had no retrievable page (`reports/step14/pilot_failed_urls.csv`) |
| Extracted records | 139 | 125 `ok`, 14 `partial` |
| Partial: body short or missing | 10 | Photo pages and caption-only items |
| Partial: no publication date on page | 4 | Legacy pages without a dateline |
| Duplicates merged (five-level dedup) | 14 | Same article under URL variants (print/section, `ref=`/`more.php`). Body evidence was required for each merge. |
| Listing date vs page date conflict | 4 | Rejected. The page date is not trusted when it contradicts the edition listing. |
| Outside 2012-01-01 … 2026-12-15 | 2 | |
| **Final (clean)** | **110** | 0 rejected for short body after cleaning |
| Review file (kept in final) | 3 | Entity flags: Beximco Pharma (not in universe) ×2, a Square group entity |

The reject reasons overlap. One record can have several, so the stage counts add up to more than the 29 rejected records.

## 3. Field completeness (110 final articles)

| Field | Present | Source |
|---|---|---|
| headline | 100 % | page `<h1>` / JSON-LD |
| article_body | 100 % (≥ 185 chars; median 2,020) | page body. Cleaned of HTML artifacts and boilerplate (`clean_text`). |
| publication_date | 100 % | page byline (88), print byline (7), edition ribbon (7), JSON-LD (4), legacy publish time (4) |
| publication_timestamp | 4 (3.6 %) | Only the online site gives a time. The print edition is date-only, so it uses the `previous_day` rule. |
| author | 49 % | Byline. Many FE items are unsigned staff reports. |
| section | 87 % of extracted records | page or listing section |
| archive_url, archive_capture_timestamp | 11 Wayback articles | Legacy domain 2012–2013 |
| feature_day_calendar_verified | 91 True / 19 False | False = outside the Model 1 price calendar (2012-01…09 and 2026-01-23+) |

Sources: today host 95, legacy domain via Wayback 11, online site 4.

## 4. Classification on the pilot (tagger v2.1)

| Output | Distribution |
|---|---|
| financial_relevance | irrelevant 71 · relevant 33 · uncertain 6 |
| news_level | none 71 · sector 15 · stock 10 · market 8 · macro 6 |
| article_type | irrelevant_general 71; regulatory 7; macro 7; company_specific 7; banking/monetary 5; market trading 5; corporate announcement 4; industry/sector 3; earnings 1 |
| tickers | BRACBANK ×7, PRIMEBANK, SQURPHARMA;RENATA, ACI |

The high irrelevant share is expected. The pilot samples all sections: sports, world, politics, etc. The full crawl collects the business sections completely, and other sections only through the relevance prefilter (DECISION_LOG D-05).

## 5. Accuracy on the pilot

38 of the 110 pilot articles are also in the 171-article development annotation sample. The labels there are AI-adjudicated, **not human** (DECISION_LOG D-09).

| Measure (n = 38) | Result |
|---|---|
| Company tags | 7 correct, 0 false positives, 0 missed |
| Sector tags | 8 correct, 8 false positives, 1 missed |
| Relevance (3-class / relevant vs not) | 0.605 / 0.763 |
| Market-wide | 0.921 |
| Article type | 0.553 |
| Sentiment accuracy (3-class) | FinBERT 0.579 · LM 0.526 |

**Caveat:** tagger v2.1 was tuned on that same development sample, so the classification numbers above are optimistic. Unbiased figures come from the held-out sample in `reports/CLASSIFICATION_FINDINGS.md`. Sentiment methods were not tuned on it.

Sentiment on all 110 articles:

| Method | Neutral | Negative | Positive |
|---|---|---|---|
| FinBERT (selected) | 69 | 22 | 19 |
| LM lexicon | 25 | 60 | 25 |

LM over-predicts negative. That is a known property of the LM lexicon on news text, and it agrees with the validation result in `reports/SENTIMENT_VALIDATION_REPORT.md`.

## 6. Conclusions for full collection

1. Extraction is reliable on all host generations. There were no failures and no parser exceptions. Partial records are photo or caption pages and undated legacy pages, and they are rejected by rule.
2. URL-variant duplicates are common (14 / 139 ≈ 10 %). De-duplication with body evidence is mandatory before aggregation.
3. Exact timestamps are almost never available. Date-only alignment with the conservative previous-day rule is the realistic design (`docs/NEWS_FEATURE_ENGINEERING.md`).
4. Collection should concentrate on business sections. That rule was adopted for the full crawl (D-05).
