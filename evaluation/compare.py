"""Find per-profile ranking regressions between two evaluation.run reports."""
import argparse
import json
import math
from pathlib import Path
import sys

METRICS = ("ndcg_at_5", "recall_at_5", "mrr_at_5")


def index(report):
    """Validate the comparison inputs and match rows by name, not position."""
    dataset = report["dataset"]
    count, listings = report["profiles"], report["listings"]
    if not isinstance(dataset, str) or not dataset:
        raise ValueError("expected a dataset name")
    if any(type(n) is not int or n < 1 for n in (count, listings)):
        raise ValueError("expected positive profile and listing counts")
    if not report["models"]:
        raise ValueError("no models to compare")

    rows = {}
    for model, results in report["models"].items():
        profiles = results["per_profile"]
        if not isinstance(profiles, list) or len(profiles) != count:
            raise ValueError(f"{model}: wrong profile count")
        for row in profiles:
            profile = row["profile"]
            if not isinstance(profile, str) or not profile:
                raise ValueError(f"{model}: invalid profile ID")
            key = (model, profile)
            if key in rows:
                raise ValueError(f"{model}: duplicate profile {profile}")
            ids = row["top_5"]
            if (not isinstance(ids, list) or len(ids) > min(5, listings)
                    or any(not isinstance(item, str) or not item for item in ids)
                    or len(set(ids)) != len(ids)):
                raise ValueError(f"{model}/{profile}: invalid top_5")
            for metric in METRICS:
                score = row[metric]
                if type(score) not in (int, float) or not 0 <= score <= 1:
                    raise ValueError(f"{model}/{profile}: invalid {metric}")
            rows[key] = row
    return (dataset, count, listings), rows


def compare(baseline, candidate):
    """Return the number of metric decreases and a deterministic text report."""
    reference, before = index(baseline)
    current, after = index(candidate)
    if reference != current:
        raise ValueError("dataset or counts differ")
    if before.keys() != after.keys():
        raise ValueError("model or profile IDs differ")

    lines = []
    losses = 0
    for key in sorted(before):
        old, new = before[key], after[key]
        label = "/".join(key)
        for metric in METRICS:
            left, right = old[metric], new[metric]
            if math.isclose(left, right, rel_tol=0, abs_tol=1e-9):
                continue
            change = "REGRESSION" if right < left else "improvement"
            losses += right < left
            lines.append(f"{label}: {metric} {left:.10g} -> {right:.10g} ({change})")
        if old["top_5"] != new["top_5"]:
            lines.append(f"{label}: top_5 {old['top_5']} -> {new['top_5']}")
    lines.append(f"Compared {len(before)} model/profile pairs; {losses} metric regressions.")
    return losses, "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("candidate", type=Path)
    args = parser.parse_args(argv)
    try:
        reports = [json.loads(path.read_text(encoding="utf-8"))
                   for path in (args.baseline, args.candidate)]
        losses, summary = compare(*reports)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        print(f"Cannot compare reports: {exc}", file=sys.stderr)
        return 2
    print(summary)
    return int(losses > 0)


if __name__ == "__main__":
    raise SystemExit(main())
