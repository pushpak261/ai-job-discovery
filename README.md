# AI-Assisted Job Discovery & Listing Risk Analysis

[![Job discovery checks](https://github.com/pushpak261/ai-job-discovery/actions/workflows/ci.yml/badge.svg)](https://github.com/pushpak261/ai-job-discovery/actions/workflows/ci.yml)

Rank job listings against a skills profile and inspect the evidence behind each result. The offline API uses TF-IDF cosine similarity, skill aliases and explicit review rules. It runs without credentials or external model calls.

- [FastAPI and React application](job-discovery-platform/README.md) — dashboard, provider integrations, services, migrations and tests. The published snapshot excludes private résumés, logs, credentials and operational data.
- [Offline ranking pipeline](job_discovery/pipeline.py) — reproducible Python example using [fictional listings](examples/shortlist.json). It does not apply for jobs.
- [Duplicate handling tests](tests/test_duplicates.py) — compare the complete output across all six permutations of a three-listing batch.

## What happens when two sources disagree?

Suppose one copy advertises a Java role and another asks for a registration fee. Keeping only the first copy could hide the fee. The offline pipeline groups normalized title, company and location before computing document frequencies. It returns the contributing `source_ids`, counts each warning rule once across the group and preserves an active application from any copy.

The lowest lexical ID supplies the text for ranking, with sorted-key JSON breaking ID ties. This makes results reproducible across input order. It can miss skills unique to a different copy. Descriptions are screened separately so words from adjacent listings cannot accidentally form a warning phrase.

## Quick start

Requires Python 3.12.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m unittest discover -s tests -v
uvicorn job_discovery.api:app --host 127.0.0.1
```

Open http://127.0.0.1:8000/docs or run:

```bash
curl -X POST http://127.0.0.1:8000/api/shortlist \
  -H 'Content-Type: application/json' \
  -d @examples/shortlist.json
```

## Architecture

```mermaid
flowchart LR
    A[Synthetic listings] --> B[Validate inputs]
    B --> C[Normalize and deduplicate]
    C --> D[TF-IDF cosine similarity]
    D --> E[Skill evidence and eligibility review]
    E --> F[Listing-risk signals]
    F --> G[Ranked shortlist with explanations]
```

- `job_discovery/opportunity.py`: reviewed original evidence module; alias matching, missing evidence, preferences, eligibility cautions.
- `job_discovery/similarity.py`: adapted original similarity module, with TF-IDF and bounded cosine scores.
- `job_discovery/pipeline.py`: synthetic demo adapter for normalized deduplication, corpus scoring, simplified risk signals.
- `job_discovery/api.py`: typed API and automatic OpenAPI documentation.
- `tests/`: 16 checks for ranking, validation, risk signals and HTTP behavior.

## Results and interpretation

The [original engineering case study](https://github.com/pushpak261/pushpak261/blob/main/case-studies/ai-job-discovery.md) describes reported observations from the full project, including 982 raw listings reduced to 94 unique entries. Those original observations are not reproduced by this small public fixture. The fixture contains four fictional listings, one duplicate and three unique results.

Risk scores are heuristic review signals, not fraud determinations. Exact title/company/location deduplication can merge distinct roles in a real dataset. Similarity is a relevance signal, not a hiring probability. This demo is local-only, unauthenticated and does not store user data; no real resumes should be submitted.

## Author

[Pushpak Pandharpatte](https://github.com/pushpak261) — original project and portfolio. Public edition prepared with AI assistance.
