# Financial Express news dataset, 2012–2026 (12-stock DSE universe)

This is a standalone, research-grade dataset of news from *The Financial Express* (Bangladesh), with:
- company, sector and market classification for 12 Dhaka Stock Exchange stocks;
- FinBERT sentiment;
- leakage-safe daily sentiment features.

It is built to be imported later by **DSE Research Model 2**. It contains no prices, does not modify Model 1 and does not train any model. See `HANDOVER_TO_MODEL_2.md`.

> **Status:** see `PROJECT_STATUS.md`. Collection is **progressive and still running**. The dataset files describe a documented subset of 2012–2026 days, and every daily row carries `coverage_status`. Archive availability is assessed per year in `reports/ARCHIVE_FEASIBILITY_REPORT.md`.

## Universe

| Sector | Tickers |
|---|---|
| Banking | BRACBANK, CITYBANK, PRIMEBANK |
| Pharmaceuticals | SQURPHARMA, RENATA, ACI |
| Fuel & Power | JAMUNAOIL, PADMAOIL, TITASGAS |
| Engineering | AFTABAUTO, BDWELDING, BSRMSTEEL |

Excluded and never tagged: EXIMBANK, BEXIMCO, SUMITPOWER, GPHISPAT, GP, ROBI. Mapping: `mappings/stock_mapping.csv` and `docs/STOCK_MAPPING_METHODOLOGY.md`.

## Main outputs

| File | What |
|---|---|
| `data/clean/final_news_2012_2026.csv` | One row per unique article, with classification, sentiment, timing and provenance |
| `data/processed/article_sentiment.csv` | Article-level sentiment (FinBERT selected; LM kept) |
| `data/processed/daily_stock_sentiment.csv` | Trading day × ticker features |
| `data/processed/daily_sector_sentiment.csv` | Trading day × sector features |
| `data/processed/daily_market_sentiment.csv` | Trading day market, financial and macro features |
| `data/processed/daily_coverage.csv` | Per trading day: complete / partial / not_crawled |
| `data/raw/all_news_raw.csv`, `failed_articles.csv`, `crawl_checkpoint.json` | Every extracted record, failures, crawl state |
| `data/archive_inventory/*` | Archive coverage evidence (CDX, missing dates, errors) |
| `data/annotated/human_annotated_news.csv` | 295 validation labels. **AI-produced, not human**; see `label_source`. |

Columns are documented in `docs/DATA_DICTIONARY.md`.

## Quick start (Windows, project venv)

```
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe fe_pipeline.py test                       # 189 unit/regression tests
.venv\Scripts\python.exe fe_pipeline.py crawl-status               # what has been collected
.venv\Scripts\python.exe fe_pipeline.py build-dataset --end 2026-12-15   # rebuild all outputs from the registry
```

Continue collection. Each command is resumable; run 3 workers in parallel:
```
.venv\Scripts\python.exe fe_pipeline.py crawl --worker 0 --workers 3 --start 2012-01 --end 2026-12 --confirm-full
.venv\Scripts\python.exe fe_pipeline.py crawl-legacy --start 2012-01 --end 2013-12
.venv\Scripts\python.exe fe_pipeline.py cdx --hosts thefinancialexpress-bd.com
```

The first FinBERT run downloads `ProsusAI/finbert` (about 440 MB) to the Hugging Face cache. Re-builds score only new or changed articles: the cache is `data/interim/build/sentiment_cache.csv`.

## Method in one paragraph

**Collection.** Articles come from the live FE print-edition archive (`today.thefinancialexpress.com.bd`; business sections from 2013-11). For 2012–2013 business news they come from Wayback captures of the legacy domain. Raw HTML is kept immutably, and every step writes a JSON manifest.

**Processing.** Extraction is followed by:
- company tagging with a 12-company dictionary and a primary-subject rule;
- sector, market and macro flags kept as separate levels;
- relevance and article type;
- five-level de-duplication;
- cleaning;
- FinBERT inference (no fine-tuning).

**Alignment.** Each article is mapped to the first DSE trading day after its publication date (close 14:30 Dhaka; date-only news is used from the next session). Daily features use only those articles. Days that were not collected are NaN, never "no news".

Details:
- `docs/NEWS_CLASSIFICATION_METHODOLOGY.md`
- `docs/NEWS_FEATURE_ENGINEERING.md`
- `docs/ANNOTATION_GUIDELINE.md`
- `DECISION_LOG.md`

## Validation (AI-adjudicated labels, not human)

| Component | Held-out result (n = 124) | Report |
|---|---|---|
| Company tags | P 0.91 / R 0.81 on annotator-visible text (full-text lower bound P 0.60) | `reports/CLASSIFICATION_FINDINGS.md` |
| Relevance (relevant vs not) | Accuracy 0.84 | same |
| Market-wide | Accuracy 0.90 | same |
| Article type | Accuracy 0.52 (descriptive only) | same |
| Sentiment, FinBERT | Macro-F1 0.56 (LM 0.49, baseline 0.18) | `reports/SENTIMENT_VALIDATION_REPORT.md` |
| AI–AI agreement | κ 0.81–0.98 | `reports/ANNOTATION_AGREEMENT_REPORT.md` |

Human inter-annotator agreement is **not measured**.

## Terms of use of the source

FE's robots.txt (2026-12-16) allows crawling, with `Content-Signal: search=yes, ai-train=no, use=reference`. In line with that signal:
- this project crawls politely (about 1 request per second in aggregate);
- it uses pre-trained models for inference only;
- it trains nothing on FE text;
- it is intended for academic reference.

**Do not redistribute the article text.** Share derived numeric features and article ids or URLs instead.
