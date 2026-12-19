"""A small paraphrase regression fixture, separate from v2 relevance judgments."""
import json
from pathlib import Path
from .run import metrics
from job_discovery.ranking import rank
from job_discovery.semantic import retrieve

CASES = [
    ("Kubernetes","Operate a container orchestrator and manage clusters.","Write sales reports."),
    ("Kafka","Build event streaming pipelines with delivery guarantees.","Create presentation slides."),
    ("Docker","Publish container images for isolated deployments.","Coordinate marketing events."),
    ("PostgreSQL","Design schemas for relational databases.","Draw product illustrations."),
    ("Prometheus","Improve metrics monitoring and observability.","Prepare legal documents."),
]

def evaluate():
    report={"dataset":"synthetic concept paraphrases","cases":len(CASES),"rows":[]}
    for query,matching,other in CASES:
        jobs=[{"id":"a-unrelated","company":"Demo A","title":"Engineer","description":other,"skills":[]},
              {"id":"b-relevant","company":"Demo B","title":"Engineer","description":matching,"skills":[]}]
        profile={"skills":[query]}
        baseline=[r["id"] for r in rank(jobs,profile)["results"]]
        semantic=[r["id"] for r in retrieve(jobs,profile)["results"]]
        report["rows"].append({"query":query,"baseline_top":baseline[0],"semantic_top":semantic[0],
                                "baseline":metrics(baseline,{"b-relevant":3}),
                                "semantic":metrics(semantic,{"b-relevant":3})})
    report["semantic_hits_at_1"]=sum(r["semantic_top"]=="b-relevant" for r in report["rows"])
    report["baseline_hits_at_1"]=sum(r["baseline_top"]=="b-relevant" for r in report["rows"])
    return report

if __name__=="__main__":
    result=evaluate()
    payload=json.dumps(result,indent=2,sort_keys=True)
    print(payload)
    Path("semantic-results.json").write_text(payload+"\n")
    assert result["semantic_hits_at_1"]==result["cases"]
