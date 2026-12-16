# Classification findings: stock, sector and market tagging, relevance and article type

Date: 2026-12-16. Method: `docs/NEWS_CLASSIFICATION_METHODOLOGY.md`, `docs/STOCK_MAPPING_METHODOLOGY.md`.
Gold labels: AI-adjudicated, **not human** (`reports/ANNOTATION_AGREEMENT_REPORT.md`).
Evidence:
- `reports/validation/annotation_evaluation_development.json`
- `reports/validation/annotation_evaluation_holdout.json`
- `reports/validation/classifier_visible_text_eval.json`

Reproduce:
```
.venv\Scripts\python.exe fe_pipeline.py annotation-merge --work data/annotated/work/holdout --key data/annotated/work/holdout/annotation_sample_key.csv --labels-out data/annotated/work/labels_holdout.csv --json-out reports/validation/annotation_evaluation_holdout.json --sample-name holdout
```
Development: same command with `--work data/annotated/work`. The JSON field `classifier_current_tagger` re-tags with the installed tagger. `classifier_frozen_tags` uses the tags stored at sampling time.

## 1. Headline numbers

**Held-out sample, tagger `universe12-2.1`, n = 124. The tagger was frozen before labelling.**

| Task | Metric | Full article text | Annotator-visible text (first 1,800 chars) |
|---|---|---|---|
| Company → ticker | Precision / Recall / F1 | 0.600 / 0.808 / 0.689 | **0.913 / 0.808 / 0.857** |
| Sector | Precision / Recall / F1 | 0.648 / 0.708 / 0.676 | **0.865 / 0.692 / 0.769** |
| Market-wide | Accuracy / macro-F1 | 0.895 / 0.848 | 0.911 / 0.868 |
| Relevance, relevant vs not | Accuracy / macro-F1 | 0.839 / 0.829 | 0.847 / 0.841 |
| Relevance, 3-class | Accuracy / macro-F1 | 0.758 / 0.685 | 0.758 / 0.693 |
| Article type, 9-class | Accuracy / macro-F1 | 0.516 / 0.428 | 0.500 / 0.391 |

**Why two columns.** Annotators saw only the first 1,800 characters. The tagger reads the whole article. A company named only after the cut-off, typical in "DSE/CSE News in Brief" and turnover round-ups, counts as a false positive in the full-text column even when the tag may be right.
- The **visible-text** column compares like with like.
- The **full-text** column is a pessimistic lower bound.

True precision on full articles lies between the two: roughly **0.60–0.91** for companies and **0.65–0.87** for sectors. Resolving this needs annotation of the full text.

## 2. Development sample and the v2.1 change

Development sample, n = 171. These are the data used to design v2.1, so the v2.1 figures are optimistic.

| Tagger | Company P / R / F1 | Sector P / R / F1 | Relevance (binary) accuracy | Market-wide accuracy |
|---|---|---|---|---|
| v2.0 (as sampled) | 0.468 / 0.935 / 0.624 | 0.327 / 0.931 / 0.484 | 0.760 | 0.860 |
| v2.1, full text | 0.750 / 0.774 / 0.762 | 0.667 / 0.759 / 0.710 | 0.813 | 0.860 |
| v2.1, visible text | 1.000 / 0.645 / 0.784 | 0.952 / 0.690 / 0.800 | 0.854 | 0.854 |

The v2.1 changes are recorded in DECISION_LOG D-10:
- primary-subject company rule;
- sector precision filter;
- Titas gas-field veto.

They trade recall for precision. That trade is the right one for daily stock features: a false link attributes another firm's news to a stock. The held-out results confirm the direction. Held-out full-text company F1 is 0.689, compared with 0.624 for v2.0 on development. Held-out visible-text precision is 0.91.

## 3. Error analysis (held-out, company tags)

There were 15 articles with any company disagreement:

| Pattern | Articles | Explanation |
|---|---|---|
| Company named only after the 1,800-char cut-off ("News in Brief", round-ups) | H016, H060, H066, H076, H085, H086, H088, H093, H096, H099, H101 | Gold cannot contain these names. Most are round-up or list mentions. Some may be genuine (e.g. a Prime Bank item inside a News-in-Brief). |
| Round-up names that the gold **does** tag (missed by v2.1 on purpose) | H015 (CITYBANK, PRIMEBANK), H048 (PADMAOIL, SQURPHARMA), H072 (SQURPHARMA) | §2 of the guideline tags "a few" round-up names. v2.1 deliberately does not. This is a definitional difference, flagged for guideline v2.1. |
| Entity mapping | H056 "BSRM comes out of red…" | The article is mainly about **BSRM Ltd** (Bangladesh Steel Re-Rolling Mills). It names "BSRM Steels" once, and otherwise says bare "BSRM". The single explicit alias made BSRMSTEEL a tag. Gold treats the subsidiary mention as incidental. This is a genuine tagger error. **Not fixed**, so as not to contaminate the held-out set. Logged for v2.2. |

