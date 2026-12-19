"""Deterministic, profile-specific retrieval over a supplied listing batch.

BM25 is a text retrieval signal, not a probability of being hired. Skills
are scored from the supplied structured fields, with source-level provenance.
"""
from collections import Counter, defaultdict
import math
import re
import unicodedata

from .opportunity import ALIASES, assess_opportunity, canonical, skills
from .pipeline import _combined_risk

VERSION = "hybrid-bm25-v1"
WEIGHTS = {"text": 0.55, "skills": 0.45}
K1, B = 1.2, 0.75


def normalize(value):
    return " ".join(unicodedata.normalize("NFKC", str(value or "")).casefold().split())


def tokens(text):
    """Preserve programming language punctuation: C, C++, C# are different."""
    words = re.findall(r"(?<!\w)\.net\b|[a-z0-9]+(?:\+\+|#|(?:\.[a-z0-9]+)+)?",
                       normalize(text))
    return [ALIASES.get(word, word) for word in words]


def group_key(job):
    company = normalize(job["company"])
    req = normalize(job.get("requisition_id"))
    if req:
        return ("requisition", company, req)
    return ("fallback", company, normalize(job["title"]), normalize(job.get("location")))


def bm25(query, counts, document_length, average_length, df, size):
    denominator_length = K1 * (1 - B + B * document_length / average_length)
    total = 0.0
    for token in sorted(set(query)):
        tf = counts[token]
        if not tf:
            continue
        idf = math.log1p((size - df[token] + 0.5) / (df[token] + 0.5))
        total += idf * tf * (K1 + 1) / (tf + denominator_length)
    return total


def _document(job):
    return tokens(" ".join((job["title"], job.get("description", ""),
                            " ".join(canonical(s) for s in skills(job.get("skills"))))))


def rank(jobs, profile, limit=20):
    """Group records, compute corpus statistics, then score and explain."""
    if len({j["id"] for j in jobs}) != len(jobs):
        raise ValueError("Each source listing ID must be unique")
    grouped = defaultdict(list)
    for job in jobs:
        grouped[group_key(job)].append(job)
    groups = [sorted(grouped[key], key=lambda j: j["id"]) for key in sorted(grouped)]
    # One vote in document frequency per group. Score each source separately so
    # a long duplicate copy cannot dilute the strongest independent evidence.
    corpora = [[Counter(_document(j)) for j in group] for group in groups]
    df = Counter(token for sources in corpora
                 for token in set().union(*(set(source) for source in sources)))
    lengths = [max((sum(doc.values()) for doc in sources), default=0) for sources in corpora]
    average = max(sum(lengths) / max(1, len(lengths)), 1.0)
    query = tokens(" ".join(canonical(s) for s in skills(profile.get("skills", []))))
    rows = []
    for group, sources in zip(groups, corpora):
        representative = group[0]
        scored = [(bm25(query, doc, sum(doc.values()), average, df, len(groups)), j["id"])
                  for j, doc in zip(group, sources)]
        best_raw, best_id = min(scored, key=lambda item: (-item[0], item[1]))
        # Use a fixed monotone saturation function (not min-max scaling).
        text_score = best_raw / (best_raw + 1.0)
        display, provenance = {}, defaultdict(list)
        for source in group:
            for skill in skills(source.get("skills", [])):
                key = canonical(skill)
                display.setdefault(key, skill)
                provenance[key].append(source["id"])
        merged = dict(representative, skills=[display[key] for key in sorted(display)])
        active = next((j["application_status"] for j in group
                       if j.get("application_status") in ("applied", "applying", "pending_retry")), None)
        evidence = assess_opportunity(merged, profile, active or representative.get("application_status"),
                                      profile.get("preferred_locations", []))
        skill_score = (evidence["score"] or 0) / 100
        # A missing structured skill list is unknown, not a zero skill overlap.
        score = (WEIGHTS["text"] * text_score + WEIGHTS["skills"] * skill_score
                 if display else text_score)
        conflicts = [field for field in ("title", "location", "experience")
                     if len({normalize(j.get(field)) for j in group if normalize(j.get(field))}) > 1]
        if conflicts:
            evidence["cautions"].append("Source disagreement: " + ", ".join(conflicts))
            if evidence["recommendation"] != "already_in_progress":
                evidence["recommendation"] = "review"
        rows.append({
            "id": representative["id"], "title": representative["title"],
            "company": representative["company"], "location": representative.get("location", ""),
            "source_ids": [j["id"] for j in group],
            "score": round(score, 6),
            "ranking": {"bm25": round(best_raw, 6), "text_score": round(text_score, 6),
                        "skill_coverage": evidence["score"], "best_text_source": best_id},
            "skill_sources": dict(sorted(provenance.items())),
            "conflicts": conflicts,
            "evidence": evidence,
            "listing_risk": _combined_risk([j.get("description", "") for j in group]),
        })
    rows.sort(key=lambda r: (-r["score"], r["id"]))
    return {"ranking_version": VERSION, "input_count": len(jobs), "unique_count": len(groups),
            "duplicates_removed": len(jobs) - len(groups), "results": rows[:limit]}
