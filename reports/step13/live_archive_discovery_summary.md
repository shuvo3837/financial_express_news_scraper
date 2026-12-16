# Live-archive discovery: summary (Step 13 complement)

**Status: COMPLETED WITH LIMITATIONS.** This was a stratified *sample* of 66 edition days (60 sampled at 4–5 per year for 2012–2026, plus 6 fixed test dates). **A sample does not establish complete archive coverage.** It measures the archive's availability, density and listing caps, which is what the coverage decision needs. Full-range discovery (about 5,000 days, about 1.5 requests per day) is gated with `--confirm-full`.

Files:
- `reports/step13/live_archive_discovery.csv`: one row per discovered URL, with listing date, section, original URL, canonical URL, host, article key, URL family, URL epoch, listing headline and discovery source.
- `reports/step13/live_archive_discovery_tasks.csv`: one row per request task, with HTTP status, link count, attempts and section detail.
- Logs and manifests: `data/logs/discover/`. Resume state: the `discovery_log` table in the registry. Completed tasks are skipped on re-run.

## Results

| | |
|---|---|
| Archive day requests | 66 done, 0 failed |
| Dated section-listing requests | 469 done, 0 failed |
| Distinct article keys listed | 4,702 |
| Empty archive days | 2 (2013-10-17, 2015-02-22). Plausibly non-publication days after Eid-ul-Azha and Language Martyrs' Day; not verified |

| Year | Days | Mean links on archive page per day | Extra articles from dated section listings | Business sections present |
|---|---|---|---|---|
| 2012 | 5 | 30.8 | 36 | **no** |
| 2013 | 4 | 23.2 | 35 | **no** |
| 2014 | 5 | 60.0 | 202 | yes |
| 2015 | 4 | 36.2 | 65 | yes |
| 2016 | 5 | 51.0 | 116 | yes |
| 2017–2026 | 4–5 each | 53.8–61.8 | 61–125 | yes |

## Listing caps and pagination

- The `/archive/YYYY-MM-DD` page shows **at most 6 links per section**. Every capped section is re-queried via `/<section>?date=DD-MM-YYYY`, which returns the full day list. No second page was observed. The extra-articles column above shows the cap is material: it hid 61–202 articles per sampled year.
- Sections that never appear on the archive page are never capped, and so were never queried. `trade-commodities` (international commodity and oil news) and `features-analysis` have working dated listings; both are now queried for every discovered day (`collection.always_query_sections` in `config/settings.json`). This applies to days discovered from now on: the 66 sampled days were discovered before the change.
- Special and anniversary issues (`/special-issues/…`, `/28th-anniversary-issue-1/…`) are not reachable from day listings. They remain in the inventory via CDX only.

## Completeness check against the Wayback inventory

The Wayback inventory gives an independent check on how complete the listings are. For each sampled day, I took the today-host articles Wayback knows about whose URL-epoch edition date is that day, and measured the share also found by live discovery:

| Year | 2017 | 2018 | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 | 2026 |
|---|---|---|---|---|---|---|---|---|---|---|
| Recall (archive + section listings) | 0.99 | 1.00 | 0.81 | 1.00 | 0.66 | 1.00 | 0.74 | 1.00 | 0.94 | 0.92 |
| Archive page only | 0.84 | 0.99 | 0.62 | 0.99 | 0.55 | 0.90 | 0.69 | 0.86 | 0.74 | 0.67 |

The misses are mainly special or anniversary issues (2021-11-09), `trade-commodities`, and print-path duplicates of listed articles. Only 3 missed articles were in `stock-corporate` or `trade-market`. No recall can be measured for 2012–2016: no Wayback capture of the today host exists before 2017, and slug-only URLs carry no epoch.

## 2012–2013: the today host is not the business-news source

On 2012–2013 days, the today-host archive lists only front page, politics, last page, sports, editorial and opinion (23–31 articles per day). **No stock-corporate or trade-market section exists.** Business news from those years was published on the legacy domain `thefinancialexpress-bd.com`, which is dead live (it redirects to the homepage) and reachable only through Wayback. See `coverage_decision.md`.
