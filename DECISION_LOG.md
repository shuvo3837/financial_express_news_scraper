# Decision log

Technical and research decisions for the Financial Express (FE) news dataset, newest last. Each entry states the decision, why it was made, the evidence, and what it affects. Dates are Asia/Dhaka (UTC+6). Decisions made before 2026-12-16 are recorded in `reports/phase0/project_audit_report.md`, `reports/step11/`–`reports/step14/` and `reports/MASTER_PROGRESS_TRACKER.md`. They are summarised in D-00, not repeated.

---

### D-00 · Earlier decisions carried forward (2026-12-15 session)
- The retired scrapers (`financial_express_scraper_v8/v9_*.py`) and their outputs (`data/processed/financial_express_v*.csv`) are kept **read-only** as historical experiments. They are not a usable corpus: fixed window, off-universe taxonomy and no publication time (`reports/phase0/project_audit_report.md` §1).
- `src/fe_news/` plus `fe_pipeline.py` is the single maintained pipeline. All state lives in the SQLite registry `data/interim/checkpoints/fe_registry.sqlite`, and raw HTML is never overwritten.
- Publication year comes from page evidence (page date, listing date, legacy URL date). **Wayback capture time is never a publication date.**
- An HTTP 503 or other failed request is recorded and retried. It is never counted as zero coverage.

### D-01 · Research universe changed from 18 to 12 stocks (2026-12-16)
- **Decision:** the approved universe is BRACBANK, CITYBANK, PRIMEBANK (Banking); SQURPHARMA, RENATA, ACI (Pharmaceuticals); JAMUNAOIL, PADMAOIL, TITASGAS (Fuel & Power); and AFTABAUTO, BDWELDING, BSRMSTEEL (Engineering). EXIMBANK, BEXIMCO, SUMITPOWER, GPHISPAT, GP and ROBI are excluded.
- **Why:** this is the project owner's instruction (master prompt). The price folder `C:/projects/DSE_Project/DSE_Selected_18_Stocks/selected_stocks/` already contains exactly these 12 files (checked 2026-12-16).
- **How:** `config/company_aliases.json` v`universe12-2.0` adds `universe` and `excluded_tickers`. Excluded companies became `non_panel_entities` (`EXCLUDED_*`), so they are recorded but never tagged. The Telecommunication sector was removed, because no universe stock belongs to it. The old dictionary is archived in `config/archive_18stock_20261215/`. The tagger refuses to load unless the panel equals the universe.
- **Affects:** tagging, relevance, annotation strata, features and tests. 51/51 dictionary regression cases pass. Expectations for 4 cases that referred to excluded tickers were updated, with the original values kept in `*_18stock` fields.

### D-02 · Peer (non-universe) companies give sector-level evidence only (2026-12-16)
- **Decision:** a non-universe company with a known sector (EXIM Bank → Banking; Beximco Pharma, ACI Formulations → Pharmaceuticals; Summit Power → Fuel & Power; GPH Ispat, BSRM Ltd → Engineering) yields a sector tag (rule `non_panel_peer_company`, medium confidence). It must appear in the headline or at least twice in the text. It **never** yields a stock tag.
- **Why:** news about a peer bank is banking-sector news. Without this rule, removing EXIMBANK from the universe would have silently removed its articles from the Banking sector signal (fixture A02).

### D-03 · Market-wide and macro news are not copied to stocks (2026-12-16)
- **Decision:** three separate levels are kept: stock (company tag), sector (sector tag) and market (`market_wide`), plus a macro flag. Daily stock features count only articles tagged with that ticker. Market and macro sentiment are delivered in `daily_market_sentiment.csv` for Model 2 to join on date.
- **Why:** this is the master prompt rule. Copying every market article to all 12 stocks would inflate stock-level volume and mix signals.

