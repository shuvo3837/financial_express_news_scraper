import json
import unittest

from fe_news import load_json
from fe_news.dictionary_validation import CASES, evaluate_case
from fe_news.tagging import get_tagger


class TestDictionaryIntegrity(unittest.TestCase):
    def test_panel_is_exactly_the_plan_panel(self):
        comp = load_json("company_aliases.json")["companies"]
        panel = {   # approved 12-stock universe (2026-12-16)
            "Banking": {"BRACBANK", "CITYBANK", "PRIMEBANK"},
            "Pharmaceuticals": {"SQURPHARMA", "RENATA", "ACI"},
            "Fuel & Power": {"JAMUNAOIL", "PADMAOIL", "TITASGAS"},
            "Engineering": {"AFTABAUTO", "BDWELDING", "BSRMSTEEL"},
        }
        got = {}
        for c in comp:
            got.setdefault(c["panel_sector"], set()).add(c["ticker"])
        self.assertEqual(got, panel)
        self.assertNotIn("BXPHARMA", {c["ticker"] for c in comp})

    def test_excluded_tickers_absent(self):
        ca = load_json("company_aliases.json")
        excluded = {"EXIMBANK", "BEXIMCO", "SUMITPOWER", "GPHISPAT", "GP", "ROBI"}
        self.assertEqual(set(ca["excluded_tickers"]), excluded)
        self.assertFalse(excluded & {c["ticker"] for c in ca["companies"]})
        self.assertFalse(excluded & {a["ticker"] for a in ca["aliases"]})
        self.assertTrue(all(c["in_sector_analysis"] for c in ca["companies"]))
        self.assertNotIn("Telecommunication", load_json("sector_keywords.json")["sectors"])

    def test_every_ticker_has_an_alias(self):
        ca = load_json("company_aliases.json")
        tickers = {c["ticker"] for c in ca["companies"]}
        self.assertEqual(tickers, {a["ticker"] for a in ca["aliases"]})

    def test_plan_ambiguity_list_is_audited(self):
        audited = {a["term"] for a in load_json("ambiguous_terms.json")["ambiguity_audit"]}
        for t in ["GP", "Robi", "Square", "ACI", "City Bank", "Prime Bank", "Summit", "BSRM", "Beximco",
                  "Beximco Pharmaceuticals"]:
            self.assertIn(t, audited)

    def test_tagger_loads(self):
        self.assertEqual(len(get_tagger().companies), 12)


class TestDictionaryCases(unittest.TestCase):
    pass


def _make(case):
    def t(self):
        r = evaluate_case(case)
        self.assertEqual(r["pass_fail"], "PASS", f"{case['id']} ({case['category']}): {r['failure_detail']}")
    return t


for _c in json.loads(CASES.read_text(encoding="utf-8"))["cases"]:
    setattr(TestDictionaryCases, f"test_{_c['id']}_{_c['category']}", _make(_c))


class TestTaggingBehaviour(unittest.TestCase):
    def test_excluded_companies_never_tagged(self):
        r = get_tagger().tag("GPH Ispat, Grameenphone, Robi Axiata, EXIM Bank, Summit Power and Beximco Ltd results",
                             "GPHISPAT, GP, ROBI, EXIMBANK, SUMITPOWER and BEXIMCO shares rose on the DSE.")
        self.assertEqual(r["company_tags"], [])
        ents = {n["entity"] for n in r["non_panel_entities"]}
        self.assertTrue({"EXCLUDED_GPHISPAT", "EXCLUDED_GP", "EXCLUDED_ROBI", "EXCLUDED_EXIMBANK",
                         "EXCLUDED_SUMITPOWER", "EXCLUDED_BEXIMCO"} <= ents)

    def test_relevance_is_not_sentiment(self):
        r = get_tagger().tag("Stocks plunge", "DSEX of the Dhaka Stock Exchange plunged as investors panicked.")
        self.assertNotIn("sentiment", " ".join(r.keys()))
        self.assertEqual(r["financial_relevance"], "relevant")

    def test_rejections_are_recorded(self):
        r = get_tagger().tag("Prime Bank clinch title", "Prime Bank won the league.")
        self.assertTrue(any(x["ticker"] == "PRIMEBANK" for x in r["company_rejected"]))


if __name__ == "__main__":
    unittest.main()
