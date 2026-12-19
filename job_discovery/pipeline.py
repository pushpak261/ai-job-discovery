"""Offline portfolio adapter: exact deduplication and explainable screening."""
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
    reasons = [(label, points) for label, pattern, points in RISK_PATTERNS
               if re.search(pattern, description, re.I)]
    return {"score": min(100, sum(points for _, points in reasons)),
            "signals": [label for label, _ in reasons]}

def shortlist(jobs, profile):
    # Deduplicate by normalized title, company, location, not by external account identifiers.
    seen = set()
    unique = []
    for job in jobs:
        key = tuple(" ".join(job.get(field, "").casefold().split())
                    for field in ("title", "company", "location"))
        if key not in seen:
            seen.add(key)
            unique.append(job)
    texts = [" ".join((j["title"], j["description"], " ".join(j["skills"]))) for j in unique]
    # Reuse the original project's tokenizer to calculate corpus document frequencies.
    tokenizer = VectorSimilarityFilter([])
    frequencies = Counter(token for text in texts for token in set(tokenizer._tokenize(text)))
    scorer = VectorSimilarityFilter(profile["skills"], dict(frequencies), len(texts))
    result = []
    for job, text in zip(unique, texts):
        evidence = assess_opportunity(job, profile, job.get("application_status"),
                                      profile.get("preferred_locations", []))
        result.append({"id": job["id"], "title": job["title"], "company": job["company"],
                       "similarity": round(scorer.get_similarity_score(text), 4),
                       "evidence": evidence, "listing_risk": risk_signals(job["description"])})
    result.sort(key=lambda row: (-row["similarity"], row["id"]))
    return {"input_count": len(jobs), "unique_count": len(unique),
            "duplicates_removed": len(jobs) - len(unique), "results": result}
