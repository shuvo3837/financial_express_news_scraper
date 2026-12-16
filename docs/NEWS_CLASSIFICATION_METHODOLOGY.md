# News classification methodology

Version: dictionary `universe12-2.1`, relevance `relevance-1.1`, article types `article-types-1.0` / `classify-1.0` (2026-12-16).
Code: `src/fe_news/tagging.py` → `relevance.py` → `classify.py`. All three run inside `fe_pipeline.py process` for every extracted article.
Vocabulary lives in `config/*.json`; there are no keyword lists in code.

## 1. Output fields per article

| Field | Values | Meaning |
|---|---|---|
| `tickers`, `company_names` | `;`-joined universe tickers / legal names | Stock-specific news: **primary-subject companies only** (v2.1, see `STOCK_MAPPING_METHODOLOGY.md` §2.6) |
| `sector` (`sectors`) | Banking; Pharmaceuticals; Fuel & Power; Engineering | Sector-level news |
| `is_market_news` | bool | Broad Bangladesh stock-market news |
| `is_macro_news` | bool | Macro or policy news with a Bangladesh cue (relevant or uncertain only) |
| `news_level` | stock › market › sector › macro › none | Primary level: the first that applies, in that order |
| `financial_relevance` | relevant / uncertain / irrelevant | Is the article informative for the 12 stocks, 4 sectors or the DSE? |
| `relevance_confidence` | high / medium / low / none | Confidence that the article is relevant (§3) |
| `article_type` | see §2 | Main subject |
| `classification_reason` | text | Audit string: rule plus relevance reasons |

The three levels are **independent flags**. An article about BRAC Bank's results is stock news and Banking sector news. A DSEX report is market news only. Market and macro news are **never** assigned to individual stocks.

## 2. Article types

| `article_type` | Assigned when |
|---|---|
| `earnings_financial_results` | A company is tagged **and** results vocabulary (net profit, EPS, NAV, quarterly, financial statements, …) is in the headline, or ≥ 2 such terms are in the first 1,500 body characters |
| `corporate_announcement` | A company is tagged and announcement vocabulary is present (dividend, record date, AGM, rights or bonus shares, appointment, MoU, branch opening, bond issue, IPO, …) |
| `company_specific` | A company is tagged with neither of the above |
| `stock_market_trading` | Market-wide, or capital-market news without a company tag (index, turnover, gainers, IPO approvals of other firms) |
| `banking_monetary_policy` | No company tag; central bank, policy rate, NPL, liquidity, exchange-rate and reserve vocabulary dominates |
| `regulatory_government` | No company tag; regulator, ministry, NBR, tax, budget, tariff, court or approval vocabulary dominates |
| `macroeconomic` | No company tag; inflation, GDP, remittance, exports, BoP, IMF, … dominates |
| `industry_sector` | A sector tag without company tag and none of the above |
| `other_financial` | Relevant or uncertain, without type evidence |
| `irrelevant_general` | `financial_relevance = irrelevant` |

Selection without a company: candidate types need headline evidence or ≥ 2 distinct lead terms. A market-wide story wins, then headline evidence, then evidence strength, then the configured priority.

## 3. Relevance and confidence

`financial_relevance` (relevance-1.1, `relevance.py`):
- `relevant`: a strong company tag, market-wide, a sector tag at high or medium confidence, or capital-market news (Bangladesh exchange anchor + market term, or a domestic IPO).
- `uncertain`: only weak evidence (single body mention, low-confidence sector rule, macro flag, entity review flag), or a non-financial section without strong evidence.
- `irrelevant`: none of the above.

`relevance_confidence` (classify-1.0): `none` if irrelevant; `low` if uncertain. For relevant articles, `high` when a company is named in the headline, or there is a strong high-confidence company tag, or the market-wide reason is anchor + headline market term. `medium` otherwise.

## 4. Separation from sentiment

Relevance and type use no sentiment information. The retired v9.4.5 `financial_score` was misused as sentiment; relevance scores are evidence counts only and must not be used as sentiment.

## 5. Change history

| Date | Change | Evidence |
|---|---|---|
| 2026-12-15 | v1.0 / v1.1: 18-stock dictionary, e-GP veto, foreign-wire veto, IPO relevance, Beximco coreference guard | `reports/step11`, `reports/step14/pilot_quality_report.md` |
| 2026-12-16 | universe12-2.0: 12 stocks; 6 tickers excluded and masked; Telecommunication sector removed; peer-company sector rule (D-02) | `DECISION_LOG.md` D-01, D-02; 51/51 regression cases |
| 2026-12-16 | classify-1.0: article type, news level, relevance confidence | `tests/test_classify.py` (6 cases) |
| 2026-12-16 | universe12-2.1: primary-subject company rule, sector precision filter, Titas gas-field veto | DECISION_LOG D-10; dev-sample company F1 0.62→0.76 (P 0.47→0.75), sector F1 0.48→0.71; 181 tests |

Measured precision, recall and agreement are in `reports/CLASSIFICATION_FINDINGS.md`.
