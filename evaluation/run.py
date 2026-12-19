"""Compare TF-IDF baseline and hybrid ranker on fixed, synthetic judgments."""
import argparse
import json
import math
from pathlib import Path
from statistics import mean

from job_discovery.pipeline import shortlist
from job_discovery.ranking import rank


def metrics(ids, relevance, k=5):
    seen = set()
    ordered = []
    for item in ids:
        if item not in seen:
            seen.add(item)
            ordered.append(item)
    selected = ordered[:k]
    grades = [relevance.get(item, 0) for item in selected]
    ideal = sorted(relevance.values(), reverse=True)[:k]
    def dcg(values):
        return sum((2 ** grade - 1) / math.log2(index + 2) for index, grade in enumerate(values))
    relevant = sum(grade > 0 for grade in relevance.values())
    return {"ndcg_at_5": dcg(grades) / dcg(ideal) if dcg(ideal) else 0.0,
            "recall_at_5": sum(grade > 0 for grade in grades) / relevant if relevant else 0.0,
            "mrr_at_5": next((1 / (i + 1) for i, grade in enumerate(grades) if grade > 0), 0.0)}


def evaluate(data):
    report = {"dataset": "synthetic-v1", "profiles": len(data["profiles"]), "listings": len(data["jobs"]), "models": {}}
    for name, method in (("tfidf", shortlist), ("hybrid", rank)):
        rows = []
        for profile in data["profiles"]:
            result = method(data["jobs"], {"skills":profile["skills"]})
            ids = [row["id"] for row in result["results"]]
            rows.append({"profile": profile["id"], "top_5": ids[:5], **metrics(ids, profile["relevance"])})
        report["models"][name] = {"per_profile": rows,
            "mean": {key: round(mean(row[key] for row in rows), 6)
                     for key in ("ndcg_at_5","recall_at_5","mrr_at_5")}}
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    data = json.loads(Path(__file__).with_name("fixtures.json").read_text())
    result = evaluate(data)
    payload = json.dumps(result, indent=2, sort_keys=True)
    print(payload)
    if args.output:
        args.output.write_text(payload+"\n")


if __name__ == "__main__":
    main()
