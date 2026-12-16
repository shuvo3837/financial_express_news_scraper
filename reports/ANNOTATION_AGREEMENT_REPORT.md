# Annotation agreement report

Date: 2026-12-16. Guideline: `docs/ANNOTATION_GUIDELINE.md` v2.0 (development sample) and v2.0.1 (held-out sample; §10 clarifications added, definitions unchanged).
Labels: `data/annotated/human_annotated_news.csv`, 295 articles. Per-sample evidence: `reports/validation/annotation_evaluation_{development,holdout}.json` and `*_ai_ai_agreement.csv`.

## ⚠ Who labelled

**No human annotator was available in this working session.** Every label was produced by **AI annotation passes (Claude)**:
- two independent passes, each blind to the other and to every automated output;
- a third, adjudicating pass for disagreements.

Consequences:
- **Human inter-annotator agreement: NOT MEASURED.**
- The κ values below are **AI–AI agreement**. They show that the guideline is applied consistently by two independent passes. They do **not** show that a human expert would agree. Two passes of the same model family may share systematic biases, so AI–AI κ is likely an **upper bound** on human–human κ.
- The file keeps empty `human_reviewer_*` columns. A human review of at least a random 50-article subset is the most important outstanding validation step (`REMAINING_TASKS.md`).

## Procedure

1. **Blind stratified samples.** Strata are defined from automated labels, so that rare classes appear (`fe_news.annotation_sample`). Annotators saw only the date, section, headline and the **first 1,800 characters** of the body.
   - **Development:** 171 articles from snapshot 2026-12-16a, seed 20261216.
   - **Held-out:** 124 articles from snapshot 2026-12-16b, seed 20261217. It excludes all development article ids and identical headline+date pairs: 0 overlap by id, headline or text.
2. **Two passes.** Pass 2 read the file in reverse order, to break order effects. Neither pass could open keys, model scores or source code.
3. **Merge.** Disagreements were computed by `fe_pipeline.py annotation-merge`; tag sets are compared as sets. The adjudicator decided every field of each disputed article (dev 56, held-out 42) and wrote a one-sentence note.
4. The development sample was used to design tagger v2.1. **The held-out sample was labelled after v2.1 was frozen and was not used to change any rule.**

## AI–AI agreement (before adjudication)

| Field | Dev exact | Dev κ | Held-out exact | Held-out κ | Target (guideline §9) |
|---|---|---|---|---|---|
| company_tags (exact set) | 1.000 | 1.000 | 0.992 | 0.976 | ≥ 0.70 ✔ |
| sector_tags (exact set) | 0.982 | 0.965 | 0.927 | 0.882 | — |
| market_wide | 1.000 | 1.000 | 0.935 | 0.742 | — |
| relevance (3-class) | 0.883 | 0.812 | 0.935 | 0.886 | ≥ 0.70 ✔ |
| article_type (9-class) | 0.848 | 0.823 | 0.887 | 0.870 | — |
| sentiment, 4-class | 0.865 | 0.806 | 0.863 | 0.799 | ≥ 0.60 ✔ |
| sentiment, 3-class (mixed→neutral) | 0.912 | 0.863 | 0.871 | 0.807 | ≥ 0.60 ✔ |

κ is Cohen's kappa. For tag sets, κ is computed over the exact set, with an empty set counted as a category ("NONE"). Per-label binary κ is in the CSVs. The lowest per-label values are held-out Engineering 0.79, Fuel & Power 0.81 and CITYBANK 0.85.

## Where the passes disagreed

### Adjudication (which pass the adjudicator sided with)

| Sample | Field | Pass 1 | Pass 2 |
|---|---|---|---|
| Development | sentiment | 10 | 13 |
| Development | article_type | 14 | 12 |
| Development | relevance | 15 | 5 |
| Development | sector | 2 | 1 |
| Held-out | sentiment | 13 | 4 |
| Held-out | article_type | 6 | 8 |
| Held-out | relevance | 5 | 3 |
| Held-out | market_wide | 8 | 0 |
| Held-out | sector | 1 | 8 |
| Held-out | company | 0 | 1 |

Held-out: no final value came from neither pass.

### Recurring ambiguities

The development adjudication led to guideline §10. These are the issues that remain:
1. **Market turnover round-ups.**
   - `market_wide`: the adjudicator set `yes`.
   - Companies named in the list: inconsistently tagged.
   - §2 says "named among a few others… is also tagged", but does not define "a few".

   This is the largest single source of label noise for company tags (§4 of `CLASSIFICATION_FINDINGS.md`).
2. `corporate_announcement` versus `company_specific` has no sharp boundary. The adjudicator treated agreements and appointments as announcements.
3. Sentiment of irrelevant articles is undefined. The adjudicator used neutral. This affects only 15 held-out articles.
4. Foreign market or economy news: the adjudicator used `uncertain`.
5. Entities: "Bangladesh Steel Re-Rolling Mills" = BSRM Ltd, not BSRMSTEEL. ACI subsidiaries map to ACI. Issue-manager subsidiaries (Prime Bank Investment, BRAC EPL) are incidental.

Recommended for guideline v2.1, before any further labelling: define round-up tagging precisely, add a sentiment rule for irrelevant articles, and add a type-decision table.

## Known limitations

- Annotators saw ≤ 1,800 characters. Long "News in Brief" round-ups were truncated, so companies after the cut-off were invisible to them (affects evaluation; see `CLASSIFICATION_FINDINGS.md` §3).
- Strata over-represent rare classes. Metrics are **sample-weighted, not population-weighted**.
- The held-out sample comes from the months crawled by 2026-12-16 (heavier in 2015, 2019, 2021 and 2023). Fuel & Power and Engineering company news is scarce, so per-ticker estimates for JAMUNAOIL, PADMAOIL, AFTABAUTO, BDWELDING and BSRMSTEEL are not reliable (support ≤ 1).
