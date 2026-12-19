"""Run on a disposable Compose stack only; all fixtures are fictional."""
import json
import os
from pathlib import Path
import subprocess
import time

import httpx

BASE = "http://127.0.0.1:8010"
KEYS = json.loads(os.environ["DISCOVERY_API_KEYS"])
AUTH = {"Authorization":"Bearer "+KEYS["reviewer"]}
OTHER = {"Authorization":"Bearer "+KEYS["other"]}
FIXTURE = json.loads(Path("examples/shortlist.json").read_text())


def compose(*args):
    return subprocess.check_output(["docker","compose","-f","compose.discovery.yml",*args],text=True).strip()


def wait_for(fn,description,seconds=120):
    end=time.monotonic()+seconds
    while time.monotonic()<end:
        try:
            if fn():
                print(description,flush=True)
                return
        except (httpx.HTTPError,ValueError,subprocess.CalledProcessError):
            pass
        time.sleep(.5)
    raise AssertionError("Timed out: "+description)


def main():
    wait_for(lambda: httpx.get(BASE+"/health").status_code==200,"API and Redis healthy")
    assert httpx.post(BASE+"/api/v3/shortlist",json=FIXTURE).status_code==401
    wait_for(lambda: httpx.post(BASE+"/api/v3/shortlist",headers=AUTH,json=FIXTURE,timeout=30).status_code==200,
             "Qdrant ready for retrieval")
    response=httpx.post(BASE+"/api/v3/shortlist",headers=AUTH,json=FIXTURE,timeout=30)
    response.raise_for_status()
    result=response.json()
    assert result["vector_index"]=="qdrant" and result["results"][0]["id"]=="demo-1",result
    assert response.headers["cache-control"]=="no-store"
    citations=result["results"][0]["explanation"]["citations"]
    sources={j["id"]:j for j in FIXTURE["jobs"]}
    assert citations
    for c in citations:
        assert sources[c["source_id"]][c["field"]][c["start"]:c["end"]]==c["quote"]
    print("Qdrant vector retrieval and exact evidence citations verified",flush=True)
    # No worker has started. Claim a queued entry as an abandoned consumer.
    compose("exec","-T","redis","redis-cli","XGROUP","CREATE","discovery:jobs","ranking-workers","0","MKSTREAM")
    headers={**AUTH,"Idempotency-Key":"smoke-reclaim"}
    first=httpx.post(BASE+"/api/v3/jobs",headers=headers,json=FIXTURE)
    first.raise_for_status()
    again=httpx.post(BASE+"/api/v3/jobs",headers=headers,json=FIXTURE)
    assert first.json()["id"]==again.json()["id"] and again.json()["created"] is False
    assert httpx.post(BASE+"/api/v3/jobs",headers=headers,json={**FIXTURE,"limit":1}).status_code==409
    status=BASE+first.json()["status_url"]
    assert httpx.get(status,headers=OTHER).status_code==404
    payload=compose("exec","-T","redis","redis-cli","XREADGROUP","GROUP","ranking-workers","abandoned","COUNT","1","STREAMS","discovery:jobs",">")
    assert first.json()["id"] in payload
    compose("up","-d","worker")
    def done():
        r=httpx.get(status,headers=AUTH); r.raise_for_status()
        return r.json()["status"]=="done"
    wait_for(done,"Abandoned Redis Streams job reclaimed and completed")
    body=httpx.get(status,headers=AUTH).json()
    assert body["result"]==result
    id=first.json()["id"]
    assert compose("exec","-T","redis","redis-cli","HEXISTS","discovery:job:"+id,"request")=="0"
    assert int(compose("exec","-T","redis","redis-cli","TTL","discovery:job:"+id))>0
    wait_for(lambda:compose("exec","-T","redis","redis-cli","XLEN","discovery:jobs")=="0",
             "Stream acknowledged and cleaned")
    assert httpx.get(BASE+"/metrics").status_code==401
    metrics=httpx.get(BASE+"/metrics",headers=AUTH).text
    assert 'discovery_worker_jobs_total{status="done"} 1' in metrics
    import hashlib
    quota="discovery:quota:"+hashlib.sha256(b"other").hexdigest()
    compose("exec","-T","redis","redis-cli","SET",quota,os.getenv("DISCOVERY_RATE_LIMIT","120"),"EX","60")
    assert httpx.post(BASE+"/api/v3/shortlist",headers=OTHER,json=FIXTURE).status_code==429
    compose("exec","-T","redis","redis-cli","DEL",quota)
    print("Idempotency, ownership, TTL, rate limit and authenticated metrics verified",flush=True)


if __name__=="__main__":
    main()
