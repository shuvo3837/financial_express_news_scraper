# Step 15: Sentiment model comparison plan (NOT yet run)

**No sentiment model has been run.** `transformers` and `torch` are not installed in the project environment, and the plan forbids environment changes without a demonstrated need. Model evaluation also requires the adjudicated human sentiment labels, which do not exist yet. Every metric below is therefore **pending**; none has been estimated or invented.

## Candidate models (to be verified before use)

| Candidate | Type | Why it is a candidate | To check before use |
|---|---|---|---|
| `ProsusAI/finbert` | BERT fine-tuned on Financial PhraseBank | Standard financial-news baseline | Licence, label order, max length 512 |
| `yiyanghkust/finbert-tone` | FinBERT on analyst-report tone | Second financial domain model | Licence, label mapping |
| Loughran–McDonald lexicon score | Dictionary | Transparent, no GPU | Licence for the word list; needs Bangladesh-specific negation handling |
| Majority-class and headline-only baselines | Trivial | Lower bounds | |

Model IDs are recalled from public model hubs and have not been verified in this session. Confirm each on the hub, along with its licence, before installing anything.

## Text strategies (implemented in `src/fe_news/sentiment_eval.py`)

1. `headline_lead`: headline plus the first 300 words.
2. `chunked`: 300-word windows with a 250-word stride, aggregated weighted by chunk length (`chunk_words` and `aggregate`).
3. Headline only.

## Evaluation protocol (after human labels exist)

1. Score the about 250 sentiment-sample articles with each model × strategy, without looking at labels during development.
2. Compare against `final_sentiment` with `classification_report`: accuracy, macro-F1, and per-class precision, recall and F1. Report per stratum (company / sector / market news).
3. Select a model on macro-F1, documenting the choice **before** Model 2 training uses it.
4. Report human-agreement κ alongside, as the ceiling.

## Policy constraint

The FE `robots.txt` declares `ai-train=no`. Scoring with an off-the-shelf model is analysis rather than training. **Fine-tuning any model on FE text should not be done** without permission.

## Commands (once dependencies are approved and labels exist)

```
.venv/Scripts/python.exe fe_pipeline.py annotate-eval
# then a model-scoring script using sentiment_eval.score_with_transformers (requires transformers + torch)
```