### D-04 · Progressive full-scale crawl in bit-reversal month order (2026-12-16)
- **Decision:** the full crawl (`fe_pipeline.py crawl`) processes **complete calendar months** in van der Corput (bit-reversal) order over 2012-01 → 2026-12. Three workers split the months. A day is marked `complete` in table `crawl_days` only when discovery succeeded and every selected article was fetched, or definitively failed with HTTP 404/410.
- **Why:** measured cost. An article page takes about 1.4 s and an archive page about 3 s server-side. Business-section selection yields about 8–45 articles per day, about 110k+ pages in total. That is several days of polite crawling, which cannot finish in one working session. If crawling stops early, a chronological order would leave 2012 only. Bit-reversal order leaves k complete months spread evenly over all years. Within-month contiguity keeps daily features meaningful.
- **Consequence:** until the crawl finishes, the dataset covers a known, documented subset of months. Days not crawled are `not_crawled`, never "no news".

### D-05 · Article selection for collection (2026-12-16)
- **Decision:** collect **every** article listed in `stock-corporate` and `trade-market`. In other sections (first page, last page, editorial, politics-policies, trade-commodities, …), collect only articles whose URL slug, which is the headline, names a universe company or carries market, sector or macro vocabulary (prefilter tier 1–2). Exclude `sports` and `world`.
- **Why:** the 66-day sample shows about 73 articles per day across all sections, but company and market news concentrates in the two business sections (9.4 and 8.6 per day). The slug prefilter is recall-oriented and is not a deletion rule: unselected URLs stay in the inventory and can be fetched later.
- **Limitation:** an economically relevant article with an uninformative headline in a non-business section can be missed. This is measured by the annotation recall check, which samples untagged articles.

### D-06 · Crawl politeness (2026-12-16)
- robots.txt (fetched 2026-12-16): `User-agent: * Allow: /`, no Crawl-delay, `Content-Signal: search=yes, ai-train=no, use=reference`.
- Per-worker delay is 1.0–2.0 s plus server latency, with 3 workers. That is at most about 1 request per second in aggregate. The client retries 429/5xx responses with exponential back-off. The User-Agent is honest and identifies an academic crawler.
- **ai-train=no:** no model is trained or fine-tuned on FE text. Sentiment uses an existing lexicon and pre-trained FinBERT **inference** only. Model 2 later consumes numeric daily aggregates, not text. The article text is not redistributed.

### D-07 · Trading calendar outside the verified price range (2026-12-16)
- **Decision:** trading days are the dates present in the 12 Model 1 price files. Only the `Date` column is read: no prices enter this project. These cover 2012-10-01 → 2026-01-22. Outside that range, Sunday–Thursday days are added and flagged `calendar_verified=False`, because holidays there are unknown.
- **Why:** news must be aligned for 2012-01 → 2026-12. No official DSE holiday list is available offline.

### D-08 · Sentiment: two candidate methods, chosen on validation (2026-12-16)
- **Decision:** both the Loughran–McDonald finance lexicon (transparent baseline) and FinBERT (`ProsusAI/finbert`, local CPU inference) are implemented. The method with the better macro-F1 against the reviewed annotation sample becomes `sentiment_label`/`sentiment_score`. Thresholds were fixed before validation.
- **Why:** the master prompt requires that no sentiment model be called accurate without validation.

### D-09 · Annotation without human annotators (2026-12-16)
- **Decision:** no human annotator is available in this working session. The annotation sample is labelled by **two independent AI annotation passes (Claude)** that follow `docs/ANNOTATION_GUIDELINE.md`, are blind to model outputs and are adjudicated by a third AI pass. Agreement between the two AI passes is reported as AI–AI agreement. **Human inter-annotator agreement is reported as NOT MEASURED.** The file keeps empty human columns for later completion.
- **Why:** honesty requirement. The master prompt says to report clearly when independent human agreement cannot be measured.

