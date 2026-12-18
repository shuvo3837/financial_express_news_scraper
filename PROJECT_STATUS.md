# Project status: Financial Express news dataset (12-stock universe)

_Last updated 2026-12-18 21:30. This is a status snapshot; the history is in `DECISION_LOG.md` and `CHANGELOG.md`. The previous snapshot (rebuild 6, 2026-12-16) is superseded; its numbers are in CHANGELOG._

## Summary

| Area | Status |
|---|---|
| Approved Model 2 methodology (14:30 cutoff, primary start 2014-01-01, verified calendar) | **Implemented and verified** (D-14 … D-24) |
| Full collection 2014-01-01 → 2026-01-22 | **Complete.** 4,413 live crawl days 2014-01-01 → 2026-01-31; 2014-08-19 is incomplete (34 of 35) |
| Final corrected rebuild (2026-12-18 21:08) | **Verified.** Leakage audit 12 / 12 PASS; 207 tests pass |
| **Model 2 news file** | **Ready:** `data/model2/fe_news_features_model2.csv`, 34,524 rows (see `reports/FINAL_DATASET_REPORT.md`) |
| Human annotation (Plan v4 P6) | **NOT done.** All validation is AI-only; package in `docs/HUMAN_ANNOTATION_ROUND.md` |
| News–market merge | Not done here. Model 2's step, now permitted because the final rebuild is verified (D-19) |
| Model 1 | Untouched (frozen) |
| Model 2 | Not trained (out of scope) |

## Final rebuild numbers

- **Raw records:** 125,306.
- **Clean:**
  - 118,182 final, of which 111,083 contribute to primary-period features;
  - 6,860 rejected;
  - 4,188 in review, of which 264 are excluded from final.
- **Sentiment:** 39,623 articles labelled with FinBERT (relevant or uncertain). The rest are irrelevant and have no label.
- **Model 2 file coverage:** 34,500 complete rows and 24 not_crawled rows (2014-01-01 and 2014-08-20, all features NaN).
- **Share of sessions with at least one article:**

  | Scope | Share |
  |---|---|
  | Stock | 0.107 |
  | Sector | 0.639 |
  | Market | 0.946 |

  Stock news is sparse for AFTABAUTO, BDWELDING, JAMUNAOIL and PADMAOIL.

## Validation caveat

All annotation labels are AI-generated: two blind Claude passes plus an adjudicator, no human annotator. The accuracy figures measure agreement with AI labels, not human ground truth. Any thesis or paper must say so until the human round in `docs/HUMAN_ANNOTATION_ROUND.md` is done.
