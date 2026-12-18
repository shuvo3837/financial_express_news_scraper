# Data cleaning report

Build: `fe_pipeline.py build-dataset --end 2026-12-15`, 2026-12-16 (`clean-1.0`, `build-1.0`). Code: `src/fe_news/clean.py` (rules), `dedup.py`, `finalize.py`. Tests: `tests/test_clean.py`, `test_dedup.py`.
This report covers the **current collection snapshot** (4,661 extracted pages). Rules are fixed. Counts will grow as the crawl continues; re-run the build and refresh this table.

## 1. Funnel

| Stage | Records |
|---|---|
| Pages fetched (`fetch_state = done`) and extracted | 4,661 |
| Extraction `ok` / `partial` / `failed` | 4,214 / 446 / 1 |
| → **rejected** (`data/clean/rejected_news.csv`) | **534** |
| → **final** (`data/clean/final_news_2012_2026.csv`) | **4,127** |
| Of the final records, in the review file (`review_news.csv`, `in_final=True`) | 123 |

## 2. Rejection rules (a record can have several reasons)

| Reason | Records | Rule and rationale |
|---|---|---|
| `extraction_partial` | 446 | Extracted body missing or < 120 characters: photo pages, captions, image-only items (404); or no publication date on the page (42). These are not articles. |
| `listing_vs_page_date_conflict` | 154 | The page's own date differs from the FE edition listing that linked it. Typical differences are months or years. **Cause: slug collisions.** On the today host, 2012–2016 URLs carry no id, so recurring generic titles ("Prayer Timings", "DSE News in Brief", "Board meetings", "Daily Market Update") resolve to *another* article with the same slug. The fetched page is not the listed article, so it is rejected. 81 of the 154 come from 2015-10. These listed articles are **lost unless recovered from print URLs** (`REMAINING_TASKS.md` A4). |
| `duplicate_of:<id>` | 45 | Five-level de-duplication: URL variants, print vs section pages, legacy `ref=` vs `more.php`. A merge requires body evidence (shingle Jaccard). Of 4,661 records, 4,572 were unique, 44 canonical with 45 merged. |
| `no_page_publication_date` | 43 | No trustworthy date. The listing date alone is not used as the publication date. |
| `outside_target_period` | 12 | Publication date < 2012-01-01 or > 2026-12-15. These are mostly old legacy pages reached through 2012 links. |
| `body_too_short` | 6 | < 150 characters after cleaning |
| `extraction_failed` | 1 | Unparseable layout |

## 3. Review file (kept in final, flagged)

| Flag | Records | Meaning |
|---|---|---|
| `entity_flag:beximco_pharma_not_panel` | 26 (+3 combined) | Beximco Pharma (a non-universe peer) is mentioned. Its sector counts through the peer rule, and the company is never tagged. |
| `entity_flag:bsrm_ambiguous` | 14 (+2) | Bare "BSRM" without an indication of BSRM Steels: **not** tagged BSRMSTEEL |
| `entity_flag:summit_group_reference` | 13 | Summit group mentioned (SUMITPOWER is excluded) |
| `entity_flag:unresolved_ambiguous:TITASGAS` | 7 | "Titas" without enough gas-utility context: not tagged |
| `entity_flag:square_other_entity` | 6 (+2) | A Square group entity other than Square Pharmaceuticals |
| `unresolved_duplicate_candidate` | 51 (+2) | URL variants with insufficient body evidence to merge. Both records are kept, so a near-duplicate may count twice. |

## 4. Text cleaning (`clean_text`, `clean_headline`)

The cleaning steps are:
- HTML entities are unescaped;
- tag remnants, `\r` and non-breaking spaces are removed;
- share and print widgets, "Read more" and boilerplate lines are removed;
- repeated blank lines are collapsed, and paragraphs are kept separated by one blank line;
- Unicode is NFKC-normalised, with curly quotes made straight;
- escaped apostrophes (`H&M\\'s`) are fixed.

The raw extracted text is preserved, uncleaned, in `data/raw/all_news_raw.csv` (`article_body`) and the raw HTML in `data/raw/html/`.

Final body length in characters:

| Min | 25 % | Median | 75 % | Max |
|---|---|---|---|---|
| 154 | 1,068 | 1,924 | 3,074 | 57,511 |

Very long bodies are multi-item columns ("News in Brief", budget documents).

## 5. Integrity checks on the final file

These checks are verified in `reports/FINAL_DATASET_QUALITY_REPORT.md`:
- no duplicate `article_id`;
- every row has a publication date inside 2012-01-01…2026-12-15;
- `extraction_status = ok`;
- `feature_day_primary` is after the publication date (date-only rows) or after the timestamp (timed rows);
- the source and provenance columns are populated.

## 6. What cleaning does not do

- It does not fix wrong dates. Conflicting records are rejected, never re-dated.
- It does not translate, summarise or rewrite text.
- It does not impute missing articles or days.

## Addendum: final rebuild, 2026-12-18 (D-17, D-25)

The numbers above are from an earlier build and are kept for the record. Final rebuild:

| | |
|---|---|
| Input records | 125,306 |
| Final | 118,182 |
| Rejected | 6,860 |
| Review | 4,188 |

**Reject reasons:**

| Reason | Records |
|---|---|
| Partial extraction | 5,257 |
| No page publication date | 1,183 |
| Extraction failed | 941 |
| Listing vs page date conflict | 564 |
| Duplicate | 352 |
| Body too short | 205 |
| Outside the period | 109 |

**Review:** 2,247 entity flags, 1,603 unresolved duplicate candidates, 74 with both. The 264 date-unreliable records are kept **out of final** (D-17).

**Deduplication:** 349 groups; 352 merged.

Full details are in `reports/FINAL_DATASET_REPORT.md`.