### D-10 · Tagger v2.1: primary-company rule and sector precision filter (2026-12-16)
- **Decision:** a universe company is put in `company_tags` (and therefore `tickers`) only when it is a primary subject. That means one of:
  - it appears in the headline;
  - it is mentioned at least twice;
  - it opens a paragraph;
  - it is followed by a reporting verb ("City Bank has declared…").

  Single passing mentions, for example a name in a turnover list or a round-up, go to `company_mentions_secondary` and are not tagged. Sector tags from weak rules are dropped:
  - `generic_two_signal_with_business_context`;
  - `single_strong_term_body`;
  - `strong_plus_generic` with fewer than 3 generic hits;
  - any non-company, non-headline sector signal inside a market round-up.

  The dropped rule is kept in the evidence as `would_be_rule`. The "Titas" alias is vetoed before "gas field(s)". The ambiguous `gas_utility` context loses generic words.
- **Why:** on the 171-article annotation sample, tagger v2.0 had company precision 0.468 (recall 0.935) and sector precision 0.327 (recall 0.931). Most false positives were passing mentions in DSE round-ups. After v2.1, the same sample gives company P 0.750 / R 0.774 / F1 0.762 and sector P 0.667 / R 0.759 / F1 0.710.
- **Caveat:** these v2.1 numbers are measured on the sample that was used to design the rules (a **development set**), so they are optimistic. Unbiased numbers come from a separate held-out sample. See `reports/CLASSIFICATION_FINDINGS.md`.
- **Trade-off accepted:** recall drops by about 0.15 to gain about 0.3 precision. For daily stock features, a false link (another company's news counted as this stock's) is more harmful than a missed passing mention.

### D-11 · Sentiment method selected: FinBERT (2026-12-16)
- **Decision:** `config/settings.json` sets `sentiment.selected_method = "finbert"`. `sentiment_label`/`sentiment_score` come from FinBERT inference: headline weighted ×2 plus up to 8 sentences; score = p(pos) − p(neg). The LM lexicon output stays alongside as `sentiment_lm_*`.
- **Why:** against AI-adjudicated labels (171 articles, 3 classes, mixed→neutral):

  | Method | Macro-F1 | Accuracy |
  |---|---|---|
  | FinBERT | 0.636 | 0.661 |
  | LM | 0.488 | 0.497 |
  | Majority baseline | 0.212 | — |

  The labels are AI-produced, not human. The numbers are evidence for the relative ranking, not a certified accuracy.

### D-12 · FinBERT only for relevant or uncertain articles (2026-12-16)
- **Decision:** the build runs the LM lexicon on every final article. FinBERT, the selected method, runs only where `financial_relevance ∈ {relevant, uncertain}` (`settings.sentiment.finbert_scope`). Irrelevant articles carry `sentiment_lm_*` but an **empty** `sentiment_label`/`score`/`method`.
- **Why:**
  - Daily features use only `relevant` articles (`docs/NEWS_FEATURE_ENGINEERING.md` §3).
  - About 65 % of collected articles are irrelevant: 2,687 of 4,127 in the first build.
  - CPU FinBERT costs about 1.6 s per article. Scoring irrelevant articles would add about 1.2 h now and tens of hours after the full crawl, with no effect on any feature.
- **Reversible:** set `finbert_scope` to all three classes. The cache re-scores only the missing articles.

### D-13 · Live business-section start corrected to 2013-11-01 (2026-12-16)
- The previous session's finding was "no business sections on the today host before 2014". The evidence now shows:
  - every crawled day from 2013-11-01 has `stock-corporate` and `trade-market` listings (4–15 links);
  - the sampled day 2013-10-17 and all earlier sampled days have none;
  - the four 2012-01 "stock-corporate" listings contain weekend feature pages.
- **Consequence:** `build.LIVE_BUSINESS_SECTIONS_FROM = 2013-11-01`. Days fed by earlier source dates are at best `partial` coverage, because their business news comes from Wayback captures only.

---

## Approved Model 2 methodology (researcher decision, 16 December 2026)

Source: "Research Methodology Update — Model 2", approved 2026-12-16. The entries below record approved decisions. Earlier entries are kept unchanged for the record; where an earlier entry is superseded, this is stated here.

