"""Batch-scoped semantic retrieval. No applicant content leaves configured services."""
import hashlib
import math
import os
import re
import uuid

import httpx

from .ranking import rank, tokens
from .opportunity import canonical

# A deterministic fallback for an offline demo, not pretrained embeddings.
CONCEPTS = {
    "kubernetes": ("kubernetes", "k8s", "container orchestration", "container orchestrator"),
    "docker": ("docker", "containerization", "container images"),
    "postgresql": ("postgresql", "postgres", "relational database", "relational databases"),
    "kafka": ("kafka", "event streaming", "event stream", "message broker"),
    "spring boot": ("spring boot", "springboot", "spring framework"),
    "rest": ("rest api", "restful", "http api", "web api", "rest apis"),
    "observability": ("observability", "prometheus", "grafana", "metrics monitoring"),
    "machine learning": ("machine learning", "ml models", "model training"),
    "react": ("react", "reactjs", "react.js", "react components"),
    "typescript": ("typescript", "typed javascript"),
}


def normalize_vector(values):
    magnitude = math.sqrt(sum(v*v for v in values))
    return [float(v / magnitude) for v in values] if magnitude else [0.0] * len(values)


class ConceptEmbedder:
    name = "concept-hash-v1"
    dimension = 256

    def encode(self, texts):
        vectors = []
        for text in texts:
            clean = " ".join(text.casefold().split())
            vector = [0.0] * self.dimension
            for word in tokens(text):
                slot = int.from_bytes(hashlib.sha256(word.encode()).digest()[:4], "big") % self.dimension
                vector[slot] += 1
            # Reserved dimensions avoid collisions between curated concepts.
            vector.extend(0.0 for _ in CONCEPTS)
            for index, phrases in enumerate(CONCEPTS.values()):
                if any(re.search(r"(?<!\w)" + re.escape(phrase) + r"(?!\w)", clean) for phrase in phrases):
                    vector[self.dimension + index] = 3.0
            vectors.append(normalize_vector(vector))
        return vectors


class TransformerEmbedder:
    """Opt-in learned model; load a pinned local model directory, never fetch during a request."""
    def __init__(self, path):
        from pathlib import Path
        if not Path(path).is_dir():
            raise ValueError("DISCOVERY_MODEL_PATH must be a local model directory")
        from sentence_transformers import SentenceTransformer
        self.model = SentenceTransformer(path, local_files_only=True, trust_remote_code=False)
        self.name = "local-sentence-transformer"

    def encode(self, texts):
        return self.model.encode(texts, normalize_embeddings=True, show_progress_bar=False).tolist()


class MemoryIndex:
    name = "memory"

    def scores(self, vectors, query):
        return [sum(x*y for x,y in zip(vector, query)) for vector in vectors]


class QdrantIndex:
    """Shared collections partitioned by a random batch ID; only vectors and IDs are indexed."""
    name = "qdrant"

    def __init__(self, url, api_key=None, client=None):
        self.client = client or httpx.Client(base_url=url.rstrip("/"), timeout=10,
                                             headers={"api-key": api_key} if api_key else {})

    def scores(self, vectors, query):
        if not vectors or len(query) == 0:
            return []
        if not any(query):
            return [0.0] * len(vectors)
        # The collection is shared by dimension; a batch never searches vectors from another batch.
        collection = f"discovery_vectors_{len(query)}"
        path = f"/collections/{collection}"
        response = self.client.get(path)
        if response.status_code == 404:
            response = self.client.put(path,json={"vectors":{"size":len(query),"distance":"Cosine"}})
            if response.status_code not in (200,201):
                # Another replica may have created the collection concurrently.
                self.client.get(path).raise_for_status()
        else:
            response.raise_for_status()
        batch = str(uuid.uuid4())
        selector = {"must":[{"key":"batch","match":{"value":batch}}]}
        points = [{"id":str(uuid.uuid4()),"vector":vector,"payload":{"batch":batch,"position":i}}
                  for i,vector in enumerate(vectors) if any(vector)]
        scores = [0.0] * len(vectors)
        if not points:
            return scores
        try:
            self.client.put(f"{path}/points?wait=true", json={"points":points}).raise_for_status()
            response = self.client.post(f"{path}/points/query", json={
                "query":query,"filter":selector,"limit":len(points),"with_payload":True,
                "params":{"exact":True}
            })
            response.raise_for_status()
            for point in response.json()["result"]["points"]:
                payload = point["payload"]
                position = payload["position"]
                if payload["batch"] != batch or not 0 <= position < len(vectors):
                    raise RuntimeError("Unexpected vector index response")
                scores[position] = float(point["score"])
            return scores
        finally:
            self.client.post(f"{path}/points/delete?wait=true", json={"filter":selector}).raise_for_status()


