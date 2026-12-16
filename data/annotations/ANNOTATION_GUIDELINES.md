# Annotation guidelines: Financial Express Model 2 (Step 15)

These guidelines are for **two independent human annotators**. Each annotator fills only their own BLIND file and must not look at the other annotator's file, the master file or the automated tags until both are finished. Adjudication is done afterwards in the `*_master_for_adjudication.csv` files.

Files:
- Tagging: `data/annotations/tagging/tagging_annotator_1_BLIND.csv`, `tagging_annotator_2_BLIND.csv`
- Sentiment: `data/annotations/sentiment/sentiment_annotator_1_BLIND.csv`, `sentiment_annotator_2_BLIND.csv`

Fill only the columns that start with your own `annotator_N_` prefix. Leave every other column untouched. Save as CSV (UTF-8).

---

## Part A: Tagging (about 350 articles)

Read the headline and the full text, then fill four fields.

### A1. `annotator_N_company_tags`
List the panel tickers the article is **substantively about**, separated by `;`. Use exactly these 18 tickers:

`EXIMBANK; BRACBANK; CITYBANK; PRIMEBANK; SQURPHARMA; BEXIMCO; RENATA; ACI; GP; ROBI; TITASGAS; SUMITPOWER; JAMUNAOIL; PADMAOIL; BSRMSTEEL; GPHISPAT; AFTABAUTO; BDWELDING`

Tag a company when the article reports news about it: earnings, dividends, share price moves, regulatory action, management, products, deals or disputes. A company **listed among others** in a market round-up (for example "top gainers were X, Y, Z") also counts as tagged.

Do **not** tag in these cases:
- The name is only an incidental mention, such as a venue ("held at BRAC Bank auditorium"), a sponsor line or a phone-number footer. Note it in `ambiguity_flag` instead.
- It is a different entity with a similar name:

| Text | Panel ticker? |
|---|---|
| Beximco Ltd / Bangladesh Export Import Company / Beximco shares on the DSE | **BEXIMCO** |
| Beximco Pharmaceuticals / Beximco Pharma / BXPHARMA | **No**: not in the panel (may still be the Pharmaceuticals sector) |
| Beximco Group (as a conglomerate, no listed entity named) | No: flag `beximco_group` |
| ACI Ltd / Advanced Chemical Industries / ACI Motors, ACI Logistics | ACI |
| ACI Formulations | No |
| Airports Council International | No |
| BSRM Steels | BSRMSTEEL |
| BSRM Ltd / bare "BSRM" with no indication which | No: flag `bsrm_ambiguous` |
| Summit Power Ltd | SUMITPOWER |
| Summit Power International, Summit Group, Summit Alliance Port | No |
| Prime Bank (the bank) | PRIMEBANK |
| Prime Bank Cricket Club | No |
| Citibank N.A. | No |
| China/India/US Exim Bank, KEXIM | No |
| "Robi" crop season | No |
| Titas gas field / Titas river | No |
| Square Hospitals, Square Textiles, Square Group | No (only Square Pharmaceuticals = SQURPHARMA) |

### A2. `annotator_N_sector_tags`
Sectors the article is about, separated by `;`: `Banking; Pharmaceuticals; Telecommunication; Fuel & Power; Engineering`.

- Tag a sector when the article discusses the sector as a whole **in Bangladesh**. Examples: banking-sector NPLs, pharma exports, gas tariffs, telecom spectrum, steel or engineering industry.
- A tagged panel company does not automatically make a sector tag, unless the article also discusses the sector.
- **BEXIMCO never makes a sector tag** (it is Diversified). A BXPHARMA article can be tagged Pharmaceuticals.
- A generic word alone is not enough ("purchasing power", "tear gas", "river bank", "edible oil").

### A3. `annotator_N_market_wide` (`yes` / `no`)
Write `yes` if the article is about the Bangladesh stock market as a whole: DSE/CSE index moves, turnover, BSEC policy affecting all listed companies, or market-wide investor sentiment. Foreign markets (Wall Street, Asian markets) are `no`.

### A4. `annotator_N_relevance` (`relevant` / `uncertain` / `irrelevant`)
Is the article plausibly informative about **the prices of any of the 18 stocks, their sectors or the DSE market**?
- `relevant`: direct company, sector or market news, or macro news with a clear market channel (policy rate, banking regulation, gas price change).
- `uncertain`: a weak or indirect link.
- `irrelevant`: sports, culture, foreign politics, or a name coincidence.

---

## Part B: Financial sentiment (about 250 articles)

Each row names a `target_entity_type` (company / sector / market / other) and a `target_entity`. Judge the article **from the point of view of that target's investors**, not the general tone.

`annotator_N_sentiment`, exactly one of:
- `positive`: news that a reasonable investor would expect to **raise** the target's share price or value. Examples: higher profit, higher dividend, new contract, favourable regulation, index rise attributed to buying.
- `negative`: expected to **lower** it. Examples: loss, lower dividend, fine or investigation, default, gas shortage hurting operations, index fall.
- `neutral`: factual or procedural (AGM notice, record date, board meeting schedule), mixed with no clear balance, or not about the target.

`annotator_N_confidence`: `1` (guess), `2` (fairly sure) or `3` (certain).

Rules:
- Judge only what the article says. Do **not** check what the share price actually did afterwards; that would leak the outcome.
- Headline and body may disagree. Judge the body: the headline-only score is a separate model comparison.
- "Profit up but below expectations": use `negative` only if the article itself frames it negatively.
- Market round-ups: judge the target. A round-up where the market fell but the target stock gained is `positive` for that company.

---

## Workflow and agreement

1. Annotators 1 and 2 label independently, in their own BLIND files.
2. Run `.venv/Scripts/python.exe fe_pipeline.py annotate-eval`. This computes Cohen's kappa per field, per company and per sector, plus sentiment kappa. Until labels exist it reports `PENDING`.
3. Target: κ ≥ 0.70 for company tags and relevance, κ ≥ 0.60 for sentiment. Below that, discuss disagreements, refine these guidelines, and re-label a fresh batch. Do not edit labels to raise κ.
4. An adjudicator fills `final_*` / `financial_relevance_label` / `market_wide_label` / `final_sentiment` in the master files, with reasons in `adjudication_notes`.
5. Re-run `annotate-eval` to get tagger precision, recall and F1 and the sentiment-model comparison against the adjudicated labels.

Automated tags and model outputs must never be copied into the human-label columns.
