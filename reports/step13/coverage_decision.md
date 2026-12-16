# Step 13: Coverage decision memo

Date: 2026-12-15. Status: **COMPLETED WITH LIMITATIONS**. The CDX inventory of the legacy domain covers capture months 2012-01 to 2013-05; later months and the online-host targets are still being queried. The memo's conclusions for 2016–2025 do not depend on the outstanding queries. The 2013 conclusion is provisional.

Evidence files: `yearly_coverage_audit.csv`, `host_coverage_audit.csv`, `cdx_inventory_summary.csv` (by **capture** year, labelled as such), `failed_requests.csv`, `live_archive_discovery*.csv`, `live_archive_discovery_summary.md`. The consolidated CDX inventory is `data/interim/financial_express/cdx_inventory_consolidated.csv.gz` (212,546 capture records with original URL, timestamp, status, MIME type, digest, host and source). Regenerate with `fe_pipeline.py step13-audit`.

## 1. What determines usable coverage

Model 1's price data run from **2012-10-01 to 2026-01-22**. Its test years are 2016–2025, with 2023 reported separately because 80% of its stock-days were flat (Model 1 findings report, 6 Oct 2026). News is needed from about September 2012, for the 7-day windows, to January 2026. News before then cannot enter any feature row.

Year is assigned from the best evidence: page publication date where an article was fetched, otherwise the FE listing date, legacy URL date or URL-epoch estimate. **Wayback capture year is never used as publication year.** The CDX summary by capture year is reported separately and labelled.

## 2. Sources and URL generations

| Source | Years | Access | Business sections | Notes |
|---|---|---|---|---|
| `today.thefinancialexpress.com.bd` print edition | 2012– | **Live**, `/archive/YYYY-MM-DD` plus dated section listings | **2014–** (none in 2012–2013 listings) | 2012–2016 URLs are slug-only (no epoch), so years come from listings |
| `thefinancialexpress-bd.com` legacy, gen. 1 `more.php?news_id=` | 2007–Sep 2012 | Wayback only (domain redirects to homepage) | yes | Page ribbon gives the edition date (7/7 = URL date) |
| legacy gen. 2 `index.php?ref=<base64>` | Sep 2012 – ~Oct 2013 | Wayback only | yes | Same `news_id` space as gen. 1; `Published :` line, ribbon fallback (5/5 agree) |
| legacy gen. 3 `/YYYY/MM/DD/<id>` | Nov 2013 – 2016 | Wayback only | yes | `#news_publish_time` |
| `thefinancialexpress.com.bd` online edition | Next.js era | Live | yes | JSON-LD datetime (UTC → Dhaka). CDX for this host is not yet queried |

The two older legacy generations were invisible to the previous pipeline: they were classified as non-articles. They were found and fixed in this step (`legacy_php_*`, `legacy_ref_*` families), which turned 2012 from "no evidence" into the best-covered training year.

## 3. Year-by-year gate (from `yearly_coverage_audit.csv`)

Gate rules: the live archive returns articles on ≥ 75% of sampled days **and** stock-corporate or trade-market sections exist **and** listing recall against CDX is ≥ 0.80 where measurable. Otherwise, ≥ 3,000 legacy Wayback article keys with an edition date.

| Year | Gate | Basis |
|---|---|---|
| 2012 | **PASS (legacy Wayback only)** | 4,048 legacy articles. The today-host archive has no business sections. Monthly: Jul 246, Aug 180, Sep 446, Oct 313, Nov 243, Dec 350 |
| 2013 | **FAIL (provisional)** | Jan–Apr good (343–703 per month). **May–Oct 2013 thin (8–125 per month).** Nov 683. CDX for capture months after 2013-05 not yet queried. Today-host archive has no business sections |
| 2014–2016 | PASS (recall unmeasured) | Live archive with business sections on every sampled day (except 2015-02-22, plausibly a non-publication day). No Wayback data for the today host before 2017, so recall cannot be measured |
| 2017–2020, 2022, 2024–2026 | PASS | Listing recall vs CDX 0.88–1.00 |
| 2021, 2023 | PASS with limitation | Recall 0.66 / 0.74. Misses are special and anniversary issues and `trade-commodities`; only 3 business-section misses in total. `trade-commodities` is now always queried |

Failed requests: 0 outstanding. The two CDX months that returned HTTP 503 (2012-03, 2012-10) were retried and succeeded (3,623 and 1,431 rows). **No failed query was counted as zero coverage.**

## 4. Decision

1. **Test window, unchanged: 2016–2025** (2023 reported separately, as in Model 1). Every test year passes the coverage gate, so **no shortening of the evaluation window is required**, and Model 1 and Model 2 keep identical folds.
2. **Training-period news coverage before 2014 is uneven.** 2012-10 → 2013-04 and 2013-11 → 2013-12 are covered from Wayback. **May–October 2013 is currently thin.** This is a known coverage bias: in those months, `has_news = 0` reflects archive gaps, not quiet news days.
3. Recommended handling, which is **the researcher's decision**, because it touches the common window and so Model 1:
   - **Primary (recommended):** keep the approved windows. Report news coverage per training year, and run a sensitivity check where both Model 1 and Model 2 train from 2014-01-01. Under that option Model 1 must be re-run on the same window. I have not changed Model 1.
   - **Alternative:** if the supervisor prefers a single clean window, start training for **both** models at 2014-01-01. The test years are unaffected.
4. Re-evaluate 2013 once the CDX months 2013-06 → 2013-12 finish (`fe_pipeline.py cdx`, then `fe_pipeline.py step13-audit`). If those months stay thin, 2013 remains FAIL and decision 3 applies.

## 5. Limitations

- Live discovery has been run on a **66-day sample**, not every day. Full discovery (`discover --mode full --confirm-full`, about 5,000 days) is needed for Step 16, as is CDX completion for all targets.
- For 2012–2016 slug-only URLs, generic headlines collide (Step 14 defect 7). Detection needs a listing date, so CDX-only slug URLs without one cannot be checked.
- In the supplementary pilot, 1 of 8 legacy Wayback captures contained no article body. Collection should try alternative captures of the same URL (planned for Step 16).
- Wayback coverage of the legacy domain is a **sample of what was archived**, not of what was published (about 250–700 articles per month against about 60 per day in print). 2012–2013 news features will be sparser than 2014+ by construction. This must be stated in the thesis.
