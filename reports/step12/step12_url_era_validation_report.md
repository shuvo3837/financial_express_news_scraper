# Step 12: URL normalisation, date parsing and URL-era validation

**Status: Completed** for the parser, normaliser and live/Wayback validation on 20 test URLs. The URL-epoch offset is validated on 5 distinct epoch articles here; a larger sample comes from the Step 14 pilot (`epoch_minus_pubdate_hours` column).

Evidence: `reports/step12/url_era_validation.csv`. Raw responses are under `data/raw/html/validation_*`. Code is in `src/fe_news/urls.py`, `dates.py`, `extract.py` and `step12.py`. Unit tests are in `tests/test_urls.py`, `test_dates.py` and `test_extract.py`.

## 1. Field separation (never merged, never substituted)

| Field | Source | Notes |
|---|---|---|
| `publication_date`, `publication_time`, `publication_datetime` (Asia/Dhaka) + `publication_datetime_utc` | Page only: JSON-LD, byline/clock span, `#news_publish_time` | A "00:00:00" time is a placeholder, so `publication_time` is left empty |
| `date_source`, `time_source`, `date_raw`, `date_format` | Provenance | |
| `raw_byline`, `author`, `author_source` | Byline | A date string is never returned as the author |
| `url_timestamp`, `url_timestamp_datetime` (UTC + Dhaka) | Trailing 10-digit epoch in the slug | Plausibility 2012 to now + 3 days. **Never used as the publication date** |
| `archive_capture_timestamp`, `archive_capture_datetime` | Wayback 14-digit timestamp | **Never used as the publication date or year** |

If the page has no date, `publication_date` stays empty and the record is flagged; no fallback to the epoch or the capture date.

## 2. URL generations observed and normalised

| Host / family | Example shape | Era | Canonical key |
|---|---|---|---|
| today `today_print` | `/print/<slug>[-epoch]` | 2012– | `today:<slug>` |
| today `today_section_article` | `/<section>/<slug>[-epoch]` | 2012– | `today:<slug>` |
| today `today_public_print`, `today_public_section` | `/public/print/<slug>`, `/public/<section>/<slug>` | about 2017–2019 | `today:<slug>` |
| today `today_special_issue` | `/special-issues/<issue>/<slug>` | | `today:<slug>` |
| online (`thefinancialexpress.com.bd`, `www.`) | `/<section>/<slug>` | Next.js era | `online:<slug>` |
| legacy gen. 1 (`thefinancialexpress-bd.com`) | `/more.php?news_id=N&date=YYYY-MM-DD`, `/print_view.php?news_id=N` | 2007 – Sep 2012, Wayback only | `legacy_php:<news_id>` **(added in Step 13; previously misclassified as non-article)** |
| legacy gen. 2 | `/index.php?ref=<base64("20_MM_DD_YY_flag_cat_newsid")>`, `/print.php?ref=` | Sep 2012 – ~Oct 2013, Wayback only | `legacy_php:<news_id>` (same id space) **(added in Step 13)** |
| legacy gen. 3 (`www.`/`print.`/bare) | `/YYYY/MM/DD/<id>` (+ `/print`, `index.php`, `.html`, feedburner query); also seen for 2007–2010 | Nov 2013 – 2016, Wayback only | `legacy:<date>/<id>` |

Noise removed in canonicalisation: `http`→`https`, `:80`, the `www.` prefix on today, a trailing `%20`, `?amp=true`, `?date=`, the trailing slash and Wayback wrappers.

## 3. Live validation results (2026-12-15)

| Result | Count |
|---|---|
| Test URLs | 20 (19 live, 1 Wayback) |
| HTTP 200 | 19 |
| Articles with a known expected date | 11 |
| Extracted date = expected date | **11 / 11** |

Findings:

