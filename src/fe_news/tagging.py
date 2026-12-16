"""Company / sector / market tagging from the single authoritative dictionary.

Configuration: config/company_aliases.json, config/ambiguous_terms.json,
config/sector_keywords.json, config/market_keywords.json.

Pipeline for one article (headline + body):
  1. Non-panel look-alike entities (Beximco Pharma, ACI Formulations, BSRM Ltd,
     foreign Exim banks, Prime Bank Cricket Club, ...) are matched first and
     their spans masked so they can never fire a panel alias.
  2. Panel aliases are matched longest-first with alphanumeric word boundaries;
     each candidate passes veto regexes (neg_before / neg_after) and, where the
     dictionary requires it, a context check. Every rejection is recorded.
  3. Sectors: company-derived, or keyword evidence under the two-signal rule.
  4. Market-wide: Bangladesh exchange anchor + headline/core-term evidence.
  5. Macro flag (separate from market-wide).

Nothing here is sentiment.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Iterable

from . import load_json
from .textnorm import normalize_text

_B = r"(?<![A-Za-z0-9])"
_E = r"(?![A-Za-z0-9])"
DICTIONARY_FILES = ("company_aliases.json", "ambiguous_terms.json",
                    "sector_keywords.json", "market_keywords.json")


def term_regex(term: str, case_sensitive: bool) -> re.Pattern:
    """Word-bounded pattern; whitespace/hyphen between tokens is flexible."""
    tokens = [t for t in re.split(r"[\s\-]+", term.strip()) if t]
    body = r"[\s\-]+".join(re.escape(t) for t in tokens)
    return re.compile(_B + body + _E, 0 if case_sensitive else re.IGNORECASE)


def _auto_cs(term: str) -> bool:
    """Short all-caps tokens (DSE, IPO, SIM, API) are matched case-sensitively."""
    letters = re.sub(r"[^A-Za-z]", "", term)
    return bool(letters) and letters.isupper() and len(term) <= 6


@dataclass
class TermSet:
    """A list of terms compiled once; reports which distinct terms hit and where."""
    terms: list[tuple[str, re.Pattern]] = field(default_factory=list)

    @classmethod
    def build(cls, ci_terms: Iterable[str] = (), cs_terms: Iterable[str] = (),
              auto_case: bool = True) -> "TermSet":
        out = []
        for t in ci_terms:
            out.append((t, term_regex(t, auto_case and _auto_cs(t))))
        for t in cs_terms:
            out.append((t, term_regex(t, True)))
        # longest first so masking prefers the most specific phrase
        out.sort(key=lambda x: -len(x[0]))
        return cls(out)

    def find(self, text: str) -> list[tuple[str, int, int]]:
        hits = []
        for term, rx in self.terms:
            for m in rx.finditer(text):
                hits.append((term, m.start(), m.end()))
        return hits

    def distinct(self, text: str) -> set[str]:
        return {t for t, rx in self.terms if rx.search(text)}

    def any(self, text: str) -> bool:
        return any(rx.search(text) for _, rx in self.terms)


def mask_spans(text: str, spans: Iterable[tuple[int, int]], char: str = "\u0000") -> str:
    chars = list(text)
    for s, e in spans:
        for i in range(s, e):
            if chars[i] != "\n":
                chars[i] = char
    return "".join(chars)


class Tagger:
    """Authoritative tagger. Instantiate once (see get_tagger())."""

    def __init__(self) -> None:
        ca = load_json("company_aliases.json")
        amb = load_json("ambiguous_terms.json")
        sec = load_json("sector_keywords.json")
        mk = load_json("market_keywords.json")
        self.version = "|".join(d.get("_version", "?") for d in (ca, amb, sec, mk))
        self.companies = {c["ticker"]: c for c in ca["companies"]}
        self.window = int(ca.get("context_window", 350))
        universe = {t for ts in ca.get("universe", {}).values() for t in ts}
        if len(self.companies) != 12 or set(self.companies) != universe:
            raise ValueError(f"Panel must be exactly the approved 12-stock universe, found {sorted(self.companies)}")
        excluded = set(ca.get("excluded_tickers", []))
        if excluded & set(self.companies):
            raise ValueError(f"Excluded tickers present in the panel: {sorted(excluded & set(self.companies))}")

        # context groups (base + composite)
        base = {k: TermSet.build(v) for k, v in amb["context_groups"].items()}
        self.context_groups: dict[str, list[TermSet]] = {k: [v] for k, v in base.items()}
        for name, members in amb.get("composite_groups", {}).items():
            self.context_groups[name] = [base[m] for m in members]

        self.aliases = []
        for a in ca["aliases"]:
            if a["ticker"] not in self.companies:
                raise ValueError(f"Alias {a['alias']!r} maps to unknown ticker {a['ticker']!r}")
            for g in a.get("context") or []:
                if g not in self.context_groups:
                    raise ValueError(f"Unknown context group {g!r} for alias {a['alias']!r}")
            self.aliases.append({
                **a,
                "_rx": term_regex(a["alias"], a["match"] == "cs"),
                "_neg_before": re.compile(a["neg_before"]) if a.get("neg_before") else None,
                "_neg_after": re.compile(a["neg_after"]) if a.get("neg_after") else None,
            })
        self.aliases.sort(key=lambda a: -len(a["alias"]))
        self.non_panel = [{**n, "_rx": re.compile(n["pattern"])} for n in ca["non_panel_entities"]]
        self.non_panel_sector = {n["entity"]: n["sector"] for n in ca["non_panel_entities"] if n.get("sector")}

        self.business_ctx = TermSet.build(sec["business_context_terms"])
        self.sectors = {}
        for name, s in sec["sectors"].items():
            self.sectors[name] = {
                "strong": TermSet.build(s["strong_terms"], s.get("strong_terms_cs", [])),
                "generic": TermSet.build(s["generic_terms"], s.get("generic_terms_cs", [])),
                "exclude": TermSet.build(s.get("exclusion_phrases", []), auto_case=False),
            }
        self.anchors = TermSet.build(mk["bd_exchange_anchors"], mk.get("bd_exchange_anchors_cs", []))
        self.market_core = TermSet.build(mk["market_core_terms"], mk.get("market_core_terms_cs", []))
        self.foreign = TermSet.build(mk["foreign_market_terms"])
        self.macro = TermSet.build(mk["macro_terms"], mk.get("macro_terms_cs", []))
        self.bd_cues = TermSet.build(mk["bangladesh_cues"])
        self.nonfin_sections = set(mk.get("nonfinancial_sections", []))

    # ------------------------------------------------------------------ companies
    def _context_ok(self, groups: list[str], text: str, s: int, e: int, headline: str) -> tuple[bool, list[str]]:
        window = text[max(0, s - self.window): e + self.window]
        found_all = []
        for g in groups:
            hit = []
            for ts in self.context_groups[g]:
                for t, ts_s, ts_e in ts.find(window):
                    # the alias itself is not its own context
                    hit.append(t)
                for t in ts.distinct(headline):
                    hit.append(t)
            if not hit:
                return False, []
            found_all.extend(sorted(set(hit))[:5])
        return True, found_all

    def tag_companies(self, headline: str, body: str) -> dict:
        text = f"{headline}\n\n{body}" if body else headline
        hl_end = len(headline)
        non_panel, flags, mask = [], [], []
        for n in self.non_panel:
            for m in n["_rx"].finditer(text):
                non_panel.append({"entity": n["entity"], "text": m.group(0), "start": m.start()})
                mask.append((m.start(), m.end()))
                if n.get("review_flag"):
                    flags.append(n["review_flag"])
        masked = mask_spans(text, mask)

        consumed: list[tuple[int, int]] = []
        accepted, rejected = [], []
        for a in self.aliases:
            for m in a["_rx"].finditer(masked):
                s, e = m.start(), m.end()
                if any(s < ce and e > cs for cs, ce in consumed):
                    continue
                rec = {"ticker": a["ticker"], "alias": a["alias"], "matched": text[s:e],
                       "alias_type": a["alias_type"], "location": "headline" if s < hl_end else "body",
                       "start": s}
                before, after = text[max(0, s - 60): s], text[e: e + 60]
                if a["_neg_before"] is not None and a["_neg_before"].search(before):
                    rejected.append({**rec, "reason": "veto_before"}); continue
                if a["_neg_after"] is not None and a["_neg_after"].search(after):
                    rejected.append({**rec, "reason": "veto_after"}); continue
                ctx_terms: list[str] = []
                if a.get("context"):
                    ok, ctx_terms = self._context_ok(a["context"], text, s, e, headline)
                    if not ok:
                        rejected.append({**rec, "reason": "context_missing:" + "+".join(a["context"])})
                        continue
                consumed.append((s, e))
                line_start = text.rfind("\n", 0, s) + 1
                para_lead = bool(PARA_LEAD_RX.fullmatch(text[line_start:s])) or bool(SUBJECT_VERB_RX.match(text[e:e + 80]))
                accepted.append({**rec, "confidence": a["confidence"], "context_terms": ctx_terms,
                                 "para_lead": para_lead})

        by_ticker: dict[str, dict] = {}
        for r in accepted:
            t = by_ticker.setdefault(r["ticker"], {"ticker": r["ticker"], "mentions": 0, "in_headline": False,
                                                    "para_lead": False, "confidence": "medium", "aliases": set()})
            t["mentions"] += 1
            t["in_headline"] |= r["location"] == "headline"
            t["para_lead"] |= r["location"] == "body" and r["para_lead"]
            t["aliases"].add(r["alias"])
            if r["confidence"] == "high":
                t["confidence"] = "high"
        tags, secondary = [], []
        for t in sorted(by_ticker.values(), key=lambda x: (-x["in_headline"], -x["mentions"], x["ticker"])):
            t["aliases"] = sorted(t["aliases"])
            # universe12-2.1 (annotation 2026-12-16): a company is a STOCK-NEWS tag only when it is named in
            # the headline, mentioned at least twice, or leads a paragraph ("BD Welding: The company ...").
            # A single mid-paragraph mention (typically a market round-up list: "top turnover: X, Y, Z")
            # is kept as a secondary mention, not a stock tag.
            primary = t["in_headline"] or t["mentions"] >= 2 or t["para_lead"]
            t["strength"] = ("strong" if (t["in_headline"] or t["mentions"] >= 2 or t["confidence"] == "high")
                             else "weak")
            (tags if primary else secondary).append(t)
        # ambiguous references that never resolved to a tag
        for r in rejected:
            if r["ticker"] not in by_ticker:
                flags.append(f"unresolved_ambiguous:{r['ticker']}")
        return {"company_tags": [t["ticker"] for t in tags], "company_detail": tags,
                "company_mentions_secondary": [t["ticker"] for t in secondary], "company_secondary_detail": secondary,
                "company_rejected": rejected, "non_panel_entities": non_panel,
                "review_flags": sorted(set(flags))}

    # ------------------------------------------------------------------ sectors
    def tag_sectors(self, headline: str, body: str, company_tags: list[str],
                    non_panel: list[dict] | None = None) -> dict:
        text = f"{headline}\n\n{body}" if body else headline
        hl_end = len(headline)
        has_business = self.business_ctx.any(text)
        foreign_wire = bool(FOREIGN_WIRE_RX.match(body or "")) and not self.bd_cues.any(text)
        out, evidence = [], {}
        company_sectors = {}
        for t in company_tags:
            c = self.companies[t]
            if c["in_sector_analysis"]:
                company_sectors.setdefault(c["analysis_sector"], []).append(t)
        # peer companies outside the universe (sector-level evidence only, never a stock tag)
        peer_sectors: dict[str, list[str]] = {}
        starts_by_entity: dict[str, list[int]] = {}
        for n in non_panel or []:
            starts_by_entity.setdefault(n["entity"], []).append(n["start"])
        for ent, starts in starts_by_entity.items():
            sec_name = self.non_panel_sector.get(ent)
            if sec_name and sec_name in self.sectors and (min(starts) < hl_end or len(starts) >= 2):
                peer_sectors.setdefault(sec_name, []).append(ent)
        for name, s in self.sectors.items():
            ex_spans = [(a, b) for _, a, b in s["exclude"].find(text)]
            t1 = mask_spans(text, ex_spans)
            strong_hits = s["strong"].find(t1)
            t2 = mask_spans(t1, [(a, b) for _, a, b in strong_hits])
            generic_hits = s["generic"].find(t2)
            strong_distinct = {h[0].lower() for h in strong_hits}
            strong_in_hl = any(a < hl_end for _, a, _ in strong_hits)
            generic_distinct = {h[0].lower() for h in generic_hits}
            rule, conf = None, None
            if name in company_sectors:
                rule, conf = "company_tag", "high"
            elif name in peer_sectors:
                rule, conf = "non_panel_peer_company", "medium"
            elif strong_in_hl:
                rule, conf = "strong_in_headline", "high"
            elif len(strong_distinct) >= 2:
                rule, conf = "two_strong_terms", "high"
            elif strong_distinct and generic_distinct:
                rule, conf = "strong_plus_generic", "medium"
            elif len(generic_distinct) >= 2 and len(generic_hits) >= 3 and has_business:
                rule, conf = "generic_two_signal_with_business_context", "low"
            elif strong_distinct:
                # one specific multi-word phrase in the body (not a generic word)
                rule, conf = "single_strong_term_body", "low"
            if rule and rule != "company_tag" and foreign_wire:
                # Step 14 pilot: foreign wire stories (e.g. "FRANKFURT (AFP): Volkswagen ...") carry
                # sector vocabulary but say nothing about Bangladeshi companies.
                evidence[name] = {"rule": "vetoed_foreign_wire_no_bangladesh_cue", "would_be_rule": rule, "confidence": None,
                                  "strong": sorted(strong_distinct)[:8], "generic": sorted(generic_distinct)[:8],
                                  "generic_hits": len(generic_hits)}
                continue
            if rule:
                out.append(name)
                evidence[name] = {"rule": rule, "confidence": conf,
                                  "companies": company_sectors.get(name, []),
                                  "peer_entities": peer_sectors.get(name, []),
                                  "strong": sorted(strong_distinct)[:8],
                                  "generic": sorted(generic_distinct)[:8],
                                  "generic_hits": len(generic_hits)}
            elif strong_distinct or generic_distinct:
                evidence[name] = {"rule": "below_threshold", "confidence": None,
                                  "strong": sorted(strong_distinct)[:8],
                                  "generic": sorted(generic_distinct)[:8],
                                  "generic_hits": len(generic_hits)}
        return {"sector_tags": out, "sector_evidence": evidence}

    # ------------------------------------------------------------------ market
    def tag_market(self, headline: str, body: str) -> dict:
        text = f"{headline}\n\n{body}" if body else headline
        anchors = self.anchors.distinct(text)
        anchors_hl = self.anchors.distinct(headline)
        core = self.market_core.distinct(text)
        core_hl = self.market_core.distinct(headline)
        foreign = self.foreign.distinct(text)
        foreign_hl = self.foreign.distinct(headline)
        reason = None
        if anchors and (anchors_hl or core_hl):
            reason = "anchor_and_headline_market_term"
        elif anchors and len(core) >= 3:
            reason = "anchor_and_three_core_terms"
        if reason and foreign and not anchors_hl:
            n_foreign = sum(len(rx.findall(text)) for t, rx in self.foreign.terms if t in foreign)
            n_anchor = sum(len(rx.findall(text)) for t, rx in self.anchors.terms if t in anchors)
            if foreign_hl or n_foreign > n_anchor:
                reason = None
                foreign_veto = True
            else:
                foreign_veto = False
        else:
            foreign_veto = False
        macro = self.macro.distinct(text)
        bd = self.bd_cues.any(text)
        return {"market_wide": reason is not None, "market_reason": reason or ("foreign_market_dominant" if foreign_veto else None),
                "market_anchors": sorted(anchors), "market_core_terms": sorted(core)[:10],
                "foreign_market_terms": sorted(foreign),
                "macro_flag": bool(bd and len(macro) >= 2), "macro_terms": sorted(macro)[:10],
                "bangladesh_cue": bd}

    @staticmethod
    def _sector_precision_filter(sec: dict, market_wide: bool) -> dict:
        """universe12-2.1 (AI-adjudicated annotation, 2026-12-16; reports/CLASSIFICATION_FINDINGS.md):
        * low-confidence rules (generic two-signal; single strong term in the body) produced 63 false and
          6 true sector tags -> recorded as evidence only, not tagged;
        * strong_plus_generic needs >= 3 generic hits;
        * in market-wide round-ups only company / headline / peer-company evidence makes a sector tag
          (sector words in index commentary are not sector news)."""
        keep, ev = [], dict(sec["sector_evidence"])
        for name in sec["sector_tags"]:
            e = dict(ev[name])
            rule = e.get("rule")
            why = None
            if rule in ("generic_two_signal_with_business_context", "single_strong_term_body"):
                why = "low_confidence_rule_not_tagged"
            elif rule == "strong_plus_generic" and e.get("generic_hits", 0) < 3:
                why = "strong_plus_generic_below_3_generic_hits"
            elif market_wide and rule not in ("company_tag", "strong_in_headline", "non_panel_peer_company"):
                why = "market_roundup_sector_mention"
            if why:
                ev[name] = {**e, "rule": why, "would_be_rule": rule, "confidence": None}
            else:
                keep.append(name)
        return {"sector_tags": keep, "sector_evidence": ev}

    @staticmethod
    def _beximco_coreference_guard(comp: dict) -> dict:
        """Step 14 pilot: after 'Beximco Pharmaceuticals' is named, FE writes plain 'Beximco' for the pharma
        company ("Beximco's profit declined"). If BEXIMCO was matched only through the bare alias while
        BXPHARMA is present, the tag is withdrawn and flagged for human review (identity trap, plan v3)."""
        if "BEXIMCO" not in comp["company_tags"]:
            return comp
        bx = any(n.get("entity") == "BXPHARMA" for n in comp.get("non_panel_entities", []))
        det = next((d for d in comp["company_detail"] if d["ticker"] == "BEXIMCO"), None)
        if bx and det is not None and set(det.get("aliases", [])) <= {"Beximco"}:   # bare title-case alias only (not the BEXIMCO ticker)
            comp = dict(comp)
            comp["company_tags"] = [t for t in comp["company_tags"] if t != "BEXIMCO"]
            comp["company_detail"] = [d for d in comp["company_detail"] if d["ticker"] != "BEXIMCO"]
            comp["review_flags"] = list(comp.get("review_flags", [])) + ["beximco_bare_alias_with_bxpharma_coreference"]
        return comp

    # ------------------------------------------------------------------ all
    def tag(self, headline: str, body: str = "", section: str | None = None) -> dict:
        headline = normalize_text(headline)
        body = normalize_text(body)
        comp = self.tag_companies(headline, body)
        comp = self._beximco_coreference_guard(comp)
        sec = self.tag_sectors(headline, body, comp["company_tags"], comp.get("non_panel_entities"))
        mkt = self.tag_market(headline, body)
        sec = self._sector_precision_filter(sec, mkt["market_wide"])
        result = {**comp, **sec, **mkt, "dictionary_version": self.version}
        from .relevance import assess_relevance  # local import avoids a cycle
        result.update(assess_relevance(result, section, self.nonfin_sections))
        return result


# A mention "leads a paragraph" when only whitespace, an article or a bullet precedes it on its line.
PARA_LEAD_RX = re.compile(r"[\s\-\u2022*]*(?:The\s+)?", re.IGNORECASE)

# ... or when the company is the grammatical subject of a reporting / corporate-action verb ("Titas Gas said").
SUBJECT_VERB_RX = re.compile(
    r"(?:\s+(?:Ltd|Limited|PLC|Company|Co))?\.?\s*(?:\([^)]{1,40}\)\s*)?\s+(?:has|have|had|will|would|said|says|posted|"
    r"reported|reports|declared|recommended|announced|informed|approved|disbursed|signed|launched|opened|plans|"
    r"decided|raised|cut|earned|incurred|logged|registered|issued|received|won|got|sought|seeks)\b")

# Foreign wire dateline at the start of the body: "FRANKFURT, Germany, July 11 (AFP):".
# Domestic agencies (BSS, UNB) are not foreign wires.
FOREIGN_WIRE_RX = re.compile(
    r"^\s*[A-Z][A-Za-z .'-]{1,40}(?:,\s*[A-Za-z .'-]{2,30}){0,2},?\s+[A-Z][a-z]{2,8}\.?\s+\d{1,2}\s*"
    r"\((?:AFP|Reuters|AP|Xinhua|Bloomberg|IANS|PTI|ANI|dpa|DPA|Kyodo|Bernama|Anadolu|Sputnik|TASS|EFE)\)")


@lru_cache(maxsize=1)
def get_tagger() -> Tagger:
    return Tagger()
