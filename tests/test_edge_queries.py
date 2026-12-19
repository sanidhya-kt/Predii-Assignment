"""Live regression cases. Expected answers were read from the original manual."""
from dataclasses import asdict
import os
import unittest

from vehicle_specs.services.extraction import extract
from vehicle_specs.services.search import retrieve


# The reference page is diagnostic: another page may repeat the correct fact.
CASES = [
    ("front guide pins", "Torque for front brake caliper guide pin bolts?", 636,
     {("37", "Nm")}, "guide pin", "front"),
    ("rear guide pins", "Torque for rear brake caliper guide pin bolts?", 652,
     {("33", "Nm")}, "guide pin", "rear"),
    ("unit abbreviation", "RWD brake disc shield bolts torque in lb-in?", 24,
     {("150", "lb-in")}, "shield", ""),
    ("unit paraphrase", "How many inch-pounds for the RWD brake disc shield bolts?", 24,
     {("150", "lb-in")}, "shield", ""),
    ("decimal", "TPMS valve stem sensor screw torque in Nm?", 140,
     {("1.5", "Nm")}, "sensor", ""),
    ("alternate capacity unit", "How many pints of lubricant fill the Ford 8.8-inch rear axle?", 258,
     {("6", "pt")}, "lubricant", "8.8"),
    ("variants", "What are the 4WD stabilizer bar link nut torques, including all variants?", 59,
     {("70", "Nm"), ("80", "Nm")}, "link", "4wd"),
    ("missing part number", "What is the standalone part number for the TBC module electrical connector, excluding the harness?", 851,
     set(), "", ""),
    ("unsupported model", "Torque for the brake caliper guide pin bolts on a 2023 Tesla Model Y?", None,
     set(), "", ""),
]


def canonical(value):
    try:
        return str(float(value))
    except ValueError:
        return value


@unittest.skipUnless(os.getenv("VEHICLE_SPECS_LIVE") == "1", "requires the manual index and Ollama")
class EdgeQueries(unittest.TestCase):
    def test_manual_answers(self):
        for name, query, page, expected, component, qualifier in CASES:
            with self.subTest(case=name):
                passages = retrieve(query)
                outcome = asdict(extract(query, passages))
                self.assertEqual(outcome["status"], "answered" if expected else "insufficient_evidence")
                rows = outcome["results"]
                pages = [p.page for p in passages]
                actual = {(canonical(r["value"]), r["unit"]) for r in rows}
                print(f"{name}: reference={page} top5={pages} output={sorted(actual)}", flush=True)
                self.assertEqual(actual, {(canonical(v), u) for v, u in expected})
                for row in rows:
                    self.assertIn(component, row["component"].lower())
                    self.assertIn(qualifier, (row["section"] + " " + row["component"]).lower())
                    self.assertTrue(any(p.page == row["page"] and
                                        row["evidence"] in " ".join(p.text.split()) for p in passages))


    def test_ambiguous_requests(self):
        for query in ("Torque for brake caliper bolts?", "Torque for brake caliper guide pin bolts?",
                      "What is the 4WD stabilizer bar link nut torque?"):
            with self.subTest(query=query):
                answer = extract(query, retrieve(query))
                self.assertEqual(answer.status, "needs_clarification")
                self.assertEqual(answer.results, [])
                self.assertIn("?", answer.message)
