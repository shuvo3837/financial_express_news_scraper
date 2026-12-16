# Final Model 2 completion report: Financial Express news pipeline (Steps 11–20)

Status as of 2026-12-15 (Bangladesh time, UTC+6). Authority: `DSE_Refined_Final_Plan_v3`.
Every number here comes from an output file on disk; the file is named next to it.
Live per-step status: `reports/MASTER_PROGRESS_TRACKER.md`.

## A. Status summary

| Step | Status | Evidence |
|---|---|---|
| 11 Dictionary (18 stocks; BEXIMCO = Diversified) | **Completed** (real precision pending human labels) | `reports/step11/` (51/51 test cases) |
| 12 URL / date / provenance validation | **Completed** | `reports/step12/` (20 URLs live; 11/11 dates correct) |
| 13 CDX inventory and coverage | **Completed with limitations** | `reports/step13/` (CDX job still running for later capture months) |
| 13b Live archive discovery | **Completed with limitations** (66-day stratified sample) | `reports/step13/live_archive_discovery*.{csv,md}` |
| 14 Pilot | **Completed** | `data/processed/pilot_articles.csv`, `reports/step14/` |
| 15 Annotation and kappa | **Pending external human action** | blind files in `data/annotations/` (see §C) |
| 16 Full collection | **In progress / not complete** | resumable jobs; see §D |
| 17 Sentiment and daily features | **Blocked** (Step 15 labels, Step 16 corpus) | code tested: `aggregate.py` |
| 18 Merge and leakage audit | **Blocked** (Model 1 panel export, Step 17) | code tested: `timing.py`, `leakage.py` |
| 19 Model 2 training | **Blocked** (Step 18; ML stack not installed) | none |
| 20 LSTM and final comparison | **Blocked** (Step 19) | none |

No step is reported as complete without its output on disk. No labels, kappa, article
records, dates or coverage statistics were invented.

## B. Steps 13–14: what the evidence shows

**Coverage (Step 13, `reports/step13/yearly_coverage_audit.csv`).** The audit uses page publication dates or
edition evidence, never Wayback capture years. Results:
- 2012: PASS via legacy-domain Wayback.
- 2013: **FAIL (provisional)**. May–October 2013 is thin, with 8–125 legacy article keys per month.
- 2014–2016: PASS (listing recall not measurable).
- 2017–2020, 2022 and 2024–2025: PASS.
- 2021 and 2023: PASS with limitation (listing recall against CDX 66% and 74%).

The **test window 2016–2025 is unaffected**. How to treat pre-2014 training data is a researcher decision
(`reports/step13/coverage_decision.md` §4). HTTP 503s were retried and never counted as zero coverage.

**Pilot (Step 14, `reports/step14/pilot_quality_report.md`).**
- 141 URLs, 141 fetched. The final extraction round gave 125 ok, 14 partial (non-article pages) and 0 failed.
- After dedup, 110 unique articles are included (2012–2026).
- Headline, body start and body end were found verbatim in the raw HTML for 139/139 rows.
- Leakage checks: 5/5 pass.
- 12 extractor, parser and tagger defects were found and fixed (with regression tests).

## C. Step 15: pending human action

Prepared:
- Guidelines (`data/annotations/ANNOTATION_GUIDELINES.md`).
- Blind annotation files, with no model labels visible.
- Kappa and P/R/F1 code (`fe_pipeline.py annotate-eval`, tested on synthetic inputs only).

Needed from people: two independent annotators complete the tagging and sentiment files, followed by
adjudication. Until then **no kappa is reported**, and the sentiment model cannot be selected
(targets: κ ≥ 0.70 for company tags and relevance, κ ≥ 0.60 for sentiment).

## D. Step 16: collection status

- Live listing discovery covers the 66 sampled days so far (4,709 listed URLs; 0 failed days).
- The bounded annotation batch (3,146 articles from those days) is being collected.
- Full discovery (about 4,900 days) and full collection have **not** been run in this session. Both are resumable
  and checkpointed in `data/interim/checkpoints/fe_registry.sqlite`.
- Added this session: an alternate-capture retry for empty or failed Wayback captures (`refetch-alt`; 3 tests).
  The previous capture and its raw file are kept.

## E. Blockers for Steps 17–20

1. Human sentiment and relevance labels (Step 15).
2. The full corpus (Step 16).
3. **The Model 1 feature panel is not on disk.** The Model 1 notebooks compute it in memory. The Model 1
   notebook must export it; it will not be re-implemented here, and Model 1 is not modified.
4. scikit-learn, xgboost, shap and torch are not installed in this environment.
5. The Model 1 notebook sets `TEST_YEARS = 2016–2022`, but the findings report uses 2016–2025. The
   researcher must confirm which applies before Step 19.
6. The market close time used for the cutoff (14:30 Asia/Dhaka, `config/settings.json` → `timing`) must be
   confirmed by the researcher.

## F. Exact next commands

```
# 1. after the annotation batch finishes
.venv/Scripts/python.exe fe_pipeline.py process --where "u.listing_date IS NOT NULL AND (u.priority<=2 OR (length(u.slug) % 5)=0)" --out data/interim/financial_express/annotation_batch_articles.csv
.venv/Scripts/python.exe fe_pipeline.py annotate-sample --input <deduplicated, finalized batch CSV>
# 2. full discovery (resumable; polite rate)
.venv/Scripts/python.exe fe_pipeline.py discover --mode full --start 2012-09-01 --end 2026-01-31 --confirm-full
# 3. full collection (resumable)
.venv/Scripts/python.exe fe_pipeline.py collect --full --confirm-full
# 4. when the CDX job finishes
.venv/Scripts/python.exe fe_pipeline.py step13-audit --articles data/interim/pilot/pilot_r3_articles.csv data/interim/pilot/pilot_r2_ref_articles.csv
```

## G0. Data locations
See `reports/MASTER_PROGRESS_TRACKER.md` → "Data locations". The final dataset (`data/processed/model2_dataset.csv`) does not exist yet.

## G. Use and policy notes

- The FE robots.txt declares `ai-train=no`, and its terms allow personal, non-commercial use.
  Therefore: do not redistribute the article corpus, and do not fine-tune models on FE text.
  Off-the-shelf model inference for research is used only after the researcher accepts this.
- Suggested `.gitignore` entries: `data/raw/html/`, `data/processed/`, `*.sqlite`, `.venv/`.
