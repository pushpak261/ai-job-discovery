# AI Job Discovery

[Try the interactive browser demo](https://pushpak261.github.io/pushpak261/#ai-job-discovery) — a simplified client-side simulation with fictional data; the real backend runs locally.

[![Job discovery checks](https://github.com/pushpak261/ai-job-discovery/actions/workflows/ci.yml/badge.svg)](https://github.com/pushpak261/ai-job-discovery/actions/workflows/ci.yml)

The [sample request](examples/shortlist.json) has four job listings. Two describe the same Java role in Pune. The API returns three results, ranks the Java role first and flags a separate listing that asks for a registration fee. You can run the example locally with Python 3.12 and no API keys.

- [FastAPI and React application](job-discovery-platform/README.md) — dashboard, provider integrations, services, migrations and tests. The published snapshot excludes private résumés, logs, credentials and operational data.
- [Offline ranking pipeline](job_discovery/pipeline.py) — reproducible Python example using [fictional listings](examples/shortlist.json). It does not apply for jobs.
- [Duplicate handling tests](tests/test_duplicates.py) — compare the complete output across all six permutations of a three-listing batch.

## Version 3: semantic retrieval service

The authenticated v3 API provides synchronous and asynchronous ranking. A React **Semantic discovery** page in the full workspace calls this separate service. It is designed for supplied listings and synthetic profiles, not automated applications.

```mermaid
flowchart TD
    UI[React workspace] --> API[FastAPI ranking service]
    API --> Q[Redis Streams]
    Q --> W[Ranking workers]
    API --> V[(Qdrant)]
    W --> V
    API --> P[Prometheus]
    P --> G[Grafana]
```

- [Semantic retrieval](job_discovery/semantic.py): deterministic concept-hash vectors by default; optional learned sentence-transformer model from a local trusted directory. Qdrant performs batch-filtered cosine search and deletes batch vectors afterward.
- [Grounded explanations](job_discovery/grounding.py): exact source spans, matched/missing skills and optional local LLM drafts with validated citation indices. No inferred credentials or hiring probabilities.
- [Async queue](job_discovery/queue.py): Redis Streams with bounded queue size, customer-scoped idempotency, expiring job data, worker leases and abandoned-job reclaim.
- [Security and monitoring](job_discovery/service.py): distinct bearer keys, ownership checks, rate limits, bounded request body, sanitized validation errors and Prometheus metrics.
- [Operations](ops/discovery/README.md): Compose walkthrough, Grafana, benchmark and Kubernetes configuration.

The [semantic paraphrase fixture](evaluation/semantic_eval.py) tests five explicitly authored concept mappings. The configured default encoder retrieves the intended listing first in all five cases. This illustrates the curated vocabulary, not an independent model quality assessment. See the evaluation and performance artifacts in [GitHub Actions](https://github.com/pushpak261/ai-job-discovery/actions/workflows/ci.yml).

Start the local platform using the operations guide. The v3 service runs on port 8010; the original unauthenticated v1/v2 demo remains a separate localhost-only service. The CI stack uses concept-hash embeddings, not downloaded model weights. Local LLM and transformer mode need user-supplied model assets; they are not claimed to be verified against real recruitment data. No paid cloud deployment is performed.

## Version 2: hybrid retrieval and source provenance

The original TF-IDF endpoint remains available for comparison. The versioned endpoint combines BM25 text retrieval and structured skill coverage (55% / 45% when structured skills exist). BM25 document frequencies count duplicate groups once. Each source is scored independently; the strongest text match and the source IDs behind each structured skill are returned.

Explicit requisition IDs keep distinct openings at the same company separate. Unkeyed listings still use normalized company, title and location, which can merge separate openings. Unkeyed and keyed records are deliberately not merged automatically. Disagreement about title, location or experience requires review. Listing-risk rules are reported independently of text relevance; phrase matches are not fraud verdicts.

```bash
curl -X POST http://127.0.0.1:8000/api/v2/shortlist \
  -H 'Content-Type: application/json' \
  -d @examples/shortlist.json
python -m evaluation.run --output ranking-results.json
```

### Ranking evaluation

| Model | Mean nDCG@5 | Recall@5 | MRR@5 |
| --- | ---: | ---: | ---: |
| Original TF-IDF | 0.998155 | 1.000000 | 1.000000 |
| Hybrid BM25 + skill coverage | 1.000000 | 1.000000 | 1.000000 |

The [fixture](evaluation/fixtures.json) contains **12 fictional listings and four hand-authored profiles** with graded relevance labels. The [evaluation script](evaluation/run.py) reports per-profile top-five results and aggregate metrics. The [results](evaluation/results.json) are a small synthetic regression check, not evidence of generalization or hiring accuracy. The baseline already performs very well on these examples. Independent, consented, de-identified evaluation is needed before claiming improved real-world retrieval.

To see which profile gained or lost ranking quality after a change, run:

```sh
python -m evaluation.run --output candidate.json
python -m evaluation.compare evaluation/results.json candidate.json
```

The comparison shows changes in the top five and flags individual score drops even if the average is unchanged. See the [contributor guide](CONTRIBUTING.md) for exit codes and how to reproduce a ranking issue.

[Hybrid implementation](job_discovery/ranking.py) · [Ranking tests](tests/test_hybrid_ranking.py) · [Evaluation tests](tests/test_evaluation.py)

## What happens when two sources disagree?

Try the offline example from the repository root with Python 3.12. It needs no packages, API keys or server:

```sh
python -m examples.duplicate_warning
```

The second copy adds a registration fee. The top result keeps the same similarity and gains a warning. [Expected output and reproduction steps](CONTRIBUTING.md#try-a-duplicate-listing) · [Report a ranking problem](https://github.com/pushpak261/ai-job-discovery/issues/new?template=ranking.md)

Suppose one copy advertises a Java role and another asks for a registration fee. Keeping only the first copy could hide the fee. The offline pipeline groups normalized title, company and location before computing document frequencies. It returns the contributing `source_ids`, counts each warning rule once across the group and preserves an active application from any copy.

In the original TF-IDF endpoint, the lowest lexical ID supplies the text for ranking, with sorted-key JSON breaking ID ties. This makes results reproducible across input order. It can miss skills unique to a different copy. Descriptions are screened separately so words from adjacent listings cannot accidentally form a warning phrase.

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

## License

The original project code and documentation are available under the [MIT License](LICENSE). Third-party dependencies, icons, logos and other third-party materials retain their own terms. The license does not grant access to external services.
