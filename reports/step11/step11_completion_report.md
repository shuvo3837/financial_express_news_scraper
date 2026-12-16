# Step 11: Company, alias and sector dictionary: completion report

**Status: Completed** for automated construction and regression testing. Real-world precision and recall are **not yet measured**; that depends on the human annotation in Step 15.

## 1. Authoritative files

| File | Role |
|---|---|
| `config/company_aliases.json` (dictionary version `step11-1.0`) | 18 panel companies, about 60 aliases with match mode, ambiguity level, context requirements, veto regexes and confidence. Also 18 non-panel entity masks (BXPHARMA, ACIFORMULA, BSRMLTD, Citibank, foreign Exim banks, Prime Bank Cricket Club, Robi crop, Titas gas field, Renata Lok-Dessallien, and others). |
| `config/ambiguous_terms.json` | Context groups (market, business, telecom, pharma, gas utility) and the ambiguity audit, one entry per risky term. |
| `config/sector_keywords.json` | Strong, generic and exclusion terms per sector, with sector tagging rules (a)–(f). |
| `config/market_keywords.json` | Bangladesh exchange anchors, market terms, foreign-market veto terms, macro terms. |
| `config/stock_keywords.py` | Read-only compatibility view derived from the JSON. It asserts exactly 18 stocks. The old root `stock_keywords.py` is retired but untouched. |
| `src/fe_news/tagging.py`, `src/fe_news/relevance.py` | The tagger: mask non-panel entities, match aliases longest-first, apply veto and context checks; then the sector, market and relevance assessment. |

## 2. The 18-stock panel (unchanged)

| Panel sector (as filed) | Tickers |
|---|---|
| Banking | EXIMBANK, BRACBANK, CITYBANK, PRIMEBANK |
| Pharmaceuticals | SQURPHARMA, **BEXIMCO**, RENATA, ACI |
| Telecommunication | GP, ROBI |
| Fuel & Power | TITASGAS, SUMITPOWER, JAMUNAOIL, PADMAOIL |
| Engineering | BSRMSTEEL, GPHISPAT, AFTABAUTO, BDWELDING |

The full alias-level table is in `reports/step11/company_sector_mapping_table.csv` (76 rows).

## 3. BEXIMCO decision

- **The panel stock BEXIMCO is Bangladesh Export Import Company Ltd (Beximco Ltd), a diversified conglomerate.** In the dictionary it has `analysis_sector = "Diversified"` and `in_sector_analysis = false`. It keeps its company-level tag but contributes to **no** sector-level news feature.
- **Beximco Pharmaceuticals (BXPHARMA) is not a panel stock.** It is masked before company matching, so it never tags BEXIMCO. Its articles can still receive the Pharmaceuticals *sector* tag through the sector keywords. BXPHARMA was **not** substituted into the panel and no stock was added.
- Bare "Beximco" tags BEXIMCO only when stock-market context is present; otherwise it is flagged for review.
- **Discrepancy noted:** plan v3 lists BEXIMCO's identity as "Open: to confirm". The Diversified label follows the execution instructions; the plan text should be updated to close that item.

### Model 1 dependency (Model 1 has not been modified)

Plan v3 says Model 1 uses sector-relative features ("return relative to sector" and "same-day average sector return"). In the panel as filed, BEXIMCO sits in the Pharmaceuticals group. Two consistent options:

1. **Keep Model 1 as is (recommended if Model 1 results are frozen).** Model 1's sector grouping is a price-based technical grouping. Model 2 then uses `analysis_sector` only for *news* sector features. Document in the thesis that BEXIMCO is in the Pharmaceuticals price group for Model 1 but excluded from news sector features.
2. **Make both models consistent.** Recompute the Pharmaceuticals sector averages without BEXIMCO (3 stocks: SQURPHARMA, RENATA, ACI), compute BEXIMCO's sector-relative features against the market (or drop them), then rerun Model 1 feature generation, training and evaluation on the **same** window and splits. Rerun order: sector-return features → Model 1 feature table → Model 1 training → Model 1 evaluation → comparison tables.

This choice belongs to the researcher or supervisor. Model 2 code reads `analysis_sector` and `in_sector_analysis` from the JSON, so either option works without a code change.

## 4. Ambiguity audit (summary; full rules in `config/ambiguous_terms.json`)

| Term | Main risk | Rule |
|---|---|---|
| GP | Grand Prix, MotoGP, GPH Ispat prefix | Upper-case, word-bounded, telecom/market context required; vetoes |
| Robi | Rabi ("Robi") crop season | "Robi Axiata" direct; bare form needs telecom/market context; crop veto |
| Square | Square Group, Hospitals, Textiles, square feet | Never bare: only Square Pharma names |
| ACI | ACI Formulations, Airports Council International | ACIFORMULA and Airports Council masked; business/market context required |
| City Bank | Citibank | "The City Bank" direct; else context required; Citibank masked |
| Prime Bank | Prime Bank Cricket Club | Club masked; sports-verb veto |
| Summit | the word "summit", other Summit companies | Only "Summit Power" (not "International") / SUMITPOWER |
| BSRM | BSRM Ltd vs BSRM Steels (two listed companies) | Only "BSRM Steel(s)"/BSRMSTEEL; bare BSRM is flagged, not tagged |
| Beximco / Beximco Pharmaceuticals | See §3 | See §3 |
| Renata, EXIM, Titas, Jamuna, Padma | Personal name, foreign Exim banks, gas field, rivers | Context or veto rules |
| Generic sector words | purchasing power, tear gas, river bank, edible oil | Never sufficient alone; second signal required (rules d–f) |

## 5. Tests

- `reports/step11/dictionary_test_report.csv`: **51 cases, 51 pass, 0 fail.** Columns: input, expected, actual, pass/fail, explanation. Fixture: `tests/fixtures/step11_cases.json`.
- `tests/test_tagging.py` also checks panel integrity: 18 tickers, BEXIMCO marked Diversified, no BXPHARMA in the panel.
- **Limitation:** the 51 cases are synthetic regression sentences I wrote to exercise each rule. They show that the rules behave as specified; they are **not** a measurement of precision on real articles. Real precision, recall and F1 come from the Step 15 human-labelled sample (`fe_pipeline.py annotate-eval`).

## 5b. Changes after the Step 14 pilot (dictionary `step11-1.1`)

- GP: the bare-alias veto now also rejects `e-GP` (electronic Government Procurement).
- BEXIMCO coreference guard: when Beximco Pharmaceuticals is named, a later bare "Beximco" usually refers back to it. BEXIMCO is then **not** tagged from the bare alias alone; the article is flagged `beximco_bare_alias_with_bxpharma_coreference` for human review. Explicit identity (Beximco Ltd, Beximco Limited, the BEXIMCO ticker, Bangladesh Export Import Company) still tags BEXIMCO.
- Sector tags from keyword rules are vetoed for foreign wire stories (body starts with a foreign dateline such as "FRANKFURT … (AFP):" and has no Bangladesh cue). Domestic BSS/UNB datelines are not affected.
- Relevance (`relevance-1.1`) adds `capital_market_news` (a Bangladesh exchange anchor plus a market term, or an IPO term plus a Bangladesh cue).
- The 51 regression cases still pass, and 9 pilot regression tests were added (`tests/test_pilot_regressions.py`).

## 6. Reproduce

```
.venv/Scripts/python.exe fe_pipeline.py dictionary
.venv/Scripts/python.exe fe_pipeline.py test
```
