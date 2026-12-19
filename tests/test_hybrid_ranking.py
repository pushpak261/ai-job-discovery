import unittest
from itertools import permutations
from fastapi.testclient import TestClient
from job_discovery.api import app
from job_discovery.ranking import rank, tokens

def listing(id, **kwargs):
    return dict({"id": id, "title": "Backend Developer", "company": "Example",
                 "location": "Pune", "description": "Build Java APIs", "skills": ["Java"]}, **kwargs)

class HybridTests(unittest.TestCase):
    def setUp(self):
        self.profile = {"skills": ["Java", "PostgreSQL"]}

    def test_duplicate_sources_preserve_skills_risk_and_conflict(self):
        a = listing("a", requisition_id="X", experience="2 years")
        b = listing("b", requisition_id="X", skills=["Postgres"], experience="5 years",
                    description="Registration fee applies")
        c = listing("c", requisition_id="Y")
        result = rank([a,b,c], self.profile)
        self.assertEqual(result["unique_count"], 2)
        row = next(row for row in result["results"] if row["id"] == "a")
        self.assertEqual(row["skill_sources"], {"java": ["a"], "postgresql": ["b"]})
        self.assertEqual(row["evidence"]["score"], 100)
        self.assertEqual(row["listing_risk"]["score"], 60)
        self.assertEqual(row["conflicts"], ["experience"])
        self.assertEqual(row["evidence"]["recommendation"], "review")
        for order in permutations([a,b,c]):
            self.assertEqual(result, rank(list(order), self.profile))

    def test_language_punctuation(self):
        self.assertEqual(tokens("C C++ C# .NET Java JavaScript JS"), 
                         ["c", "c++", "c#", ".net", "java", "javascript", "javascript"])

    def test_distinct_requisitions_and_active_status(self):
        a = listing("a", requisition_id="X")
        b = listing("b", requisition_id="Y", application_status="applied")
        result = rank([a,b], self.profile)
        self.assertEqual(result["unique_count"], 2)
        self.assertEqual(result["results"][1]["evidence"]["recommendation"], "already_in_progress")

    def test_unknown_skills_and_no_profile(self):
        row = rank([listing("a", skills=[])], {"skills":[]})["results"][0]
        self.assertEqual(row["score"], 0)
        self.assertIsNone(row["ranking"]["skill_coverage"])

    def test_api_limit_and_duplicate_source_validation(self):
        client = TestClient(app)
        data = {"jobs":[listing("a"),listing("b", company="Other")], "profile":self.profile,"limit":1}
        response = client.post("/api/v2/shortlist", json=data)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()["results"]), 1)
        self.assertEqual(response.json()["unique_count"], 2)
        data["jobs"][1]["id"] = "a"
        self.assertEqual(client.post("/api/v2/shortlist", json=data).status_code, 422)
