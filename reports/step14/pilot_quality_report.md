# Step 14: 100-article pilot: quality report

**Status: COMPLETED.** The pilot passed its extraction, timestamp, URL and leakage quality gates after two fix-and-rerun cycles. **Tagging precision is not certified here.** The pilot surfaced and fixed obvious tagging defects, but precision and recall must come from the Step 15 human labels.

## 1. Sample

| | |
|---|---|
| URLs selected (`pilot_r1`, seed 20261215) | 141 URLs, 123 distinct article keys |
| Fetched | 141 / 141 (126 live, 15 Wayback `id_`), **0 fetch failures** |
| Extracted records (one per fetched canonical URL) | 139 |
| Unique articles after deduplication | 125 |
| **Included in pilot corpus** | **110** unique articles, publication years 2012–2026 (4–12 per year) |
| Excluded (kept in file, `include_in_corpus=False`) | 29: 14 duplicates of another record, 14 partial non-articles, 4 slug collisions, 4 undated pages (some rows have several reasons) |

Strata: 5 today-host URLs per edition year 2012–2026, 15 legacy-domain articles (both URL generations), 15 articles with a panel-company alias in the slug, 4 online-host articles (only 4 of 8 homepage links were articles), and 15 article keys fetched under every URL variant (32 URLs) to test variant equivalence. Selection uses edition evidence only: listing date, legacy URL date or URL epoch. **Capture year is never used.**

Layouts covered: `today_section` 88, `today_print` 7, `legacy_php` 7, `legacy_bd` 4, `online_next` 4 (included records).

## 2. Defects found and fixed

| # | Defect | Found by | Fix | Verified |
|---|---|---|---|---|
| 1 | Legacy PHP pages (`more.php?news_id=`, 2007–2013) were classified as non-articles, so 2012–2013 legacy coverage was undercounted | Step 13 URL-shape audit | `urls.py`: `legacy_php_article` / `legacy_php_print` families; registry re-linked (`reparse-urls`) | Tests; 26,401 sightings re-linked |
| 2 | Those pages failed extraction (generic layout) | Round 1: 11/11 failed | New `legacy_php` layout. The date is the page's edition ribbon ("Dhaka, Wednesday April 11 2012"); it matched the URL date on 7/7 pages, with captures 1–150 days later | Round 2: 7 ok; 4 anniversary-issue pages have no ribbon, so date missing (not guessed) |
| 3 | cp1252/ISO-8859-1 pages decoded as UTF-8 (Communiqu�) | Round 2 | `collect.decode_html` | Test |
| 4 | Byline heuristic took a sentence fragment as the author | Round 2 | Title-case byline check | Test |
| 5 | `12:00:00` (12-hour-clock midnight) read as a real noon time | Trial run | Treated as placeholder, so date-only, previous-day rule (conservative) | Test |
| 6 | Special-issue landing pages treated as articles | Trial run | Two-segment `special-issues/<issue>` is a listing; 113 removed from the article index | Test |
| 7 | **Generic slug-only URLs collide** (2012–2016): `/sports/sports-digest` listed on 2012-03-18 serves a 2008 page; `prayer-timings` serves 2017 | Round 2: listing vs page date | `date_conflict` flag when listing and page dates differ by more than 1 day; such rows are excluded | 4 rows excluded |
| 8 | Escaped quotes (`\'`) in legacy body text | AI-assisted review | `_paragraphs` unescape | Test |
| 9 | "e-GP" (e-procurement) tagged GP | AI-assisted review | GP alias veto `\be-` | Test, real page |
| 10 | Foreign wire stories (AFP etc.) got sector tags | AI-assisted review | Foreign-wire dateline veto (domestic BSS/UNB not vetoed) | Test, real page |
| 11 | Domestic IPO story marked irrelevant | AI-assisted review | `capital_market_news` reason | Test, real page |
| 12 | Bare "Beximco" referring back to Beximco Pharmaceuticals tagged BEXIMCO | BEXIMCO check | Coreference guard: bare alias with BXPHARMA present means untagged and flagged for review | Test; both pilot cases now flagged |

Unit tests went from 107 to 149, all passing. The dictionary regression set is 51/51 (dictionary version `step11-1.1`, extractor `extract-1.2`, relevance `relevance-1.1`).

## 3. Quality results (final round, `pilot_r3`)

