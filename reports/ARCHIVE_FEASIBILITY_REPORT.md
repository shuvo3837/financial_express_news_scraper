# Archive feasibility report: can 2012–2026 be covered?

Date: 2026-12-16. Evidence: `reports/ARCHIVE_COVERAGE_REPORT.md`, `data/archive_inventory/*`, `reports/step13/coverage_decision.md` (listing recall), `discovery_log` and `crawl_days` in the registry.

## 1. Gate definitions (fixed before classification)

This gate classifies **archive availability**: whether the news of a year can be collected, and from what source. Collection progress is reported separately in §3.

| Class | Rule |
|---|---|
| **VERIFIED COVERAGE** | The live FE archive has business-section listings (`stock-corporate`, `trade-market`) on every sampled trading day of the year: ≥ 4 days spread over the year, or a fully crawled month. Business-section listing recall against independent Wayback captures is ≥ 0.80 where measurable. |
| **PARTIAL COVERAGE** | Only part of the year meets VERIFIED. The rest is LIMITED. |
| **LIMITED COVERAGE** | Business news is available **only** as Wayback captures of the legacy domain: a non-random sample of what was published. There must be ≥ 150 article keys in every month. |
| **UNAVAILABLE / NOT VERIFIED** | None of the above, or the evidence query failed. |

## 2. Classification

| Year | Class | Evidence | Caveats |
|---|---|---|---|
| **2012** | **LIMITED COVERAGE** | Legacy Wayback: 4,194 article keys, every month 153–685. Live archive: 35 sampled days, editions present, but **no business sections** (the January "stock-corporate" listings are features). | Business news is a Wayback sample. Daily features will be sparse and partial. Non-business sections (first page, editorial, …) are live and complete. |
| **2013** | **PARTIAL COVERAGE** | Jan–Oct: LIMITED (legacy keys 175–772 per month, every month). Nov–Dec: VERIFIED (business sections on every crawled day from 2013-11-01: 15 days crawled, all with listings). Legacy keys continue (1,067 and 1,461). | The previous session's "May–Oct 2013 thin" finding is **superseded**. It came from an unfinished CDX query; those months now hold 175–772 keys each. The exact start of the live business sections lies between 2013-10-18 and 2013-11-01. |
| **2014** | **VERIFIED COVERAGE** | 5/5 sampled days have business sections. Legacy Wayback adds 16,787 keys (gen-3 URLs). | Live recall **not measurable** (no today-host Wayback before 2017). Legacy CDX 2014-02/03/09/11 failed with 503 and is **not** zero. |
| **2015** | **VERIFIED COVERAGE** | 33/35 sampled days (the other 2 are archive-empty days). 2015-10 fully crawled: 31 days, 752 selected, 631 fetched, 121 dead links (HTTP 404 on FE's own listing). | Recall not measurable. 16 % of 2015-10 listing links are dead. That is an FE defect, not an archive gap. |
| **2016** | **VERIFIED COVERAGE** | 5/5 sampled days have business sections. | Recall not measurable: the today-host CDX 2016 query failed (HTTP 503), and legacy CDX for 2016 was not yet queried. Thinnest evidence of the VERIFIED years. |
| **2017–2020** | **VERIFIED COVERAGE** | Business sections on every sampled day (2017: 21 of 23 sampled days; the other 2 were empty or holiday days). Recall 0.88–1.00. 2019-07 fully crawled (999/999 fetched). | |
| **2021** | **VERIFIED COVERAGE** | Business sections on 26/32 sampled days (the rest are archive-empty days). Overall listing recall 0.66, but only 3 business-section misses. | Recall is below 0.80 overall. The misses are special issues and `trade-commodities`, which is now always queried. Business-section recall clears the gate. |
| **2022** | **VERIFIED COVERAGE** | 5/5 sampled days; recall ≥ 0.88 | |
| **2023** | **VERIFIED COVERAGE** | Business sections on 25/33 sampled days; 2023-04 crawled (27 days, 644/644 fetched). Overall recall 0.74, with the same pattern as 2021. | As 2021. Model 1 also reports 2023 separately. |
| **2024–2026** | **VERIFIED COVERAGE** | 4–5/5 sampled days each; recall ≥ 0.88 | 2026 runs to 2026-12-15. The price calendar ends 2026-01-22, so later days are `calendar_verified=False`. |

**Summary:**

| Years | Coverage | Source |
|---|---|---|
| 2014–2026 | Verified | Live archive |
| 2013 | Partial | Wayback-limited until October, verified from November |
| 2012 | Limited | Business news from Wayback captures only |

No year is UNAVAILABLE. This is a statement about **availability**. The dataset becomes complete only when collection finishes (§3).

## 3. Collection status (separate from availability)

The full crawl processes whole months in bit-reversal order with 3 polite workers (DECISION_LOG D-04 and D-06), at about 3.4 days per minute, so a full pass needs about 27 h. Legacy Wayback collection runs at about 7 s per article. Status at the time of writing:

| Source | Status |
|---|---|
| Live archive | 2012-01, 2015-10, 2019-07 complete; 2013-11, 2021-05, 2023-04 and further months in progress. Current figures are in `fe_pipeline.py crawl-status` and `data/raw/crawl_checkpoint.json`. |
| Legacy Wayback (2012–2013) | Running month by month |
| CDX (legacy domain) | Queued through 2016. 6 batches failed with 503 and will be retried. |

Therefore the dataset at any snapshot covers a **known subset of days**. Every daily feature row carries `coverage_status` (complete / partial / not_crawled), and not-crawled days are NaN, not zero (`docs/NEWS_FEATURE_ENGINEERING.md` §6).

## 4. Implications for Model 2 (researcher's decision; nothing changed here)

1. Test years 2016–2025 are all VERIFIED. No shortening of the evaluation window is required by archive availability.
2. 2012 and Jan–Oct 2013 are training-period years whose business news is a Wayback sample. Training rows there have systematically lower `news_volume`. Use `coverage_status` (it is at best `partial` for these days) as a mask, or run a sensitivity check that starts training at 2013-11-01 or 2014-01-01. Model 1 was **not** modified. If the window changes, Model 1 must be re-run on the same window by the researcher.
3. Re-run this gate after the CDX queue finishes. The 2014–2016 legacy months and the today-host 2016 query are the open items.

## 5. Update 2026-12-16: approved methodology

The researcher has decided the open question in §4 (DECISION_LOG D-14). The **primary Model 2 training period starts 2014-01-01**.
- 2013 (PARTIAL) is used only for labelled exploratory or robustness analysis.
- 2012 (LIMITED) is for historical reference only.

The prediction cutoff is confirmed at 14:30 Asia/Dhaka (D-15). Dates outside the verified price calendar are `unresolved` (D-16). §1–§4 above are kept unchanged as the record of the evidence.
