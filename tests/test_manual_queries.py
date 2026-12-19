"""Opt-in integration checks against the supplied PDF and the local Ollama model."""
import os
import unittest

from vehicle_specs.services.extraction import extract
from vehicle_specs.services.search import retrieve


@unittest.skipUnless(os.getenv("VEHICLE_SPECS_LIVE") == "1", "requires the manual index and Ollama")
class ManualQueries(unittest.TestCase):
    def test_questions(self):
        cases = [
            ("What is the stabilizer bar link nut torque for the SVT Raptor?", "80", "Nm", 59),
            ("What is the front stabilizer bar link nut torque for rear wheel drive?", "70", "Nm", 24),
            ("What is the part number of the trailer brake control module bolt?", "W707628", "", 851),
            ("What is the lubricant fill capacity for the Ford 8.8-inch rear drive axle?", "2.84", "L", 258),
            ("What is the lithium battery capacity of an electric school bus?", None, None, None),
        ]
        for question, value, unit, page in cases:
            with self.subTest(question=question):
                passages = retrieve(question)
                if page:
                    self.assertIn(page, [p.page for p in passages], "relevant page missing from retrieval")
                outcome = extract(question, passages)
                self.assertEqual(outcome.status, "answered" if page else "insufficient_evidence")
                answers = outcome.results
                if page:
                    self.assertIn((value, unit, page), [(a.value, a.unit, a.page) for a in answers])
                    self.assertEqual({a.value for a in answers}, {value})
                else:
                    self.assertEqual(answers, [])
