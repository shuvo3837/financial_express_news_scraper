"""Export the authoritative dictionary (config/*.json) to the human-readable
mapping deliverables:

  mappings/stock_mapping.csv       one row per universe stock (+ excluded tickers, flagged)
  mappings/keyword_dictionary.csv  one row per alias / sector term / market term / veto entity

The CSVs are DERIVED files: edit config/*.json, then re-run
`fe_pipeline.py export-mappings`. The tagger never reads the CSVs.
"""

from __future__ import annotations

import csv
from pathlib import Path

from . import load_json, project_path

STOCK_COLS = ["ticker", "company_name", "sector", "in_universe", "status", "aliases_ci", "aliases_cs",
              "ambiguous_aliases", "context_required_aliases", "veto_rules", "non_panel_lookalikes", "notes",
              "dictionary_version"]
KW_COLS = ["term", "term_type", "maps_to", "level", "match_rule", "ambiguity", "context_required",
           "neg_before", "neg_after", "confidence", "notes", "dictionary_version"]


def export(out_dir: Path | None = None) -> dict:
    out_dir = out_dir or project_path("mappings")
    out_dir.mkdir(parents=True, exist_ok=True)
    ca = load_json("company_aliases.json")
    sec = load_json("sector_keywords.json")
    mk = load_json("market_keywords.json")
    ver = ca.get("_version", "?")
    lookalikes: dict[str, list[str]] = {}
    hints = {"SQURPHARMA": "SQUARE_OTHER", "ACI": "ACIFORMULA|AIRPORTS_COUNCIL", "BSRMSTEEL": "BSRMLTD|BSRM_BARE",
             "JAMUNAOIL": "JAMUNA_OTHER", "PADMAOIL": "PADMA_OTHER", "PRIMEBANK": "PRIME_BANK_CLUB",
             "TITASGAS": "TITAS_FIELD", "RENATA": "RENATA_PERSON", "CITYBANK": "CITIBANK"}
    for t, h in hints.items():
        lookalikes[t] = [n["entity"] for n in ca["non_panel_entities"] if n["entity"] in h.split("|")]

    rows = []
    for c in ca["companies"]:
        al = [a for a in ca["aliases"] if a["ticker"] == c["ticker"]]
        rows.append({
            "ticker": c["ticker"], "company_name": c["name"], "sector": c["analysis_sector"], "in_universe": True,
            "status": "approved_12_stock_universe",
            "aliases_ci": "; ".join(a["alias"] for a in al if a["match"] == "ci"),
            "aliases_cs": "; ".join(a["alias"] for a in al if a["match"] == "cs"),
            "ambiguous_aliases": "; ".join(a["alias"] for a in al if a.get("ambiguity") == "ambiguous"),
            "context_required_aliases": "; ".join(f"{a['alias']} [{'+'.join(a['context'])}]" for a in al if a.get("context")),
            "veto_rules": "; ".join(f"{a['alias']}: " + " / ".join(x for x in (a.get("neg_before"), a.get("neg_after")) if x)
                                    for a in al if a.get("neg_before") or a.get("neg_after")),
            "non_panel_lookalikes": "; ".join(lookalikes.get(c["ticker"], [])),
            "notes": " ".join(a.get("notes", "") for a in al if a.get("notes")).strip(),
            "dictionary_version": ver,
        })
    for t in ca.get("excluded_tickers", []):
        ent = next((n for n in ca["non_panel_entities"] if n["entity"] == f"EXCLUDED_{t}"), None)
        rows.append({"ticker": t, "company_name": ent["label"] if ent else "", "sector": ent.get("sector", "") if ent else "",
                     "in_universe": False, "status": "EXCLUDED (old 18-stock panel; never tagged)",
                     "aliases_ci": "", "aliases_cs": "", "ambiguous_aliases": "", "context_required_aliases": "",
                     "veto_rules": "", "non_panel_lookalikes": f"EXCLUDED_{t}",
                     "notes": "Recorded as a non-panel entity only. If 'sector' is set, a headline or repeated mention gives "
                              "sector-level evidence (non_panel_peer_company), never a stock tag.",
                     "dictionary_version": ver})
    with open(out_dir / "stock_mapping.csv", "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, STOCK_COLS)
        w.writeheader()
        w.writerows(rows)

    kw = []
    for a in ca["aliases"]:
        c = next(x for x in ca["companies"] if x["ticker"] == a["ticker"])
        kw.append({"term": a["alias"], "term_type": f"company_alias:{a['alias_type']}", "maps_to": a["ticker"],
                   "level": "stock", "match_rule": "case-sensitive" if a["match"] == "cs" else "case-insensitive",
                   "ambiguity": a.get("ambiguity", ""), "context_required": "+".join(a.get("context") or []),
                   "neg_before": a.get("neg_before", ""), "neg_after": a.get("neg_after", ""),
                   "confidence": a.get("confidence", ""), "notes": f"sector={c['analysis_sector']}. " + a.get("notes", ""),
                   "dictionary_version": ver})
    for n in ca["non_panel_entities"]:
        kw.append({"term": n["pattern"], "term_type": "non_panel_entity_regex", "maps_to": n["entity"],
                   "level": "veto_mask" + (f"+sector_peer:{n['sector']}" if n.get("sector") else ""),
                   "match_rule": "regex", "ambiguity": "", "context_required": "", "neg_before": "", "neg_after": "",
                   "confidence": "", "notes": n["label"] + (f"; review_flag={n['review_flag']}" if n.get("review_flag") else ""),
                   "dictionary_version": ver})
    for name, s in sec["sectors"].items():
        for kind, key, rule in (("sector_strong", "strong_terms", "case-insensitive"),
                                ("sector_strong", "strong_terms_cs", "case-sensitive"),
                                ("sector_generic", "generic_terms", "case-insensitive"),
                                ("sector_generic", "generic_terms_cs", "case-sensitive"),
                                ("sector_exclusion_phrase", "exclusion_phrases", "case-insensitive (masked before counting)")):
            for t in s.get(key, []):
                kw.append({"term": t, "term_type": kind, "maps_to": name, "level": "sector", "match_rule": rule,
                           "ambiguity": "generic" if kind == "sector_generic" else "", "context_required": "",
                           "neg_before": "", "neg_after": "", "confidence": "",
                           "notes": "generic terms never suffice alone (two-signal rule)" if kind == "sector_generic" else "",
                           "dictionary_version": sec.get("_version", "?")})
    for key, kind in (("bd_exchange_anchors", "market_anchor"), ("bd_exchange_anchors_cs", "market_anchor"),
                      ("market_core_terms", "market_core"), ("market_core_terms_cs", "market_core"),
                      ("foreign_market_terms", "foreign_market_veto"), ("macro_terms", "macro"),
                      ("macro_terms_cs", "macro"), ("bangladesh_cues", "bangladesh_cue")):
        for t in mk.get(key, []):
            kw.append({"term": t, "term_type": kind, "maps_to": "MARKET" if kind != "macro" else "MACRO",
                       "level": "market" if kind != "macro" else "macro",
                       "match_rule": "case-sensitive" if key.endswith("_cs") else "case-insensitive",
                       "ambiguity": "", "context_required": "", "neg_before": "", "neg_after": "", "confidence": "",
                       "notes": "", "dictionary_version": mk.get("_version", "?")})
    with open(out_dir / "keyword_dictionary.csv", "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, KW_COLS)
        w.writeheader()
        w.writerows(kw)
    return {"stock_rows": len(rows), "keyword_rows": len(kw), "out_dir": str(out_dir)}