- **Path variants of the same today article serve the same article:** `/print/`, `/public/print/`, `http://…:80/` and `?date=` all redirect to or serve the same page with the same date. Dedup can therefore merge them on body evidence (Step 16).
- `www.today.thefinancialexpress.com.bd` **does not resolve (DNS failure)**. Such URLs in CDX are historical only; the normaliser maps them to the today host.
- `http://`, `www.` and the bare online host all redirect to `https://thefinancialexpress.com.bd/`.
- **The legacy domain is dead live:** `www.thefinancialexpress-bd.com/2013/11/06/2482` redirects to the online homepage, so it returns HTTP 200 but **not the article**. The pipeline detects this (path changed) and does not treat it as a success. The same URL via Wayback (`id_` capture 20151023001505) extracts correctly (`legacy_bd` layout, date 2013-11-06). Pre-2016 legacy coverage therefore depends entirely on Wayback.
- Slug-only print and section URLs (2014, 2016) carry no epoch. The date comes from the page byline only.

## 4. URL-epoch hypothesis

Hypothesis: the trailing epoch is the CMS upload time, which falls near midnight before or at the start of the print edition date.

| Article | Edition date | Epoch (Dhaka) | Epoch − edition midnight (h) |
|---|---|---|---|
| 2017 print (Rohingya) | 2017-12-21 | 2017-12-20 23:30:59 | −0.48 |
| 2018 public/print (DSE/BSEC) | 2018-05-01 | | −0.02 |
| 2019 public/trade-market | 2019-04-19 | | +0.35 |
| 2022 stock-corporate | 2022-11-26 | 2022-11-25 21:49:50 | −2.17 |
| 2024 stock-corporate | 2024-12-31 | 2024-12-31 00:02:57 | +0.05 |

- Range −2.17 h to +0.35 h, so `date(epoch_dhaka + 6h)` gives the edition date in 5 of 5 cases. The older probe's +10 h rule also fits these 5.
- **Conclusion:** the epoch is upload time, *not* publication time. It may be **before** midnight of the publication date.
- **Leakage consequence:** an article whose epoch is 21:49 on day t−1 is still the day-t print edition. Under the plan's primary rule (close of day t), this article is available for t+1 prediction, **not** for day t, because the date comes from the page and the epoch is not used.
- `epoch_minus_pubdate_hours` is stored per article so that edits or re-uploads (|offset| > 30 h) are flagged as `later_edit_risk`.
- **Not yet validated:** the 2012–2016 eras (slug-only, no epoch) and the online host (no epoch in the URL; ISO datetimes in JSON-LD, converted from UTC to Dhaka). The pilot extends the sample.

## 4b. Re-verification after Steps 13–14 (2026-12-15)

The 20-URL validation above was correct for what it tested. It was **not** complete: two legacy URL generations (PHP `more.php` and base64 `index.php?ref=`) were missing and were found only through the Step 13 URL-shape audit. Further results:

- Legacy gen. 1 pages: the date comes from the edition ribbon. It matched the URL date on 7/7 pilot pages, with captures 1–150 days later.
- Legacy gen. 2 pages: the date comes from the `Published :` line, or the ribbon when absent. They agreed on 5/5 pages.
- The date inside a gen. 2 `ref` can be a browsing context rather than the publication date: one anniversary-issue article appears under 3 ref dates. Only the page date is used as publication date.
- `12:00:00` without AM/PM is a placeholder, like `00:00:00`.
- 84 pilot epochs: median −1.1 h vs edition midnight; 76/84 within ±6 h; outliers −29.6 h and +20.1 h. This confirms that epochs are upload times.

The Step 12 status remains Completed, with these corrections.

## 5. Date formats parsed (`src/fe_news/dates.py`)

| Format | Example |
|---|---|
| ISO datetime with offset | `2026-12-09T04:27:24Z` → Dhaka |
| Day Month Year (with weekday) | `Wednesday, 29 January 2014` (weekday cross-checked; mismatch flagged) |
| Month Day, Year [time] | `November 26, 2022 00:00:00` |
| Legacy | `Posted : 06 Nov, 2013 00:00:00` |
| ISO date / numeric d-m-y | `2016-01-16`, `16-01-2016` |

## 6. Reproduce

```
.venv/Scripts/python.exe fe_pipeline.py step12-validate   # about 20 polite live requests plus 1 Wayback
.venv/Scripts/python.exe fe_pipeline.py test
```
