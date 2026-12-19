import json
import unittest
import uuid
from pathlib import Path
from fastapi.testclient import TestClient
from job_discovery.service import create_app,MAX_BODY
from job_discovery.queue import QueueConflict,QueueFull

KEY = "synthetic-api-token-at-least-24"
OTHER = "synthetic-other-token-at-least-24"
FIXTURE=json.loads((Path(__file__).parents[1]/"examples/shortlist.json").read_text())


class FixtureStore:
    def __init__(self):
        self.jobs={}
        self.keys={}
    def rate_allowed(self,owner,limit):
        return True
    def submit(self,owner,key,request):
        previous=self.keys.get((owner,key))
        if previous:
            id,payload=previous
            if payload != request:
                raise QueueConflict
            return id,False
        id=str(uuid.uuid4())
        self.keys[owner,key]=(id,request)
        self.jobs[id]=owner
        return id,True
    def get(self,owner,id):
        return {"id":id,"status":"queued"} if self.jobs.get(id)==owner else None
    def metrics(self):
        return {"queued":len(self.jobs),"done":0,"failed":0}


class ServiceTests(unittest.TestCase):
    def setUp(self):
        self.auth={"Authorization":"Bearer "+KEY}
        self.client=TestClient(create_app(keys={"alice":KEY,"bob":OTHER},store=FixtureStore()))

    def test_auth_and_private_cache_controls(self):
        self.assertEqual(self.client.post("/api/v3/shortlist",json=FIXTURE).status_code,401)
        result=self.client.post("/api/v3/shortlist",json=FIXTURE,headers=self.auth)
        self.assertEqual(result.status_code,200)
        self.assertEqual(result.headers["cache-control"],"no-store")
        self.assertEqual(result.json()["ranking_version"],"semantic-v3")

    def test_async_idempotency_isolation_and_payload_conflict(self):
        headers={**self.auth,"Idempotency-Key":"fixture-1"}
        first=self.client.post("/api/v3/jobs",json=FIXTURE,headers=headers)
        self.assertEqual(first.status_code,202)
        other=self.client.post("/api/v3/jobs",json=FIXTURE,headers=headers)
        self.assertEqual(first.json()["id"],other.json()["id"])
        self.assertFalse(other.json()["created"])
        changed=dict(FIXTURE,limit=2)
        self.assertEqual(self.client.post("/api/v3/jobs",json=changed,headers=headers).status_code,409)
        url=first.json()["status_url"]
        self.assertEqual(self.client.get(url,headers=self.auth).status_code,200)
        self.assertEqual(self.client.get(url,headers={"Authorization":"Bearer "+OTHER}).status_code,404)

    def test_error_does_not_echo_invalid_resume_field(self):
        invalid={**FIXTURE,"profile":{"skills":[],"resume_text":"PRIVATE_MARKER"*1000}}
        result=self.client.post("/api/v3/shortlist",json=invalid,headers=self.auth)
        self.assertEqual(result.status_code,422)
        self.assertNotIn("PRIVATE_MARKER", result.text)

    def test_body_limit_and_local_quota(self):
        client=TestClient(create_app(keys={"alice":KEY},quota=1))
        self.assertEqual(client.post("/api/v3/shortlist",content=b"x"*(MAX_BODY+1),headers=self.auth).status_code,413)
        self.assertEqual(client.post("/api/v3/shortlist",json=FIXTURE,headers=self.auth).status_code,200)
        self.assertEqual(client.post("/api/v3/shortlist",json=FIXTURE,headers=self.auth).status_code,429)
        self.assertIn("discovery_requests_total",client.get("/metrics",headers=self.auth).text)
        self.assertEqual(client.get("/metrics").status_code,401)
