# Phase 0: Project audit and repair report (Model 2, Financial Express)

Audit date: 2026-12-15. Reference plan: `DSE_Refined_Final_Plan_v3`.
Full per-file listing (path, bytes, git status, classification, notes, md5): `reports/phase0/file_inventory.csv`, covering 122 pre-existing files.

## 1. What existed before this execution

| Area | Files | Classification | Verdict |
|---|---|---|---|
| Scrapers `scraper.py`, `financial_express_scraper_v8.py`, `v9_1`, `v9_2`, `v9_4.py.bak`, `config.py` (empty) | 6 | obsolete | Superseded; not reproducible against plan v3. `v8` docstring wrongly says "v9.1". |
| `financial_express_scraper_v9_3.py` | 1 | retired (logic reused) | Layout knowledge (print/section selectors) was reused in `src/fe_news/extract.py`; the script itself is unsafe to rerun (see §2). |
| `financial_express_scraper_v9_4.py`, root `stock_keywords.py` | 2 | retired | v9.4 monkey-patches v9.3 and hard-codes an off-panel 18-name list. `stock_keywords.py` was never imported by any scraper. |
| Root probes / audits (`audit_*.py`, `probe_*.py`, `test_archive_*.py`, `test_live_archive_2016.py`, `test_v9_1_*.py`) | 10 | exploratory (superseded) | Useful findings (archive ground truth, `?date=` listings, URL generations) were re-tested in Steps 12–13. |
| `data/processed/` (v9.x outputs, incl. 179-row v9.4.4 validation set and v9.4.5 regression) | 64 | historical experiment | Kept read-only. **Not** a usable corpus: fixed 2014–2022 window, off-panel taxonomy, no time or provenance fields. |
| `data/checkpoint/` | 19 | historical experiment | v9.x checkpoints. Kept. |
| `data/interim/cdx_inventory_2012_2026.csv` | 1 | authoritative input (read-only) | 155,391 rows, **today host only**, capture years 2017–2026. The 2016 batch failed (HTTP 503), 2012–2015 were never queried, and the legacy domain was never queried. Imported read-only; md5 verified unchanged after import (`data/interim/checkpoints/legacy_cdx_md5_before.txt`). |
| `data/interim/archive_2016-01-16_response.html` | 1 | historical evidence | Kept. |
| Logs (`logs/`, `data/audit/`, CDX batch log) | 5 | historical log | Kept. |
| `requirements.txt` | 1 | authoritative (kept) | No new dependencies were needed or added. |

Nothing was deleted, renamed or overwritten. `.venv` is not part of any deliverable.

## 2. Defects found in the previous pipeline (v9.3 / v9.4)

1. **Fixed window 2014-01-01 to 2022-08-31**, against plan v3's 2012→latest collection. MODE=test used only 3 dates.
2. **URLs held in RAM** and saved only at the end, so a crash lost the whole discovery run; no resumability.
3. **Exact-netloc filter** silently dropped `:80`, `http://` and `www.` variants (13,614 of the legacy CDX rows use `:80`).
4. `/public/print/...` URLs were assigned section `"public"`.
5. The date regex only handled "Month D, YYYY", so "Wednesday, 29 January 2014" (print layout) was missed.
6. No `publication_time`, URL epoch or archive capture provenance. Capture year was implicitly treated as coverage year.
7. **Spoofed Chrome User-Agent**: replaced by an honest research UA (`config/settings.json`).
8. **Off-panel taxonomy**: Eastern Bank, Dutch-Bangla, Power Grid, Walton, Singer and bare BSRM were included; EXIMBANK, PRIMEBANK, JAMUNAOIL, AFTABAUTO and BDWELDING were omitted; BEXIMCO was mapped to Beximco Pharmaceuticals.
9. Generic sector words (power, gas, bank) and bare GP/ACI/Robi/Renata/Beximco were matched without context.
10. The CDX inventory was taken as coverage evidence although it contained only one host and only capture years 2017+.

## 3. Repairs (new authoritative code, no new "version" scripts)

- `config/`: one authoritative dictionary set (`company_aliases.json`, `ambiguous_terms.json`, `sector_keywords.json`, `market_keywords.json`, `settings.json`) plus the compatibility loader `config/stock_keywords.py`.
- `src/fe_news/`: modular pipeline (urls, dates, extract, tagging, relevance, httpclient, registry, inventory, discovery, cdx, collect, process, dedup, annotation, sentiment_eval, pilot, reports, step12).
- `fe_pipeline.py`: a single CLI. Every run writes a JSON manifest and log under `data/logs/<stage>/`. Full crawls require `--confirm-full`.
- A resumable SQLite registry (`data/interim/checkpoints/fe_registry.sqlite`) records every URL sighting with its source (live archive, dated section listing, Wayback CDX, legacy CSV), every CDX batch (ok/failed, never "empty on error") and every fetch.
- Raw HTML is gzip-stored under `data/raw/html/`. Existing files are never overwritten; a differing re-fetch gets a new timestamped file.
- Tests: `tests/` (stdlib unittest), run with `fe_pipeline.py test`.

## 4. Policy findings that constrain use of the corpus

- `robots.txt` on the FE hosts allows `*` but declares `Content-Signal: search=yes, ai-train=no, use=reference` and disallows named AI crawlers.
- The FE Terms of Service permit download "for personal and non-commercial use only" and forbid reproduction without prior written approval.
- Consequences:
  - The corpus is for **non-commercial academic analysis only**. Do not redistribute the article text, and do not commit raw HTML or the full-text CSV to the public GitHub remote.
  - Do not use FE text to train or fine-tune language models (`ai-train=no`). Using an off-the-shelf model to *score* sentiment is analysis, not training, but this should be confirmed with the supervisor or ethics process.
  - The crawler identifies itself honestly. It does not set a contact email unless `FE_CONTACT_EMAIL` is set by the user; none was invented.
  - Recommendation: add `data/raw/html/`, `data/processed/`, `data/interim/checkpoints/*.sqlite` to `.gitignore` before any push.
