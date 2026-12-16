# Stock mapping methodology (12-stock universe)

Version `universe12-2.1`, 2026-12-16. **Authoritative source:** `config/company_aliases.json`, `config/ambiguous_terms.json`, `config/sector_keywords.json` and `config/market_keywords.json`. The CSV deliverables are *generated* from these files by `fe_pipeline.py export-mappings`:

- `mappings/stock_mapping.csv`: one row per universe stock, plus the 6 excluded tickers flagged `in_universe=False`.
- `mappings/keyword_dictionary.csv`: 661 rows covering company aliases, look-alike veto regexes, sector strong/generic/exclusion terms, market anchors and macro terms.

Code: `src/fe_news/tagging.py`. Tests: `tests/test_tagging.py`, `tests/test_pilot_regressions.py`, and the 51-case fixture `tests/fixtures/step11_cases.json` (51/51 pass; report in `reports/step11/dictionary_test_report.csv`).

## 1. Universe

| Sector | Ticker | Company | Aliases that tag (case rule) |
|---|---|---|---|
| Banking | BRACBANK | BRAC Bank PLC | "BRAC Bank" (ci), BRACBANK (cs). Bare "BRAC" (the NGO) never matches. |
| Banking | CITYBANK | The City Bank PLC | "The City Bank" (ci); "City Bank" (ci, **needs business/market context**, vetoed after New York/National/Commercial/…); CITYBANK |
| Banking | PRIMEBANK | Prime Bank PLC | "Prime Bank" (ci, vetoed before cricket/club/won/beat…); PRIMEBANK |
| Pharmaceuticals | SQURPHARMA | Square Pharmaceuticals PLC | "Square Pharmaceuticals", "Square Pharma", SQURPHARMA. Bare "Square" never matches. |
| Pharmaceuticals | RENATA | Renata PLC | "Renata Limited/Ltd/PLC"; bare "Renata" (cs, **needs pharma/business/market context**, vetoed before a capitalised surname); RENATA (cs, market context) |
| Pharmaceuticals | ACI | Advanced Chemical Industries PLC | legal names; "ACI" (upper-case only, **needs business/market context**). ACI Formulations and Airports Council International are masked first. |
| Fuel & Power | JAMUNAOIL | Jamuna Oil Company Ltd | "Jamuna Oil", JAMUNAOIL. Bare "Jamuna" never matches. |
| Fuel & Power | PADMAOIL | Padma Oil Company Ltd | "Padma Oil", PADMAOIL. Bare "Padma" never matches. |
| Fuel & Power | TITASGAS | Titas Gas T&D PLC | legal names, "Titas Gas T&D", "Titas Gas" (vetoed before field/well); bare "Titas" (cs, **needs gas-utility context**); TITASGAS |
| Engineering | AFTABAUTO | Aftab Automobiles Ltd | "Aftab Automobiles", AFTABAUTO. Bare "Aftab" (a personal name) never matches. |
| Engineering | BDWELDING | Bangladesh Welding Electrodes Ltd | legal name, "BD Welding (Electrodes)", BDWELDING |
| Engineering | BSRMSTEEL | BSRM Steels Ltd | "BSRM Steels", "BSRM Steel" (not "… Mills"), BSRMSTEEL. Bare "BSRM", BSRM Ltd and BSRM Group are **flagged `bsrm_ambiguous`, not tagged**. |

**Excluded** (never tagged; recorded as `EXCLUDED_*` non-panel entities): EXIMBANK, BEXIMCO, SUMITPOWER, GPHISPAT, GP, ROBI.

## 2. Matching rules (in order)

