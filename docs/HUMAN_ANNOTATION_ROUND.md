# Human annotation round (Research Plan v4 §4.5, step P6)

This is the only remaining step of the news pipeline that software cannot do. Plan v4 requires **two independent human annotators**. Every label so far comes from Claude (two blind AI passes plus an AI adjudicator), so the sentiment and tagging accuracy figures in `reports/` measure agreement with AI labels, not with human ground truth.

## Who

Two people who can read English financial news. Neither may see:
- the other person's labels;
- any model output: `annotation_sample_model_scores.csv` and the `ai_annotator_*` files;
- the AI labels.

## What to label

The sheets already exist. They are git-ignored, because they contain article text:

| Sample | Articles | Annotator 1 | Annotator 2 |
|---|---|---|---|
| Development | 171 | `data/annotated/work/human_development/human_annotator_1.csv` | `.../human_annotator_2.csv` |
| Held-out (used to select the sentiment model) | 124 | `data/annotated/work/human_holdout/human_annotator_1.csv` | `.../human_annotator_2.csv` |

Open the sheet in Excel and fill the empty columns for each row, following `docs/ANNOTATION_GUIDELINE.md` (v2.0.1).

| Column | Allowed values |
|---|---|
| `company_tags` | Tickers separated by `;`, e.g. `BRACBANK;CITYBANK`, or blank |
| `sector_tags` | `Banking`, `Pharmaceuticals`, `Fuel & Power`, `Engineering`; separated by `;`, or blank |
| `market_wide` | `yes` / `no` |
| `relevance` | `relevant` / `uncertain` / `irrelevant` |
| `article_type` | One value from guideline §6 |
| `sentiment` | `positive` / `negative` / `neutral` (guideline §7) |
| `sentiment_confidence` | 1–3 |
| `notes` | Free text |

Do not change `ann_id`. Save the file as CSV (UTF-8).

## After both annotators finish

1. List the disagreements:
   ```
   .venv\Scripts\python.exe fe_pipeline.py annotation-merge --work data/annotated/work/human_development --pass1 human_annotator_1.csv --pass2 human_annotator_2.csv --disagreements-only
   ```
2. A third person, or both annotators together, resolves each row of `disagreements.csv`. Save the result as `adjudication.csv` in the same folder. It needs the columns `ann_id`, `final_<field>` for each disagreeing field, and `adjudication_note`.
3. Merge, then compute κ and the model metrics:
   ```
   .venv\Scripts\python.exe fe_pipeline.py annotation-merge --work data/annotated/work/human_development --key data/annotated/work/human_development/annotation_sample_key.csv --pass1 human_annotator_1.csv --pass2 human_annotator_2.csv --human-names "annotator A; annotator B" --labels-out data/annotated/human_labels_development.csv --json-out reports/validation/human_annotation_development.json --sample-name development_human
   ```
   Repeat for `human_holdout`.
4. Check the targets: κ ≥ 0.70 for relevance and company tagging, and κ ≥ 0.60 for sentiment. Then compare FinBERT and LM on the **human** held-out labels.
   - If FinBERT still wins, the Model 2 features stay as they are and are now human-validated.
   - If LM wins, set `sentiment.selected_method` to `lm` and re-run `build-dataset --skip-process` and `export-model2`.
   - If neither is adequate, plan §8.1 applies: do not present the scores as validated sentiment.