### D-14 · Primary Model 2 training period starts 2014-01-01 (APPROVED)
- **Decision:** the primary Model 2 training dataset begins on or after **2014-01-01**. It ends at the last date common to the market data and the validated news data. The market data end on **2026-01-22**, so later news stays in the news archive only and is not part of the benchmark dataset.
- **2012–2013:** kept in the standalone news archive but excluded from primary training.
  - **2013:** a partial historical archive (Wayback-limited until October, live from 2013-11-01). It may be used only for clearly labelled exploratory or robustness analysis.
  - **2012:** a sampled business-news archive, kept for historical reference only.
  - Neither year is described as complete coverage.
- **Implementation:** `config/settings.json` → `model2.primary_start`. Every daily feature row carries `primary_period` (True if the date is ≥ 2014-01-01 and on the verified calendar, which ends 2026-01-22).
- **Rationale:** the archive feasibility gate (`reports/ARCHIVE_FEASIBILITY_REPORT.md`) classes 2014–2026 as VERIFIED COVERAGE, 2013 as PARTIAL and 2012 as LIMITED. A primary sample with uniform source coverage avoids a structural break in news volume.
- **Model 1 comparison:** Model 1 is frozen. The comparison uses Model 1's exact common eligible dates, frozen target definition and walk-forward folds (`docs/MODEL_2_METHODOLOGY.md`). This resolves the open question in D-07 and `ARCHIVE_FEASIBILITY_REPORT.md` §4.

### D-15 · Prediction information cutoff 14:30 Asia/Dhaka (APPROVED)
- **Decision:** the cutoff for trading session T is **14:30 Asia/Dhaka**. All timestamps are normalised to Asia/Dhaka.
- **Rules** (`fe_news.timing.feature_day`):
  - Published ≤ 14:30 on session T, with a reliable timestamp → session T.
  - Published after 14:30 → the next trading session.
  - Published on a weekend or market holiday → the next trading session.
  - **Date-only** publication (no reliable time) → never assumed available before 14:30, so it goes to the first trading session **after** the publication date. This was already the primary rule; it is now approved. The same-day variant remains a labelled sensitivity column only.
  - Missing or unreliable publication date → excluded from features and kept in the review dataset (D-17).
  - Archive capture timestamps are never used as publication timestamps.
- Every article now carries `timestamp_status`, `calendar_status` and `alignment_reason`, alongside `publication_date`, `publication_timestamp` (Asia/Dhaka), `publication_timestamp_utc`, `date_raw` and `feature_day_primary` (the assigned session).
- Settings note: `timing.prediction_cutoff_confirmed`. This replaces the "must be confirmed by the researcher" caveat in `_market_close_note`.

### D-16 · Unverified calendar dates are UNRESOLVED (supersedes the extension in D-07)
- **Decision:** the earlier rule (D-07) added invented Sunday–Thursday sessions outside the price calendar, flagged `calendar_verified=False`. That rule is **disabled** (`timing.calendar_extension.enabled = false`; the setting is kept for the record).
- The trading calendar is now the verified DSE sessions in the Model 1 price files: **2012-10-01 → 2026-01-22**. Weekdays missing from the price files are treated as non-trading days (holidays or closures).
- An article whose session cannot be determined from the verified calendar gets **no session**, with `calendar_status = unresolved`. That covers publication before 2012-10-01, or no verified session after the publication time. It does not feed features. Daily feature files contain verified trading days only.
- **Still pending:** an authoritative DSE holiday calendar for dates outside the price calendar (`REMAINING_TASKS.md`).

### D-17 · Unreliable publication dates go to the review dataset
- An otherwise valid article whose publication date is missing (`no_page_publication_date`) or contradicts the FE edition listing (`listing_vs_page_date_conflict`, mostly slug collisions) is now written to `data/clean/review_news.csv`. It carries `review_reason = date_unreliable:…` and `in_final = False`. It is excluded from final and from all features.
- Before this change, such articles were in `rejected_news.csv`. Articles whose extraction was partial (not an article) remain rejected.