1. **Text normalisation:** Unicode NFKC, curly quotes, whitespace (`textnorm.py`).
2. **Look-alike masking:** non-panel entity regexes are matched first and their spans masked, so a panel alias cannot fire inside them. Examples: Square Hospitals/Textiles/Group, Jamuna Bank/TV/Bridge, Padma Bridge/Bank, Prime Bank Cricket Club, Citibank, the Titas gas field and river, Renata Lok-Dessallien, Airports Council International, and foreign Exim banks.
3. **Alias matching:** longest alias first, with alphanumeric word boundaries, so "GPH" never matches "GP" and "Citibank" never matches "City Bank". `ci` aliases are case-insensitive; `cs` aliases (tickers, short names) are case-sensitive.
4. **Veto regexes:** `neg_before`/`neg_after` look 60 characters around the match. A hit rejects the match, and the rejection is logged in `company_rejected`.
5. **Context requirement:** an ambiguous alias is accepted only if a term from its context group occurs within ±350 characters, or in the headline.
6. **Primary-subject rule (v2.1, DECISION_LOG D-10):** a matched company goes into `company_tags`/`tickers` only if it is a primary subject of the article. That is one of:
   - it is named in the headline;
   - it is mentioned ≥ 2 times;
   - it opens a paragraph (optionally after "The"/a bullet);
   - its name is directly followed by a reporting verb (has, said, posted, reported, declared, announced, informed, …), after an optional "Ltd/PLC/Company" or a parenthesis.

   Every other match is recorded in `company_mentions_secondary` and `company_secondary_detail` and is **not tagged**. Example: one name in a list of top gainers.
7. **Strength:** a tag is `strong` if it appears in the headline, has ≥ 2 mentions or uses a high-confidence alias; otherwise it is `weak`. Weak tags lower relevance confidence.

## 3. Sector, market and macro levels (kept separate)

- **Sector tag**, from any of these rules: (a) a tagged universe company of that sector; (b) a **peer non-universe company** of that sector in the headline or mentioned ≥ 2 times (rule `non_panel_peer_company`, DECISION_LOG D-02); (c) a sector strong term in the headline; (d) ≥ 2 distinct strong terms; (e) strong + generic terms; (f) ≥ 2 generic terms, ≥ 3 hits and business context (low confidence).

  **Precision filter (v2.1):** rule (f), a single strong term in the body only, and strong + generic with fewer than 3 generic hits do **not** produce a sector tag. Their result is kept in the evidence as `would_be_rule`. Inside a market-wide round-up, only rules (a), (b) and a strong term in the headline survive, because round-ups mention many sectors in passing. Exclusion phrases ("purchasing power", "tear gas", "river bank", "edible oil", "drug trafficking", …) are masked before counting. Foreign wire stories with no Bangladesh cue get no sector tag.
- **Market-wide:** requires a Bangladesh exchange anchor (DSE, CSE, BSEC, DSEX, …) **and** a market term in the headline, or ≥ 3 distinct market-core terms. It is vetoed when foreign-market terms dominate. A company disclosure that cites the DSE once is not market-wide.
- **Macro flag:** a Bangladesh cue and ≥ 2 macro terms.
- **Never** is a market-wide or macro article copied to the 12 stocks (D-03).

## 4. Why these choices

Every ambiguous alias was audited (`config/ambiguous_terms.json` → `ambiguity_audit`). Rules were added only when a concrete false positive or false negative was observed. Each has a regression test, for example e-GP vs GP, Beximco coreference, AFP wire stories and IPO relevance (`reports/step14/pilot_quality_report.md` §2).

## 5. Measured quality

Development sample, 171 articles. These are the rules' design data, so the numbers are optimistic:

| Tagging | Version | Precision | Recall | F1 |
|---|---|---|---|---|
| Company | v2.0 | 0.468 | 0.935 | 0.624 |
| Company | v2.1 | 0.750 | 0.774 | 0.762 |
| Sector | v2.0 | 0.327 | 0.931 | 0.484 |
| Sector | v2.1 | 0.667 | 0.759 | 0.710 |

Held-out results are in `reports/CLASSIFICATION_FINDINGS.md`. The labels come from two independent AI passes with AI adjudication, **not human annotators** (D-09).

## 6. Known limits

- Company mentions inside images or tables are not seen.
- Pronoun references ("the bank said") are not resolved. Tagging is mention-based. A company named once in the middle of an article about something else is deliberately not tagged (v2.1). Such a mention can still be useful: it is recoverable from `company_mentions_secondary`.
- Subsidiaries are tagged as the parent only for ACI (ACI Motors, ACI Logistics, …). bKash is **not** tagged BRACBANK.
- Historical names: the universe companies kept their names through 2012–2026, apart from the suffix change from "Limited" to "PLC" (both covered). A new historical alias needs a dictionary version bump and a regression case.
