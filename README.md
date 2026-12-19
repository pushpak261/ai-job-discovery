# AI-Assisted Job Discovery & Listing Risk Analysis

[![Job discovery checks](https://github.com/pushpak261/ai-job-discovery/actions/workflows/ci.yml/badge.svg)](https://github.com/pushpak261/ai-job-discovery/actions/workflows/ci.yml)

A public, runnable portfolio edition of my résumé project.

**Full application source:** [job-discovery-platform/](job-discovery-platform/README.md) contains the sanitized original React/TypeScript dashboard, FastAPI backend, agent/provider integrations, services, migrations and test suites. The lightweight offline demo below remains independently runnable. It demonstrates explainable opportunity matching, TF-IDF/cosine relevance, normalized listing deduplication, and transparent screening signals using fictional data.

**Scope:** The original project is a larger private Python/FastAPI/React system with optional Gemini matching, operational workflows and application history. The root demo extracts reviewed source modules for skill evidence and similarity, and adds AI-assisted demonstration adapters, API validation, synthetic fixtures and tests. A separate sanitized snapshot of the full application is included in `job-discovery-platform/`. The public snapshot excludes personal résumés, credentials, log files, database records and private Git history. The root demo does not call an AI provider or submit job applications; the application platform retains configurable integrations.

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
- `tests/`: 12 checks for ranking, validation, risk signals and HTTP behavior.

## Results and interpretation

The [original engineering case study](https://github.com/pushpak261/pushpak261/blob/main/case-studies/ai-job-discovery.md) describes reported observations from the full project, including 982 raw listings reduced to 94 unique entries. Those original observations are not reproduced by this small public fixture. The fixture contains four fictional listings, one duplicate and three unique results.

Risk scores are heuristic review signals, not fraud determinations. Exact title/company/location deduplication can merge distinct roles in a real dataset. Similarity is a relevance signal, not a hiring probability. This demo is local-only, unauthenticated and does not store user data; no real resumes should be submitted.

## Author

[Pushpak Pandharpatte](https://github.com/pushpak261) — original project and portfolio. Public edition prepared with AI assistance.
