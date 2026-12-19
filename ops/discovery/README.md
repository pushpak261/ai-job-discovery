# Ranking service operations

The v3 service is independent from the archived provider automation. It only ranks supplied listings, retrieves cited passages and produces review aids. It makes no job applications. Use synthetic inputs for public demonstrations.

## Start a disposable local stack

Install Docker Compose. Generate distinct local credentials (24+ characters) in an ignored .env or environment variables:

```bash
export DISCOVERY_API_KEYS='{"reviewer":"replace-with-long-local-reviewer-key","other":"replace-with-long-local-other-key"}'
export DISCOVERY_RATE_LIMIT=120
export GRAFANA_PASSWORD='replace-with-local-grafana-password'
mkdir -p ops/discovery
printf '%s' 'replace-with-long-local-reviewer-key' > ops/discovery/metrics-token.txt
docker compose -f compose.discovery.yml up -d --build api worker
```

Browse API docs at http://localhost:8010/docs, or in the full React workspace open **Semantic discovery**, enter the ranking service key and load the fictional sample. The workspace itself still requires its separate login (see its own README). Set VITE_DISCOVERY_URL before building the frontend and configure DISCOVERY_CORS_ORIGINS to its exact origin. The ranking key stays in component memory, not browser storage. The v1/v2 unauthenticated demonstration is a separate localhost-only process.

POST /api/v3/shortlist returns ranked listings immediately. POST /api/v3/jobs with an Idempotency-Key queues the same JSON body, returning a status URL; poll it using the same bearer key. The job data and idempotency mapping expire after 15 minutes. A different principal cannot read the status. A successful worker removes the request payload, including any optional synthetic résumé text, from Redis.

## Embedding and retrieval modes

The default concept-hash encoder uses explicitly authored technical synonyms plus hashed token features; it is **not a pretrained language model**. Each request scores candidate vectors in Qdrant using cosine similarity and a random batch filter. Qdrant receives vectors and position IDs, not raw job/resume text. The query vector is not persisted. The API deletes batch vectors in a finally block. A hard crash or database outage can leave orphan vectors; clean up the disposable Qdrant volume and implement retention before accepting private data.

For learned embeddings, install requirements-transformer.txt into a separate local environment and set DISCOVERY_MODEL_PATH to an already downloaded, trusted sentence-transformer model directory. Pin and verify the model version independently. No model downloads happen during requests. The default CI does not download or run model weights.

The default explanation is extractive: each citation has source ID, field, start/end offsets and exact quote. Optional local Ollama synthesis is enabled with DISCOVERY_OLLAMA_URL and DISCOVERY_OLLAMA_MODEL. It receives at most three listing excerpts per result (no raw résumé) for the first three matches. The service validates citation indices and labels the generated text as a draft; it cannot verify every natural-language claim. Invalid/unavailable model output falls back to extractive evidence. The CI tests that contract with a mocked provider, not a real Ollama instance.

## Failure handling

Redis Streams uses consumer groups, bounded stream length, expiring requests and consumer reclaim. A worker atomically acquires a per-job lease token, retries failed processing up to three times, commits terminal state only if it still holds the lease, and acknowledges the stream entry. Duplicate submissions return the original job ID if the canonical request is unchanged.

A stale worker can still perform redundant retrieval, but cannot overwrite a new worker's completed result. The default reclaim delay is 120 seconds; use a larger value for slow local LLMs. The local Redis container has persistence disabled to avoid retaining applicant data between demos; broker restarts lose queued jobs. For a production service, choose a durable encrypted queue, tenant quotas, TLS and access-controlled retention. Shared API keys are simple demo credentials, not a full OAuth identity system.

## Monitoring and benchmark

```bash
docker compose -f compose.discovery.yml --profile monitoring up -d prometheus grafana
python -m pip install -r requirements-platform.txt
python ops/discovery/benchmark.py
```

Prometheus: http://127.0.0.1:9091. Grafana: http://127.0.0.1:3002. Metrics have bounded status-class labels; no applicant information or job IDs appear in labels. The dashboard includes request rate, p95 latency, queue depth and completed/failed worker jobs.

The benchmark is 40 requests across four clients with a fixed fictional listing set, concept-hash embeddings and Qdrant. The CI budget is p95 under 5 seconds, zero failures, and the expected first-ranked listing. Consult workflow artifacts for actual measurements. This is not a throughput or accuracy promise for a trained model or a production service.

The smoke script is intended for a **fresh CI stack without a running worker**; it deliberately claims a queue entry under an abandoned consumer name, then starts the worker. It checks recovery, TTL, scope isolation, idempotency, rate limiting, vector retrieval, exact citations and metrics.

```bash
docker compose -f compose.discovery.yml down -v
rm -f ops/discovery/metrics-token.txt
```

## Deployment configuration

Render the Kubernetes manifests with kubectl kustomize ops/discovery/k8s. Set the image to a registry digest. Provision external Redis and Qdrant, and create a Secret named discovery-config containing DISCOVERY_API_KEYS, DISCOVERY_REDIS_URL, DISCOVERY_QDRANT_URL and any service credentials. Use encrypted links, ingress authentication/rate limiting, network policies, persistent infrastructure as appropriate and monitored key rotation. Do not deploy the unauthenticated demo publicly.

The manifests are validated in CI, not deployed to a live cluster. No cloud account resources are provisioned.