Per ticker (held-out, full text):

| Ticker | Correct | False positives | Missed |
|---|---|---|---|
| ACI | 3 | 0 | 0 |
| TITASGAS | 4 | 0 | 0 |
| RENATA | 1 | 0 | 0 |
| BRACBANK | 6 | 3 | 0 |
| SQURPHARMA | 5 | 4 | 2 |
| CITYBANK | 2 | 1 | 1 |
| PRIMEBANK | 0 | 3 | 1 |
| BSRMSTEEL | 0 | 3 | 0 |
| PADMAOIL | 0 | 0 | 1 |

JAMUNAOIL, AFTABAUTO and BDWELDING have no support: **not evaluated**.

## 4. Sector, market and relevance

**Sector (held-out, full text):**

| Sector | Precision | Recall | Note |
|---|---|---|---|
| Banking | 0.63 | 0.85 | |
| Pharmaceuticals | 0.71 | 0.77 | |
| Fuel & Power | 0.71 | 0.71 | |
| Engineering | 0.40 | **0.22** | Annotators tag peer firms (Walton, Runner, Coppertech, BSRM Ltd) and the steel, motorcycle and electronics industry. The Engineering vocabulary and peer list are thin. Weakest component. |

**Market-wide:** precision 0.64, recall 0.95. False positives are company-level capital-market items: IPO subscriptions, rights issues, single-company BSEC decisions. Gold calls these not market-wide; the tagger's anchor+term rule calls them market-wide. Effect on features: `market_*` daily features contain some single-issuer capital-market news. Stock features are not affected, because market news is never copied to stocks.

**Relevance:**

| Class | Precision | Recall |
|---|---|---|
| relevant | 0.81 | 0.94 |
| uncertain | 0.78 | **0.37** |
| irrelevant | 0.57 | 0.87 |

The tagger rarely says `uncertain`. Gold-uncertain items (foreign economy, single non-universe firms, politics) are mostly labelled `irrelevant` (when no vocabulary matches) or `relevant`. **Features use `relevant` only**, so the binary figures matter: precision 0.81 and recall 0.94 for "relevant".

## 5. Article type

Article type is the weakest classifier: 9-class accuracy 0.52, macro-F1 0.43.

| Type | Precision | Recall |
|---|---|---|
| banking_monetary_policy | 0.73 | 0.73 |
| stock_market_trading | 0.65 | 0.68 |
| corporate_announcement | 0.50 | 0.20 |
| macroeconomic | 0.75 | 0.38 |
| industry_sector | 0.33 | 0.14 |
| regulatory_government | 0.21 | 0.45 |

Even the two AI passes disagree on type 11 % of the time (κ 0.87). **Recommendation:**
- treat `article_type` as a descriptive, low-confidence field;
- do not use it as a model feature without further validation;
- if needed, use the coarser `news_level`, which follows from the validated company, sector and market flags.

## 6. Conclusions

| Component | Status | Use |
|---|---|---|
| Company tagging (v2.1) | **VERIFIED with caveats.** Visible-text P 0.91 / R 0.81 on held-out; full-text lower bound P 0.60. | Stock-level features |
| Sector tagging | **PARTIAL.** Banking, Pharma and Fuel & Power around 0.7; Engineering recall 0.22. | Sector features; Engineering sector features are weak |
| Market-wide | **VERIFIED** (accuracy 0.90, recall 0.95); precision limited by single-issuer capital-market news | Market features |
| Relevance, binary | **VERIFIED** (accuracy 0.84) | Inclusion filter |
| Article type | **NOT RELIABLE** (accuracy 0.52) | Descriptive only |

All figures are against AI-adjudicated labels. **Human validation: NOT DONE.**

Open items (`REMAINING_TASKS.md`):
- tagger v2.2: bare "BSRM" handling, Engineering peers, single-issuer capital-market items not market-wide;
- guideline v2.1 (round-up rule);
- full-text annotation;
- human review;
- a **new** held-out sample for any post-v2.1 change.
