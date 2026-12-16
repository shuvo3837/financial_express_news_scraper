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
