"""Step 11: run dictionary validation cases and write the inspectable CSV report."""

from __future__ import annotations

import csv
import json
from pathlib import Path

from . import PROJECT_ROOT
from .tagging import get_tagger

CASES = PROJECT_ROOT / "tests" / "fixtures" / "step11_cases.json"


def evaluate_case(case: dict) -> dict:
    r = get_tagger().tag(case["headline"], case["body"])
    got_c = sorted(r["company_tags"])
    exp_c = sorted(case["expected_companies"])
    problems = []
    if got_c != exp_c:
        problems.append(f"companies expected {exp_c} got {got_c}")
    if case.get("expected_sectors") is not None and sorted(r["sector_tags"]) != sorted(case["expected_sectors"]):
        problems.append(f"sectors expected {sorted(case['expected_sectors'])} got {sorted(r['sector_tags'])}")
    if case.get("expected_market") is not None and bool(r["market_wide"]) != bool(case["expected_market"]):
        problems.append(f"market expected {case['expected_market']} got {r['market_wide']}")
    return {
        "case_id": case["id"], "category": case["category"],
        "input_headline": case["headline"], "input_article_text": case["body"],
        "expected_company_tags": ";".join(exp_c),
        "expected_sector_tags": "(not checked)" if case.get("expected_sectors") is None else ";".join(sorted(case["expected_sectors"])),
        "expected_market_wide": "(not checked)" if case.get("expected_market") is None else str(bool(case["expected_market"])),
        "actual_company_tags": ";".join(got_c), "actual_sector_tags": ";".join(sorted(r["sector_tags"])),
        "actual_market_wide": str(bool(r["market_wide"])),
        "actual_review_flags": ";".join(r["review_flags"]),
        "vetoed_matches": ";".join(f"{x['alias']}:{x['reason']}" for x in r["company_rejected"]),
        "financial_relevance": r["financial_relevance"],
        "pass_fail": "PASS" if not problems else "FAIL",
        "failure_detail": " | ".join(problems), "explanation": case["explanation"],
    }


def run(out_csv: Path | None = None) -> list[dict]:
    cases = json.loads(CASES.read_text(encoding="utf-8"))["cases"]
    rows = [evaluate_case(c) for c in cases]
    if out_csv:
        out_csv.parent.mkdir(parents=True, exist_ok=True)
        with open(out_csv, "w", newline="", encoding="utf-8-sig") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
    return rows


def write_mapping_table(out_csv: Path) -> int:
    """Company / sector / alias mapping table (one row per alias)."""
    from . import load_json
    ca = load_json("company_aliases.json")
    comp = {c["ticker"]: c for c in ca["companies"]}
    rows = []
    for a in ca["aliases"]:
        c = comp[a["ticker"]]
        rows.append({
            "canonical_ticker": a["ticker"], "company_name": c["name"],
            "panel_sector_as_filed": c["panel_sector"], "analysis_sector": c["analysis_sector"],
            "in_sector_analysis": c["in_sector_analysis"], "alias": a["alias"],
            "alias_type": a["alias_type"],
            "matching_rule": {"ci": "case-insensitive word-boundary", "cs": "case-sensitive word-boundary"}[a["match"]],
            "ambiguity_status": a["ambiguity"],
            "context_requirement": "+".join(a.get("context") or []) or "none",
            "veto_before": a.get("neg_before", ""), "veto_after": a.get("neg_after", ""),
            "confidence": a["confidence"], "notes": a.get("notes", ""),
        })
    for n in ca["non_panel_entities"]:
        rows.append({"canonical_ticker": f"NON_PANEL:{n['entity']}", "company_name": n["label"],
                     "panel_sector_as_filed": "", "analysis_sector": "", "in_sector_analysis": False,
                     "alias": n["pattern"], "alias_type": "non_panel_mask", "matching_rule": "regex (masked before panel matching)",
                     "ambiguity_status": "blocker", "context_requirement": "none", "veto_before": "", "veto_after": "",
                     "confidence": "", "notes": f"review_flag={n.get('review_flag')}"})
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    with open(out_csv, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    return len(rows)
