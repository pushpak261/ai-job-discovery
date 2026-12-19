"""Four-client bounded benchmark against the containerized v3 API."""
import json
import os
import math
import statistics
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import httpx

BASE = "http://127.0.0.1:8010"
HEADERS = {"Authorization":"Bearer "+json.loads(os.environ["DISCOVERY_API_KEYS"])["reviewer"]}
FIXTURE=json.loads(Path("examples/shortlist.json").read_text())


def main():
    def attempt(_):
        start=time.perf_counter()
        try:
            response=httpx.post(BASE+"/api/v3/shortlist",headers=HEADERS,json=FIXTURE,timeout=20)
            body=response.json()
            ok=response.status_code==200 and body["results"][0]["id"]=="demo-1" and body["vector_index"]=="qdrant"
        except (httpx.HTTPError,ValueError,KeyError,IndexError):
            ok=False
        return (time.perf_counter()-start)*1000,ok
    with ThreadPoolExecutor(max_workers=4) as pool:
        results=list(pool.map(attempt,range(40)))
    times=sorted(t for t,_ in results)
    report={"requests":len(times),"workers":4,"failures":sum(not ok for _,ok in results),
            "mean_ms":round(statistics.mean(times),2),"p95_ms":round(times[math.ceil(.95*len(times))-1],2),
            "fixture":"four fictional listings; concept encoder + Qdrant"}
    print(json.dumps(report,indent=2))
    Path("discovery-benchmark.json").write_text(json.dumps(report,indent=2)+"\n")
    assert report["failures"]==0 and report["p95_ms"]<5000,report

if __name__=="__main__":
    main()
