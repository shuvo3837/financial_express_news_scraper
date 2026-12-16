# Annotation guideline: Financial Express news (12-stock universe)

Version 2.0.1 (2026-12-16; §10 added after the first adjudication). This replaces `data/annotations/ANNOTATION_GUIDELINES.md` (v1, 18-stock panel), which is kept for history.

**Who annotates.** The guideline is written for human annotators. In the 2026-12-16 working session no human annotator was available, so the sample was labelled by two independent AI annotation passes (Claude), with AI adjudication (DECISION_LOG D-09). Every label file records who produced each column. AI labels must never be reported as human labels.

## 0. Procedure

1. Each annotator works alone, in a **blind** file. The blind file shows no automated tags, no model sentiment, and no other annotator's labels.
2. Read the headline and the text that is given (the first ~2,500 characters of the body), then fill every field below.
3. Judge only what the article says. **Do not look up what the share price did afterwards**: that leaks the outcome.
4. Disagreements are resolved by an adjudicator, who writes `final_*` columns and a short note.
5. Agreement is computed before adjudication (Cohen's κ for two annotators). If only one annotator exists, agreement is reported as **not measured**.

## 1. Universe

| Sector | Tickers |
|---|---|
| Banking | BRACBANK (BRAC Bank), CITYBANK (The City Bank), PRIMEBANK (Prime Bank) |
| Pharmaceuticals | SQURPHARMA (Square Pharmaceuticals), RENATA (Renata), ACI (Advanced Chemical Industries) |
| Fuel & Power | JAMUNAOIL (Jamuna Oil), PADMAOIL (Padma Oil), TITASGAS (Titas Gas T&D) |
| Engineering | AFTABAUTO (Aftab Automobiles), BDWELDING (Bangladesh Welding Electrodes), BSRMSTEEL (BSRM Steels) |

These companies are **not** in the universe and must never be written as tickers: EXIMBANK, BEXIMCO, SUMITPOWER, GPHISPAT, GP, ROBI. Peer companies can still make an article **sector** news (§3).

## 2. `company_tags` (stock-specific news)

List the universe tickers the article is **substantively about**, separated by `;`. Leave the field empty if there are none.

- **Tag** when the article reports news about the company: results, dividend, AGM, share-price move, regulatory action, management change, product, deal, dispute or operations. A company named among a few others in a market round-up ("top gainers were X, Y, Z") is also tagged.
- **Do not tag** an incidental mention (venue, sponsor, a long list of all banks without content), or a look-alike entity:

| Text | Ticker? |
|---|---|
| Square Hospitals, Square Textiles, Square Group | no (only Square Pharmaceuticals = SQURPHARMA) |
| ACI Formulations, Airports Council International | no |
| ACI Motors / ACI Logistics / ACI Agribusiness (subsidiaries) | ACI |
| BSRM Ltd, bare "BSRM" with no indication | no (only BSRM Steels = BSRMSTEEL) |
| Prime Bank Cricket Club | no |
| Citibank N.A. | no |
| Jamuna Bank, Jamuna river, Padma Bridge, Padma Bank | no |
| Titas gas field, Titas river | no |
| Renata Lok-Dessallien (person) | no |

## 3. `sector_tags` (sector-level news)

Sectors the article discusses, separated by `;`: `Banking; Pharmaceuticals; Fuel & Power; Engineering`.

- Tag a sector when the article is about the sector in Bangladesh. Examples: banking-sector NPLs or a bank merger policy; pharma exports or drug prices; fuel, gas or power tariffs, supply and LNG; steel, rod, auto or welding industry.
- News about a **peer company** in the sector also counts (for example EXIM Bank, Beximco Pharma, Summit Power, GPH Ispat).
- An article about a universe company is tagged with that company's sector as well.
- A generic word alone is not enough ("purchasing power", "tear gas", "river bank", "edible oil", "iron fist").
- Foreign industry news with no Bangladesh link is not tagged.

## 4. `market_wide` (`yes` / `no`) (broad market news)

`yes` if the article is about the **Bangladesh** stock market as a whole: DSE/CSE index moves, turnover, BSEC rules for all listed companies, or market-wide investor behaviour. Foreign markets are `no`. A single company's disclosure that merely cites the DSE is `no`.

## 5. `relevance` (`relevant` / `uncertain` / `irrelevant`)

Could this article plausibly inform investors about the 12 stocks, their four sectors or the DSE market?
- `relevant`: direct company, sector or market news, or macro and policy news with a clear market channel (policy rate, exchange rate, banking regulation, fuel price change, budget measures for listed companies).
- `uncertain`: only a weak or indirect link (general economy essays, foreign trade with no named channel).
- `irrelevant`: sports, crime, culture, foreign politics, or a name coincidence.

## 6. `article_type` (one value)

`earnings_financial_results` · `corporate_announcement` · `company_specific` (company news that is neither of the first two) · `stock_market_trading` · `banking_monetary_policy` · `industry_sector` · `regulatory_government` · `macroeconomic` · `irrelevant_general`.
Choose the type that best describes the **main** subject. If an article is irrelevant, the type is `irrelevant_general`.

## 7. `sentiment` (financial sentiment)

Judge the article **from an investor's point of view** for its main subject: the tagged company if there is one, otherwise the sector, otherwise the market or economy. Choose exactly one value:

| Label | Meaning | Examples |
|---|---|---|
| `positive` | A reasonable investor would expect the subject's value or prospects to **improve** | profit up, higher dividend, new contract, tariff relief, index gains, reserves rise |
| `negative` | Expected to **worsen** | loss, profit down, fine or probe, default, gas shortage hurting output, index falls, inflation rises |
| `neutral` | Factual or procedural, with no clear direction | AGM notice, record date, appointment, event report, schedule |
| `mixed` | Clear positive **and** clear negative elements of similar weight | profit up but dividend cut; index up while turnover collapses |

Rules:
- When the headline and the body disagree, judge the body's overall message.
- "Profit up but below expectations": use `negative` only if the article frames it negatively.
- Opinion pieces: judge the direction of the facts the author presents, not the tone of the prose.
- For 3-class model comparison, `mixed` is mapped to `neutral`. This mapping is reported.

`sentiment_confidence`: `1` (guess), `2` (fairly sure), `3` (certain).

## 8. Notes field

Use `notes` for anything the fields cannot express: an ambiguous entity, an extraction problem (truncated or garbled text), or a duplicate of another row.

## 9. Agreement targets

κ ≥ 0.70 for company tags and relevance, and κ ≥ 0.60 for sentiment. Below target, refine this guideline and re-label a **fresh** batch. Never edit labels to raise κ. Automated tags and model outputs are never copied into annotator columns.

## 10. Clarifications from the first adjudication (v2.0.1, 2026-12-16)

The adjudicator of the 171-article development sample recorded recurring ambiguities. These rulings apply to all later batches. They come from the annotation disagreements only, **not** from the automated tagger's output, and the definitions in §2–§7 are unchanged. In particular, the round-up rule in §2 is unchanged: the held-out sample measures tagger v2.1 against the same definition.

| Situation | Ruling |
|---|---|
| A news item about a single **non-universe** company with no sector or market angle (for example a small textile firm's AGM) | `relevance = uncertain` |
| An article mainly about a **peer** (non-universe) company in a universe sector | `article_type = company_specific` (or `earnings_financial_results` / `corporate_announcement` if those fit); sector tagged per §3 |
| Banking regulation by Bangladesh Bank (loan rescheduling, provisioning, CRR/SLR, bank governance rules) | `article_type = banking_monetary_policy`, not `regulatory_government` |
| Domestic politics with no named economic channel | `relevance = uncertain` (or `irrelevant` if purely political or crime) |
| A product launch or new-market entry by the subject company | `sentiment = positive` (mild), unless the article frames it negatively |
