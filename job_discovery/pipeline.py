"""Offline portfolio adapter: exact deduplication and explainable screening."""
import json
import re
from collections import Counter
from .opportunity import assess_opportunity
from .similarity import VectorSimilarityFilter

RISK_PATTERNS = [
    ("Upfront payment language", r"\b(?:registration fee|upfront fee|security deposit)\b", 60),
    ("Unverified messaging channel", r"\b(?:whatsapp|telegram)\b", 20),
    ("Guaranteed offer language", r"\bguaranteed (?:job|offer|placement)\b", 25),
]

def risk_signals(description):
    return _combined_risk([description])


def _combined_risk(descriptions):
    reasons = [(label, points) for label, pattern, points in RISK_PATTERNS
               if any(re.search(pattern, text, re.I) for text in descriptions)]
    return {"score": min(100, sum(points for _, points in reasons)),
            "signals": [label for label, _ in reasons]}

def shortlist(jobs, profile):
    # Deduplicate by normalized title, company, location, not by external account identifiers.
    groups = {}
    for job in jobs:
        key = tuple(" ".join(job.get(field, "").casefold().split())
                    for field in ("title", "company", "location"))
        groups.setdefault(key, []).append(job)

    # Stable representative even for repeated source IDs and reordered batches.
    clusters = [sorted(groups[key], key=lambda job: (job["id"], json.dumps(job, sort_keys=True)))
                for key in sorted(groups)]
    unique = [cluster[0] for cluster in clusters]
    texts = [" ".join((j["title"], j["description"], " ".join(j["skills"]))) for j in unique]
    # Reuse the original project's tokenizer to calculate corpus document frequencies.
    tokenizer = VectorSimilarityFilter([])
    frequencies = Counter(token for text in texts for token in set(tokenizer._tokenize(text)))
    scorer = VectorSimilarityFilter(profile["skills"], dict(frequencies), len(texts))
    result = []
    for job, text, cluster in zip(unique, texts, clusters):
        active = next((item["application_status"] for item in cluster
                       if item.get("application_status") in ("applied", "applying", "pending_retry")), None)
        evidence = assess_opportunity(job, profile, active or job.get("application_status"),
                                      profile.get("preferred_locations", []))
        result.append({"id": job["id"], "title": job["title"], "company": job["company"],
                       "similarity": round(scorer.get_similarity_score(text), 4),
                       "evidence": evidence, "source_ids": [item["id"] for item in cluster],
                       "listing_risk": _combined_risk([item["description"] for item in cluster])})
    result.sort(key=lambda row: (-row["similarity"], row["id"]))
    return {"input_count": len(jobs), "unique_count": len(unique),
            "duplicates_removed": len(jobs) - len(unique), "results": result}