def source_text(source):
    return " ".join([source["title"], source.get("description", ""), " ".join(source.get("skills", []))])


def evidence_quotes(sources, query, embedder, limit=3):
    # Retrieve exact spans, not generated claims. Titles are included when a description is absent.
    passages = []
    for source in sources:
        field = "description" if source.get("description") else "title"
        content = source.get(field, "")
        for match in re.finditer(r"[^.!?\n]+(?:[.!?]+|$)", content):
            raw = match.group()
            leading = len(raw) - len(raw.lstrip())
            quote = raw.strip()[:320]
            if quote:
                start = match.start() + leading
                passages.append({"source_id":source["id"],"field":field,"start":start,
                                 "end":start+len(quote),"quote":quote})
            if len(passages) >= 80:
                break
        if len(passages) >= 80:
            break
    if not passages:
        return []
    vectors = embedder.encode([p["quote"] for p in passages])
    scored = zip(MemoryIndex().scores(vectors, query), passages)
    return [p for score,p in sorted(scored,key=lambda r:(-r[0],r[1]["source_id"],r[1]["start"]))[:limit]
            if score > 0]


def retrieve(jobs, profile, limit=20, *, embedder=None, index=None):
    embedder, index = embedder or ConceptEmbedder(), index or MemoryIndex()
    # v2 owns deduplication, conflict handling, skills and risk semantics.
    baseline = rank(jobs, profile, len(jobs))
    by_id = {j["id"]:j for j in jobs}
    ordered = sorted(jobs, key=lambda j:j["id"])
    query_text = " ".join([*(canonical(s) for s in profile.get("skills", [])),profile.get("resume_text") or ""])
    vectors = embedder.encode([query_text]+[source_text(j) for j in ordered])
    query, documents = vectors[0],vectors[1:]
    values = index.scores(documents, query)
    semantic = {j["id"]:max(0.0,min(1.0,v)) for j,v in zip(ordered, values)}
    rows = []
    for row in baseline["results"]:
        best = min(row["source_ids"],key=lambda id:(-semantic[id],id))
        score = semantic[best]
        row["ranking"]["lexical_hybrid"] = row["score"]
        row["ranking"]["semantic_cosine"] = round(score,6)
        row["ranking"]["best_semantic_source"] = best
        row["score"] = round(0.65*row["score"]+0.35*score,6)
        rows.append(row)
    rows.sort(key=lambda r:(-r["score"],r["id"]))
    for row in rows[:limit]:
        quotes = evidence_quotes([by_id[s] for s in row["source_ids"]],query,embedder)
        row["explanation"] = {
            "method":"retrieval-grounded-extractive",
            "matched_skills":row["evidence"]["matching_skills"],
            "missing_skills":row["evidence"]["missing_skills"],
            "citations":quotes,
            "note":"Review the cited source text; similarity is not eligibility or a hiring prediction.",
        }
    return {**baseline,"ranking_version":"semantic-v3","embedding_model":embedder.name,
            "vector_index":index.name,"results":rows[:limit]}


def configured_retriever():
    path = os.getenv("DISCOVERY_MODEL_PATH")
    embedder = TransformerEmbedder(path) if path else ConceptEmbedder()
    url = os.getenv("DISCOVERY_QDRANT_URL")
    index = QdrantIndex(url,os.getenv("DISCOVERY_QDRANT_KEY")) if url else MemoryIndex()
    synth = None
    if os.getenv("DISCOVERY_OLLAMA_URL") and os.getenv("DISCOVERY_OLLAMA_MODEL"):
        from .grounding import LocalSynthesis
        synth = LocalSynthesis(os.environ["DISCOVERY_OLLAMA_URL"],os.environ["DISCOVERY_OLLAMA_MODEL"])

    def run(jobs,profile,limit):
        result = retrieve(jobs,profile,limit,embedder=embedder,index=index)
        if synth:
            for row in result["results"][:3]:
                draft = synth.summarize(row["explanation"])
                if draft:
                    row["explanation"]["generated_draft"] = draft
        return result
    return run
