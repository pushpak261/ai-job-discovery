import json
import unittest
from itertools import permutations
import httpx
from job_discovery.semantic import ConceptEmbedder, MemoryIndex, QdrantIndex, retrieve
from job_discovery.grounding import LocalSynthesis

def listing(id, description, skills=None):
    return {"id":id,"title":"Engineer","company":id,"location":"Remote",
            "description":description,"skills":skills or []}


class SemanticTests(unittest.TestCase):
    def test_concept_retrieval_and_exact_citation(self):
        jobs = [listing("a","Operate a container orchestrator. Monitor services."),
                listing("b","Write sales reports.")]
        result = retrieve(jobs,{"skills":["Kubernetes"]})
        self.assertEqual(result["results"][0]["id"],"a")
        self.assertGreater(result["results"][0]["ranking"]["semantic_cosine"],0)
        for row in result["results"]:
            for citation in row["explanation"]["citations"]:
                source = next(j for j in jobs if j["id"] == citation["source_id"])
                self.assertEqual(source[citation["field"]][citation["start"]:citation["end"]],citation["quote"])

    def test_order_independent_no_resume_echo(self):
        jobs = [listing("a","Build Java services",["Java"]), listing("b","Create React dashboards",["React"])]
        profile = {"skills":["Java"],"resume_text":"SYNTHETIC_PRIVATE_RESUME_MARKER"}
        result = retrieve(jobs,profile)
        self.assertNotIn(profile["resume_text"],json.dumps(result))
        for reordered in permutations(jobs):
            self.assertEqual(result,retrieve(list(reordered),profile))

    def test_qdrant_batch_filter_and_cleanup(self):
        requests = []
        state = {}
        def transport(request):
            path = request.url.path
            body = json.loads(request.content) if request.content else {}
            requests.append((request.method,path,body))
            if request.method == "GET":
                return httpx.Response(404)
            if request.method == "PUT" and path.endswith("/points"):
                state["payload"] = body["points"][0]["payload"]
            if path.endswith("/query"):
                self.assertEqual(body["filter"]["must"][0]["match"]["value"],state["payload"]["batch"])
                return httpx.Response(200,json={"result":{"points":[{"score":.75,"payload":state["payload"]}]}})
            if path.endswith("/delete"):
                self.assertEqual(body["filter"]["must"][0]["match"]["value"],state["payload"]["batch"])
            return httpx.Response(200,json={"result":True})
        client = httpx.Client(transport=httpx.MockTransport(transport),base_url="http://qdrant.test")
        self.assertEqual(QdrantIndex("http://qdrant.test",client=client).scores([[1.,0.]], [1.,0.]),[.75])
        self.assertTrue(requests[-1][1].endswith("/delete"))

    def test_local_llm_invalid_citation_falls_back(self):
        def transport(request):
            return httpx.Response(200,json={"response":json.dumps({"summary":"Draft","citation_ids":[99]})})
        client = httpx.Client(transport=httpx.MockTransport(transport),base_url="http://llm.test")
        result = LocalSynthesis("http://llm.test","fixture",client).summarize({"citations":[{"quote":"Java"}]})
        self.assertIsNone(result)

    def test_local_llm_valid_citation_labels_draft(self):
        def transport(request):
            return httpx.Response(200,json={"response":json.dumps({"summary":"Java is listed.","citation_ids":[0]})})
        client = httpx.Client(transport=httpx.MockTransport(transport),base_url="http://llm.test")
        result = LocalSynthesis("http://llm.test","fixture",client).summarize({"citations":[{"quote":"Java"}]})
        self.assertEqual(result["method"],"local-llm-draft")
        self.assertEqual(result["citation_ids"],[0])
