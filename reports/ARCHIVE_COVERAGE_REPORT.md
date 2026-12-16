# Archive coverage report: Financial Express, 2012–2026

Generated 2026-12-16 from the registry (`data/interim/checkpoints/fe_registry.sqlite`) by `fe_news.coverage.build`, plus `data/archive_inventory/yearly_summary.csv`. **Snapshot of a running process:** the CDX inventory and the full crawl were still running when this was written. Regenerate with:

```
.venv\Scripts\python.exe -c "import sys;sys.path.insert(0,'src');from datetime import date;from pathlib import Path;from fe_news import registry;from fe_news.coverage import build;print(build(registry.connect(),Path('data/archive_inventory'),date(2012,1,1),date(2026,12,15)))"
```

## 1. Deliverables

| File | Rows | Content |
|---|---|---|
| `data/archive_inventory/cdx_article_urls.csv` | 103,992 URLs (91,136 article keys) | One row per article-candidate URL seen in Wayback CDX: host, URL family, **edition date and its source** (FE listing date › legacy URL date › URL epoch; never the capture time), capture counts by status, distinct digests, duplicate captures, fetch status |
| `data/archive_inventory/archive_coverage.csv` | 180 months | Per month: days crawled, complete, empty or failed; article keys by edition month per host; CDX capture rows by **capture** month (labelled as such); pages fetched ok/failed |
| `data/archive_inventory/missing_dates.csv` | 5,293 dates | Every date 2012-01-01…2026-12-15 that is not `collected_complete`, with its status (`not_crawled`, `discovered_not_collected`, `archive_day_empty`, `discovery_failed`) and the CDX keys known for it |
| `data/archive_inventory/archive_errors.csv` | 136 | Failed requests. Each is marked "NOT evidence of zero captures/articles" |
| `data/archive_inventory/yearly_summary.csv` | 15 | Year totals of the above |

## 2. Sources

| Source | Access | Business news | Evidence |
|---|---|---|---|
| `today.thefinancialexpress.com.bd` (print edition) | **Live** archive `/archive/YYYY-MM-DD` and dated section listings `/<section>?date=` | **From 2013-11-01.** Every crawled day from 2013-11-01 has `stock-corporate` and `trade-market` listings (4–15 links each). The sampled day 2013-10-17 and all 2012–2013 sampled days before it have none. The 2012-01 "stock-corporate" listings hold weekend features ("Hugo Chavez on cancer", "Critics of capitalism"), not business news. | `discovery_log`: 1,718 tasks, all done |
| `thefinancialexpress-bd.com` (legacy) | **Wayback Machine only.** The domain redirects to the homepage. | yes (`more.php` → `index.php?ref=` → `/YYYY/MM/DD/id`) | CDX: 35 monthly domain batches done (2012-01 → 2015-05), 6 failed with HTTP 503 (2014-02, -03, -09, -11, 2015-01, -05), later months still queued |
| `thefinancialexpress.com.bd` (online, Next.js) | Live | yes | 4 pilot pages only. CDX for this host was **not queried**. |
| Wayback CDX of the today host | Existing inventory `cdx_inventory_2012_2026.csv` (155,391 rows) | — | Captures exist only from **2017-08**. The **2016 batch failed (HTTP 503, "Internet Archive Temporarily Offline")**, so the absence of earlier captures is **NOT VERIFIED**. It is not evidence of zero. |

## 3. Year by year

The columns measure different things and must not be added up:
- **Legacy keys**: distinct legacy-domain article keys by edition year (URL date).
- **Today CDX keys**: today-host article keys seen in Wayback, by edition year.
- **Sampled days**: live-archive days probed in discovery, and those with business-section listings.
- **Crawled days**: days whose full crawl finished (`crawl_days` complete).

A CDX capture is not an article. Keys are de-duplicated URLs. Capture rows are reported only by capture month in `archive_coverage.csv`.

| Year | Legacy keys (min–max per month) | Today CDX keys | Sampled days (business) | Crawled days complete | Pages fetched ok / failed |
|---|---|---|---|---|---|
| 2012 | 4,194 (153–685, 12/12 months) | 5 | 35 (0 real*) | 30 | 341 / 13 |
| 2013 | 7,523 (175–1,461, 12/12 months) | 4 | 21 (16, all Nov) | 14 | 440 / 0 |
| 2014 | 16,787 (309–2,491)† | 8 | 5 (5) | 0 | 133 / 0 |
| 2015 | 860 (25–757, 4 months)† | 1 | 35 (33) | 30 | 687 / 117 |
| 2016 | not queried yet | 2 | 5 (5) | 0 | 98 / 0 |
| 2017 | — | 2,057 (from Aug) | 23 (21) | 17 | 424 / 0 |
| 2018 | — | 7,539 | 5 (5) | 1 | 92 / 0 |
| 2019 | — | 5,593 | 35 (35) | 31 | 1,010 / 0 |
| 2020 | — | 3,706 | 4 (4) | 0 | 10 / 0 |
| 2021 | — | 4,158 | 32 (26) | 21 | 558 / 0 |
| 2022 | — | 3,955 | 5 (5) | 0 | 6 / 0 |
| 2023 | — | 3,368 | 33 (25) | 26 | 711 / 0 |
| 2024 | — | 11,498 | 4 (4) | 0 | 6 / 0 |
| 2025 | — | 7,329 | 5 (5) | 0 | 10 / 0 |
| 2026 (to 12-15) | — | 6,563 | 4 (4) | 0 | 8 / 0 |

\* The four 2012 days with a "stock-corporate" listing are mislabelled feature pages (§2).
† The legacy CDX for 2014–2015 is incomplete: 6 failed batches, and the queue stops at 2015-05.

**Days without business listings among sampled 2015–2023 days** (for example 2015-02-22, a few 2021/2023 days) are `archive_day_empty` or holidays. 13 dates in total are `archive_day_empty`. These are recorded, not imputed.

**Fetch failures:** 130 live article URLs returned **HTTP 404**. All URL variants were also 404, so they are dead links on FE's own listings (2012-01: 13, 2015-10: 117). They are recorded in `archive_errors.csv` and `data/raw/failed_articles.csv`. They are **not** counted as "no news".

## 4. Listing recall (previous session, `reports/step13/`)

Live listings against independent Wayback captures of the same days:

| Years | Recall | Notes |
|---|---|---|
| 2017–2020, 2022, 2024–2026 | 0.88–1.00 | |
| 2021 | 0.66 | Misses are almost all special or anniversary issues and `trade-commodities`. Only 3 business-section URLs were missed in total. `trade-commodities` is now always queried. |
| 2023 | 0.74 | As for 2021 |
| ≤ 2016 | **Not measurable** | There are no today-host Wayback captures before 2017, and the 2016 query failed |

## 5. What this report does not claim

- It does not claim that every FE article of 2012–2026 is available. Pre-2013-11 business news exists **only** as Wayback captures of the legacy domain. Those are a sample of what was archived (about 150–1,500 articles per month), not of what was published (about 60 per day in print).
- It does not count failed queries as zero, and it does not use CDX capture counts as article counts.
- **Collection** completeness is a separate question from **archive** availability. See `reports/FULL_COLLECTION_REPORT.md` and `reports/ARCHIVE_FEASIBILITY_REPORT.md`.
