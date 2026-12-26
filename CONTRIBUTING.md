# Contributing to AI Job Discovery

## Check a ranking change

Run these commands from the repository root using Python 3.12. The offline comparison needs no API keys or external services.

```sh
python -m evaluation.run --output candidate.json
python -m evaluation.compare evaluation/results.json candidate.json
```

The first report is the baseline, the second is the candidate. Compare runs from the **same fixture and relevance judgments**. The comparison checks dataset name, counts, model names and profile IDs, but cannot detect edited labels with unchanged IDs.

A drop for one profile can be hidden by a gain for another. The comparator reports changes to nDCG@5, recall@5, reciprocal rank at five and the ordered top five listing IDs. It exits with:

- `0` when no score falls by more than 1e-9, even if listing order changes.
- `1` for any drop larger than that tolerance.
- `2` for unreadable, malformed or incompatible inputs.

CI also checks for an exact match against the reference report. If a change is intentional, explain the affected profiles and why the new order makes sense before updating the snapshot. For fixture changes, document the new judgments separately and evaluate both rankers against the same revised data.

## Reproduce a bug

Use fictional listings and skills. Include the smallest input, expected and actual order, and the command that reproduces the issue. Never attach a real résumé, contact details, credentials, or raw provider logs.

For the full Python suite, install the dependencies in a virtual environment and run:

```sh
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
```

The [comparison tests](tests/test_compare.py) cover score changes, ties, invalid input and the command's exit codes. For the separate dashboard and provider integrations, see the [platform guide](job-discovery-platform/README.md).
