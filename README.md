# AI Job Discovery

[![Job discovery checks](https://github.com/pushpak261/ai-job-discovery/actions/workflows/ci.yml/badge.svg)](https://github.com/pushpak261/ai-job-discovery/actions/workflows/ci.yml)

The [sample request](examples/shortlist.json) has four job listings. Two describe the same Java role in Pune. The API returns three results, ranks the Java role first and flags a separate listing that asks for a registration fee. You can run the example locally with Python 3.12 and no API keys.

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

[Skill matching](job_discovery/opportunity.py) handles aliases such as JS and JavaScript. [Similarity scoring](job_discovery/similarity.py) compares the profile and listing using TF-IDF and cosine similarity. The [pipeline](job_discovery/pipeline.py) sorts by similarity and returns warning signals separately.

## Reading the results

Two openings at the same company can share a title and location. The grouping rule can merge them. A high match score says how closely the text matches the profile. A warning is a reason to read the listing carefully, not a verdict on the employer.

The [case study](https://github.com/pushpak261/pushpak261/blob/main/case-studies/ai-job-discovery.md) covers a larger run with the full application. The four sample listings only exercise the offline API. Keep the demo on localhost and use fictional data because the endpoint has no authentication.

## Author

[Pushpak Pandharpatte](https://github.com/pushpak261) — original project and portfolio. Public edition prepared with AI assistance.
