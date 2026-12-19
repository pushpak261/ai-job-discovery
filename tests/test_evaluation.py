import json
from pathlib import Path
import unittest
from evaluation.run import evaluate, metrics

class EvaluationTests(unittest.TestCase):
    def test_perfect_and_missed_rankings(self):
        relevance = {"a":3,"b":2}
        self.assertEqual(metrics(["a","b"], relevance),
                         {"ndcg_at_5":1.0,"recall_at_5":1.0,"mrr_at_5":1.0})
        self.assertEqual(metrics(["c"], relevance),
                         {"ndcg_at_5":0.0,"recall_at_5":0.0,"mrr_at_5":0.0})
        self.assertEqual(metrics(["a","a"], relevance)["recall_at_5"], 0.5)

    def test_fixed_synthetic_fixture(self):
        fixture = Path(__file__).parents[1] / "evaluation/fixtures.json"
        data = json.loads(fixture.read_text())
        results = evaluate(data)
        for model in results["models"].values():
            self.assertEqual(len(model["per_profile"]), 4)
            for value in model["mean"].values():
                self.assertTrue(0 <= value <= 1)
        self.assertGreaterEqual(results["models"]["hybrid"]["mean"]["ndcg_at_5"], 0.9)