### D-18 · Automated feature-level leakage audit; the build fails on violation
- `fe_news.leakage.audit_features` runs inside `build-dataset` and writes `data/processed/leakage_audit.csv`. For every daily stock, sector and market row it checks:
  1. every contributing timed article was published ≤ 14:30 on its session;
  2. every date-only article's session is after its publication date;
  3. every session is a verified trading day;
  4. `news_volume` equals an independent recount of articles assigned to that session (reproducibility);
  5. `recency_window_volume` equals a recount over the 7 sessions ending at T, so no future session contributes.
- Any FAIL stops the build. Tests in `tests/test_leakage.py` and `tests/test_timing.py` cover:
  - after-cutoff articles, including ±1 s around 14:30 in Dhaka and UTC input;
  - weekends and holidays;
  - missing timestamps and missing dates;
  - dates before and after the verified calendar;
  - injected leaks (an after-cutoff article in a session, a future count in a recency window).

### D-19 · No news–market merge in this project until the corrected rebuild is verified
- Restated from the approved methodology. News is aggregated independently (daily stock, sector and market) and joined to market data in Model 2 only:
  - stock rows on `trading_date + ticker`;
  - sector rows on date + sector;
  - market rows on date.

  Article rows are never merged directly with market rows.

### D-20 · NaN window counts on not-crawled sessions (added 2026-12-16, late evening)
- **Finding:** the first corrected rebuild (build 5) failed the D-18 recency checks: 371 stock, 568 sector and 221 market rows, for example `2013-01-02/Banking: 0 != 17`.
  - No future article was involved. All cutoff, calendar, date-only and volume checks passed.
  - The cause was a definitional mismatch. `features.py` sets `recency_window_volume` to **NaN** on a `not_crawled` session with no observed news, because the true window total is unknown. The audit read NaN as 0 and compared it with a recount of the past window.
- **Decision:** features keep the NaN; an unknown value is not reported as a count (consistent with D-13 and the coverage rules). The audit now:
  - accepts NaN in `recency_window_volume` and `news_volume` **only** on `not_crawled` rows;
  - fails NaN on any `complete` or `partial` row;
  - still requires every non-NaN value to equal the recount over the 7 sessions ending at T.

  A regression test was added (`tests/test_leakage.py::TestFeatureAuditNaN`).
- **Result:** rebuild 6 (`--skip-process`, the same extraction snapshot as build 5) passes all 12 audit checks (`data/processed/leakage_audit.csv`).

### D-21 · Gate B: frozen 15-feature news set and the Model 2 export (2026-12-18)
- **Context:** DSE Research Plan v4 §4.3 targets about 20 or fewer engineered daily news features, frozen before the final Model 2 evaluation (P7 / Gate B). The pipeline produces about 40 candidates: 11 stock, 11 sector, 11 market, plus 7 financial and macro.
- **Decision:** freeze 15 features, the same 5 at each of the plan's three levels (company / sector / market):
  - `news_volume` and `has_news`: the plan's article count and has-news indicator;
  - `avg_sentiment`: mean sentiment;
  - `recency_weighted_sentiment` and `recency_window_volume`: recency/decay and the 7-session aggregate.
- **Dropped:** `positive_count`, `negative_count`, `neutral_count`, `net_sentiment`, `pos_neg_balance`, `sentiment_intensity`, the financial and macro market variants, and article type.
  - They are redundant with the kept set, or undefined on most rows (`pos_neg_balance`).
  - Article type had validation accuracy 0.52.
  - All stay in `data/processed/` for robustness checks only.
- **Chosen before evaluation:** this set was chosen before any Model 2 result exists, from the plan's feature list, not by looking at predictive performance.
- **Export:** `fe_pipeline.py export-model2` writes `data/model2/fe_news_features_model2.csv` and a manifest.
  - It refuses to run unless the leakage audit is all PASS.
  - It covers the primary period only, with one row per (session, ticker).
  - Rows with no news on crawled sessions are filled with 0 for counts and sentiment. This is a constant, not fitted, with `has_news` = 0. Uncrawled sessions stay NaN, with `news_features_available` = 0.
  - Nothing from the price data is read (D-19).

