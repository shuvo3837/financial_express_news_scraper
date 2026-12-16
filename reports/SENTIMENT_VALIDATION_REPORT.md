# Sentiment validation report

Date: 2026-12-16. Code: `src/fe_news/sentiment.py`, `sentiment_run.py`. Decision: DECISION_LOG D-08 and D-11.
Evidence:
- `reports/validation/annotation_evaluation_development.json` (key `sentiment`)
- `reports/validation/annotation_evaluation_holdout.json` (key `sentiment`)
- model scores in `data/annotated/work[/holdout]/annotation_sample_model_scores.csv`

## ⚠ Validity statement

The reference labels are **AI-adjudicated, not human**: two blind Claude passes plus a Claude adjudicator. See `reports/ANNOTATION_AGREEMENT_REPORT.md`. AI–AI agreement on 3-class sentiment is κ 0.86 (development) and 0.81 (held-out). The numbers below measure agreement with that reference. **They are not a certified human-benchmarked accuracy.** They are valid for **ranking the methods** and for an order-of-magnitude quality estimate.

## 1. Methods (fixed before validation)

| Method | Text | Score | Label |
|---|---|---|---|
| **LM**: Loughran–McDonald finance lexicon (`pysentiment2` LM.csv), with negation handling | Headline + body | (P − N)/(P + N) | positive if score ≥ 0.2, negative if ≤ −0.2, else neutral; neutral if fewer than 2 hits |
| **FinBERT**: `ProsusAI/finbert`, local CPU inference, **no fine-tuning** (robots.txt `ai-train=no`) | Headline (weight 2) + up to 8 body sentences | p(pos) − p(neg), averaged with those weights | argmax of the averaged probabilities |

The reference has 4 classes. For comparison, `mixed` is mapped to `neutral`; this affects 12 development and 1 held-out label. No threshold was tuned on these samples.

## 2. Results

### Held-out sample (n = 124, not used for any decision)

| Method | Accuracy | Macro-F1 | F1 positive | F1 negative | F1 neutral |
|---|---|---|---|---|---|
| **FinBERT** | **0.573** | **0.564** | 0.500 | 0.581 | 0.610 |
| LM | 0.508 | 0.488 | 0.393 | 0.647 | 0.424 |
| Majority (always neutral) | 0.379 | 0.183 | 0 | 0 | 0.550 |
| FinBERT, relevant articles only (n = 71) | 0.563 | 0.567 | 0.533 | 0.611 | 0.557 |
| LM, relevant articles only | 0.535 | 0.507 | 0.316 | 0.737 | 0.468 |

### Development sample (n = 171; used for the method choice)

| Method | Accuracy | Macro-F1 |
|---|---|---|
| **FinBERT** | **0.661** | **0.636** |
| LM | 0.497 | 0.488 |
| Majority | 0.468 | 0.212 |
| FinBERT, relevant only (n = 75) | 0.627 | 0.629 |

### FinBERT confusion matrices (rows = gold, columns = predicted)

| Gold | Held-out: pos | Held-out: neg | Held-out: neu | Dev: pos | Dev: neg | Dev: neu |
|---|---|---|---|---|---|---|
| positive | 17 | 2 | **22** | 25 | 1 | 21 |
| negative | 5 | 18 | **13** | 5 | 22 | 17 |
| neutral | 5 | 6 | 36 | 8 | 6 | 66 |

## 3. Interpretation

1. **FinBERT is better than LM on both samples**: held-out macro-F1 0.564 vs 0.488. Both clearly beat the majority baseline (0.183). **Selected method: FinBERT** (`config/settings.json` → `sentiment.selected_method`). The LM outputs remain in the data as `sentiment_lm_*`.
2. **Typical FinBERT error: under-calling polarity.** 22 of 41 held-out positive articles and 13 of 36 negative ones are predicted neutral. When it does call polarity, it is usually right: precision 0.63 positive and 0.69 negative. In daily aggregates this shrinks sentiment towards 0 rather than flipping its sign.
3. **Typical LM error: over-calling negative.** It predicts negative for 66 of 124 articles, against 36 in gold. Its negative recall is 0.92, but its positive recall is only 0.29. LM's finance word list treats words like "loss", "decline" and "liability" as negative even in neutral reporting.
4. The **held-out** score is lower than development (0.564 vs 0.636), although neither method was tuned on development. This reflects sample differences: the held-out set has more round-ups and macro items, and fewer neutral procedural notices. **Expect macro-F1 around 0.55–0.65** against this kind of reference.
5. Market round-ups ("Ten cos grab 36pc transaction") are hard for both the annotators and the models. Their sentiment depends on price moves in the text, not on wording.

## 4. Status and limitations

| Claim | Status |
|---|---|
| FinBERT beats LM and the baseline on blind, AI-adjudicated labels | **VERIFIED** (two independent samples) |
| FinBERT accuracy against human judgement | **NOT VERIFIED.** No human labels. |
| Sentiment for 2012–2013 legacy and 2026 articles | Included in the samples (2012: 12, 2013: 11 held-out). No era-specific drop was investigated, because the sample is too small per year. |
| Text input | Development scores used the raw extracted text; held-out and production use the cleaned `article_body`. The difference is boilerplate removal only. |

Recommendations:
- Use `avg_sentiment` (continuous score) and `pos_neg_balance` rather than raw label counts.
- Treat days with `news_volume` 1–2 as noisy.
- A fine-tuned model is **not permitted** on FE text under the site's `ai-train=no` signal.