| Check | Result |
|---|---|
| Headline present in raw page | 139/139 |
| Body start and end present in raw page | 139/139 (mechanical substring check) |
| Publication date from the page | 135/139. 4 missing = 2011 anniversary-issue pages without a ribbon |
| Publication time | 4/139 (online JSON-LD only). Print and section pages carry a placeholder time, so they are date-only |
| Date source | page byline (section 102, print 18), legacy ribbon 7, legacy publish time 4, JSON-LD 4. **Never capture date or URL epoch** |
| Weekday mismatch | 0 |
| Body length (included) | median 2,032 chars; minimum 185 |
| URL variant equivalence | 14 keys fetched under 2–4 variants (`/print/`, `/public/print/`, `/public/<section>/`, `/<section>/`): **identical body hash and date in every case**. Variants merge at dedup level 2 |
| Canonicalisation | 139 records map to 122 article keys; 0 conflicting dates within a key (excluding slug collisions) |
| Leakage checks (`pilot_leakage_check.csv`) | 5/5 PASS: no timed article after its cutoff, no date-only article used on its own day, no feature day without a page date, all feature days are trading days |
| Later-edit risk | 99 live current versions, 11 Wayback captures 1–155 days after publication. All flagged in `later_edit_risk` |

### URL epoch vs page date (84 articles with both)

Median −1.1 h relative to edition midnight (Dhaka); 76/84 within ±6 h. Outliers: anniversary issues uploaded up to 29.6 h early, and August 2017 uploads up to 20 h into the edition day. **The epoch is upload time.** It is used only as inventory year evidence, never as publication date or time.

## 4. AI-assisted content review

`pilot_manual_qa_ai_assisted.csv` covers 35 randomly drawn articles (seed 7). **The reviewer was Claude, not a human annotator.** This review is not a substitute for Step 15.

- Extraction: 34/35 correct; 1 photo item correctly flagged as partial.
- Tagging: 1 company false positive (fixed), 1 foreign sector false positive (fixed), 1 relevance false negative (fixed). 5 questionable or borderline low-confidence sector tags on essays and macro pieces were **not** changed: rule (e) "generic two-signal" is the main precision risk and needs measuring on human labels. 1 possible market-wide false negative (listed-company tax cut) is definitional.

## 5. Gate decision

- **Pass:** fetching, extraction, dating, URL canonicalisation, variant deduplication and leakage timing on every host and generation, 2012–2026.
- **Not certified:** tagging and relevance precision and recall (Step 15). The bounded annotation batch is being collected from the 66 sampled days.
- **Known limits carried forward:** slug-only (2012–2016) generic headlines can collide; detection relies on the listing date, so CDX-only slug URLs without a listing date cannot be checked this way. Captions and prayer-time pages are excluded as non-articles.

## 6. Files

- `data/processed/pilot_articles.csv`: all 139 records. Columns include article ID, canonical and original URL, host, headline, full text, byline and author, publication date, time and datetime (Dhaka and UTC), `timestamp_interpretation`, archive capture timestamp, `archive_url`, section, HTTP status, extraction status, `extraction_method`, errors, `retrieval_timestamp`, `feature_day_primary`, `feature_day_same_day_sensitivity`, tags, relevance, `include_in_corpus` and `exclusion_reason`.
- `reports/step14/pilot_failed_urls.csv`: 0 fetch failures, plus 29 excluded records with reasons.
- `reports/step14/quality/`: yearly and section tables.
- `reports/step14/pilot_leakage_check.csv`, `reports/step14/pilot_manual_qa_ai_assisted.csv`.
- Rounds: `data/interim/pilot/pilot_r1*` (before fixes), `pilot_r1b*`, `pilot_r2*`, `pilot_r3*` (final), each with an extraction log, dedup map and review file.

## 7. Reproduce

```
.venv/Scripts/python.exe fe_pipeline.py pilot-select --online-homepage
.venv/Scripts/python.exe fe_pipeline.py collect --where "u.canonical_url IN (SELECT canonical_url FROM pilot WHERE pilot_round='pilot_r1')" --all-variants --limit 200 --max-priority 9
.venv/Scripts/python.exe fe_pipeline.py process --where "u.canonical_url IN (SELECT canonical_url FROM pilot WHERE pilot_round='pilot_r1')" --out data/interim/pilot/pilot_r3_articles.csv --log data/interim/pilot/pilot_r3_extraction_log.csv
.venv/Scripts/python.exe fe_pipeline.py dedup --input data/interim/pilot/pilot_r3_articles.csv --out data/interim/pilot/pilot_r3_dedup.csv --map data/interim/pilot/pilot_r3_duplicate_map.csv --review data/interim/pilot/pilot_r3_dedup_review.csv
.venv/Scripts/python.exe fe_pipeline.py finalize --input data/interim/pilot/pilot_r3_articles.csv --map data/interim/pilot/pilot_r3_duplicate_map.csv --out data/processed/pilot_articles.csv
```
