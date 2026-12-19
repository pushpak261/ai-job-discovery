import json
from pathlib import Path
import unittest
from fastapi.testclient import TestClient
from job_discovery.api import app
from job_discovery.opportunity import assess_opportunity, technology_mismatch
from job_discovery.pipeline import risk_signals, shortlist
from job_discovery.similarity import VectorSimilarityFilter

FIXTURE = json.loads((Path(__file__).parents[1] / "examples/shortlist.json").read_text())

class DiscoveryTests(unittest.TestCase):
    def test_alias_matching_does_not_confuse_java_and_javascript(self):
        result = assess_opportunity({"skills": "Java, JS, C++"},
                                    {"skills": ["JavaScript", "C++"]})
        self.assertEqual(result["matching_skills"], ["JS", "C++"])
        self.assertEqual(result["missing_skills"], ["Java"])
    def test_no_evidence_is_unknown(self):
        self.assertIsNone(assess_opportunity({"skills": []}, {"skills": ["Java"]})["score"])
    def test_experience_review_overrides_skill_coverage(self):
        result = assess_opportunity({"skills": ["Java"], "experience": "5+ years"},
                                    {"skills": ["Java"], "total_experience_years": 2})
        self.assertEqual(result["recommendation"], "review")
    def test_application_status_prevents_duplicate_recommendation(self):
        result = assess_opportunity({"skills": ["Java"]}, {"skills": ["Java"]}, "applied")
        self.assertEqual(result["recommendation"], "already_in_progress")
    def test_explicit_technology_mismatch(self):
        self.assertEqual(technology_mismatch("Python Backend Engineer"), "Python")
        self.assertEqual(technology_mismatch("Java React Engineer"), "")
    def test_similarity_identical_and_unrelated(self):
        model = VectorSimilarityFilter(["Java SQL"])
        self.assertAlmostEqual(model.get_similarity_score("Java SQL"), 1.0)
        self.assertEqual(model.get_similarity_score("Python"), 0.0)
    def test_empty_similarity(self):
        self.assertEqual(VectorSimilarityFilter([]).get_similarity_score("Java"), 0.0)
    def test_deduplication_and_rank(self):
        result = shortlist(FIXTURE["jobs"], FIXTURE["profile"])
        self.assertEqual(result["duplicates_removed"], 1)
        self.assertEqual(result["results"][0]["id"], "demo-1")
    def test_risk_signals(self):
        result = risk_signals("Guaranteed offer after registration fee. Contact WhatsApp.")
        self.assertEqual(result["score"], 100)
        self.assertEqual(len(result["signals"]), 3)
        self.assertEqual(risk_signals("Build REST APIs")["score"], 0)
    def test_api_shortlist(self):
        response = TestClient(app).post("/api/shortlist", json=FIXTURE)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["unique_count"], 3)
    def test_invalid_input(self):
        response = TestClient(app).post("/api/shortlist", json={"profile":{"skills": []}, "jobs":[]})
        self.assertEqual(response.status_code, 422)
    def test_health(self):
        self.assertEqual(TestClient(app).get("/health").json(), {"status": "ok"})