### D-22 · Parallel extraction in build-dataset (2026-12-18)
- `process()` now uses an ordered process pool (`imap`, cpu_count − 2 workers) instead of one core.
- On a 400-page sample, the serial and parallel outputs were checked byte-for-byte **identical**. Only the wall-clock time changes: about 550 → about 1,700 pages per minute.

### D-23 · Plan v4 reconciliation: what is and is not met (2026-12-18)
- **Cutoff:** plan §4.4 says "end-of-day". The approved methodology (D-15) fixes it at 14:30 Asia/Dhaka, the DSE close. This is a clarification, not a change.
- **P6 (human annotation) is NOT met.** All labels are AI. The human round is prepared: blank sheets, `annotation-merge --pass1/--pass2/--human-names`, and `docs/HUMAN_ANNOTATION_ROUND.md`. Until it is done, every sentiment figure must be reported as "validated against AI labels only".
- **Other gates:** P3, P4/Gate A, P5 and P8 are met once the final rebuild passes the audit. Gate B is met by D-21.

### D-24 · Faster FinBERT scoring with unchanged scores (2026-12-18)
- **Finding:** on the full collection, 36,947 articles are in the FinBERT scope. At the build's rate (about 55 articles per minute) that is about 11 hours.
  - Splitting the work into more processes did not help on this 15 W laptop CPU: 1×10 threads gave 55/min, 4×3 gave 48, 6×2 gave 42.
  - The waste was padding. Each batch of 32 sentences was padded to its longest, while typical sentences are far shorter.
- **Changes:**
  1. `FinBert.probs` batches sentences sorted by token length, then restores the original order. Padded positions are masked, so the probabilities are the same. On 60 articles, labels and 4-decimal scores were **identical** (0 rows differ, maximum score difference 0.0), and the step ran 1.73× faster.
  2. One FinBERT instance per process (`sentiment_run._finbert`), instead of reloading the model on every `score_frame` call.
  3. `fe_pipeline.py score-sentiment` (`sentiment_parallel.py`) fills the cache by appending to shard files. The old path rewrote the whole cache every 200 articles. It is resumable.
- **Unchanged:** the model, inputs, scope (D-12), thresholds and labels. This is a throughput fix, not a methodology change. Measured rate: about 130–150 articles per minute.


### D-25 · Final rebuild verified; Model 2 news file released (2026-12-18)
- **Build:** the final build of 2026-12-18 21:08 (`build_dataset_20261218T204150_manifest.json`) used the complete 2014-01-01 → 2026-01-31 live crawl.
  - Clean: 118,182 final, 6,860 rejected, 4,188 in review.
  - Sentiment: 39,623 articles labelled with FinBERT.
  - **Leakage audit: 12 / 12 PASS. Tests: 207 pass.**
- **Export:** `export-model2` wrote `data/model2/fe_news_features_model2.csv` (34,524 rows, SHA-256 `c02bf128b6dbf65e1cb2b8b6fd5e5ae449970c406dc68fc8ec49af02582913ea`).
  - 34,500 complete rows.
  - 24 not_crawled rows, all NaN:
    - 2014-01-01, because its window includes 2013-12-31, which is outside the crawl;
    - 2014-08-20, because 2014-08-19 is incomplete. It is treated as not crawled, conservatively, rather than partial.
- **What is now met:**
  - M1 is met, so the D-19 restriction is lifted: the news–market merge may be done in the Model 2 project.
  - Plan v4 P3, P4, P5 and P8 are met.
- **What is not met:** P6 (human annotation). The validation caveat stays in force.
- **Density:** the share of sessions with news is stock 0.107, sector 0.639, market 0.946. Per Plan v4 §8.1, stock-level claims stay descriptive.
- **Benign anomalies, checked:**
  - 47 articles have their feature day on their publication date. All have a verified page timestamp at or before 14:30 (D-15).
  - 3 articles share a body hash with another article. These are reprints on different dates and are kept.
  - 2 not_crawled stock rows in 2013 have a count. They are outside the primary period and the export does not use them.
