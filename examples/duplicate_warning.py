"""Run the offline sample twice to see how duplicate listings affect warnings."""
import json
from pathlib import Path

from job_discovery.pipeline import shortlist


def run_example():
    sample = Path(__file__).with_name("shortlist.json")
    data = json.loads(sample.read_text(encoding="utf-8"))
    before = shortlist(**data)
    # Only the second copy mentions a fee. It is not the displayed listing.
    duplicate = next(job for job in data["jobs"] if job["id"] == "demo-2")
    duplicate["description"] += " A registration fee applies."
    after = shortlist(**data)
    return before, after


def main():
    before, after = run_example()
    print(f"{before['input_count']} listings -> {before['unique_count']} results")
    print("ID       Sources          Similarity    Risk before -> after")
    original = {row["id"]: row for row in before["results"]}
    for row in after["results"]:
        sources = ", ".join(row["source_ids"])
        first = original[row["id"]]["listing_risk"]["score"]
        risk = row["listing_risk"]
        print(f"{row['id']:<8} {sources:<16} {row['similarity']:<13.4f} {first} -> {risk['score']}")
        if first != risk["score"]:
            print("  New warning:", ", ".join(risk["signals"]))


if __name__ == "__main__":
    main()
