from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from typing import Any, Dict, List, Tuple


def inverted_index_to_text(index: Dict[str, List[int]] | None) -> str:
    if not index:
        return ""
    positions = []
    for word, locs in index.items():
        for loc in locs:
            positions.append((loc, word))
    return " ".join(word for _, word in sorted(positions))


def clean_id(openalex_id: str | None) -> str | None:
    if not openalex_id:
        return None
    return openalex_id.rstrip("/").split("/")[-1]


def normalize_text(text: str) -> List[str]:
    words = re.findall(r"[a-zA-Z][a-zA-Z0-9\-]+", text.lower())
    stop = {
        "the", "and", "for", "with", "from", "that", "this", "into", "using", "use", "are", "was",
        "were", "between", "through", "based", "analysis", "study", "studies", "research", "paper",
        "role", "roles", "new", "novel", "approach", "model", "models", "method", "methods",
    }
    return [w for w in words if len(w) > 2 and w not in stop]


def primary_topic_name(work: Dict[str, Any]) -> str | None:
    topic = work.get("primary_topic") or {}
    return topic.get("display_name")


def work_keywords(work: Dict[str, Any]) -> List[str]:
    keywords = []
    for kw in work.get("keywords") or []:
        if isinstance(kw, dict) and kw.get("display_name"):
            keywords.append(kw["display_name"])
    return keywords


def work_url(work: Dict[str, Any]) -> str | None:
    if work.get("doi"):
        return work["doi"]
    loc = work.get("primary_location") or {}
    landing = loc.get("landing_page_url")
    return landing or work.get("id")


def extract_candidates(works: List[Dict[str, Any]], institution_id: str) -> List[Dict[str, Any]]:
    target_short = clean_id(institution_id)
    by_author = defaultdict(lambda: {
        "author_id": None,
        "name": None,
        "orcid": None,
        "matching_works": [],
        "years": Counter(),
        "topics": Counter(),
        "keywords": Counter(),
        "citations": 0,
        "first_author_count": 0,
        "last_author_count": 0,
        "corresponding_count": 0,
    })

    for work in works:
        title = work.get("display_name") or "Untitled work"
        year = work.get("publication_year")
        cited_by = work.get("cited_by_count") or 0
        topic = primary_topic_name(work)
        keywords = work_keywords(work)

        for authorship in work.get("authorships") or []:
            author = authorship.get("author") or {}
            author_id = author.get("id")
            if not author_id:
                continue

            affil_ids = set()
            for inst in authorship.get("institutions") or []:
                inst_id = clean_id(inst.get("id"))
                if inst_id:
                    affil_ids.add(inst_id)
            for aff in authorship.get("affiliations") or []:
                for inst_id in aff.get("institution_ids") or []:
                    short = clean_id(inst_id)
                    if short:
                        affil_ids.add(short)

            if target_short not in affil_ids:
                continue

            rec = by_author[author_id]
            rec["author_id"] = author_id
            rec["name"] = author.get("display_name")
            rec["orcid"] = author.get("orcid")
            rec["matching_works"].append({
                "title": title,
                "year": year,
                "cited_by_count": cited_by,
                "doi": work.get("doi"),
                "url": work_url(work),
                "openalex_id": work.get("id"),
                "primary_topic": topic,
                "keywords": keywords,
                "type": work.get("type"),
                "publication_date": work.get("publication_date"),
            })
            if year:
                rec["years"][year] += 1
            if topic:
                rec["topics"][topic] += 1
            for kw in keywords:
                rec["keywords"][kw] += 1
            rec["citations"] += cited_by

            pos = authorship.get("author_position")
            if pos == "first":
                rec["first_author_count"] += 1
            elif pos == "last":
                rec["last_author_count"] += 1
            if authorship.get("is_corresponding"):
                rec["corresponding_count"] += 1

    return list(by_author.values())


def score_candidates(candidates: List[Dict[str, Any]], from_year: int) -> List[Dict[str, Any]]:
    if not candidates:
        return []
    max_matches = max(len(c["matching_works"]) for c in candidates) or 1
    max_cites = max(c["citations"] for c in candidates) or 1
    currentish_year = max([from_year] + [y for c in candidates for y in c["years"].keys() if y])

    ranked = []
    for c in candidates:
        match_count = len(c["matching_works"])
        recent_count = sum(v for y, v in c["years"].items() if y and y >= max(from_year, currentish_year - 4))
        last_corr_or_last = c["last_author_count"] + c["corresponding_count"]

        volume_score = match_count / max_matches
        citation_score = math.log1p(c["citations"]) / math.log1p(max_cites) if max_cites else 0
        recency_score = min(recent_count / 5, 1)
        pi_proxy_score = min(last_corr_or_last / 3, 1)

        # Weighted for graduate-student matching: fit and recent activity matter more than citations.
        score = (
            0.38 * volume_score +
            0.32 * recency_score +
            0.15 * pi_proxy_score +
            0.15 * citation_score
        )

        c = dict(c)
        c["match_score"] = round(score * 100, 1)
        c["recent_matching_works"] = recent_count
        c["pi_proxy_count"] = last_corr_or_last
        c["top_topics"] = c["topics"].most_common(8)
        c["top_keywords"] = c["keywords"].most_common(12)
        ranked.append(c)

    return sorted(ranked, key=lambda x: x["match_score"], reverse=True)


def candidate_profile_text(candidate: Dict[str, Any]) -> Counter:
    bag = Counter()
    for topic, count in candidate.get("top_topics", []):
        for token in normalize_text(topic):
            bag[token] += 3 * count
    for kw, count in candidate.get("top_keywords", []):
        for token in normalize_text(kw):
            bag[token] += 2 * count
    for w in candidate.get("matching_works", [])[:20]:
        for token in normalize_text(w.get("title") or ""):
            bag[token] += 1
    return bag


def cosine(a: Counter, b: Counter) -> float:
    keys = set(a) | set(b)
    dot = sum(a[k] * b[k] for k in keys)
    norm_a = math.sqrt(sum(v * v for v in a.values()))
    norm_b = math.sqrt(sum(v * v for v in b.values()))
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)


def similar_candidates(target: Dict[str, Any], candidates: List[Dict[str, Any]], n: int = 5) -> List[Tuple[Dict[str, Any], float]]:
    target_bag = candidate_profile_text(target)
    sims = []
    for other in candidates:
        if other.get("author_id") == target.get("author_id"):
            continue
        sim = cosine(target_bag, candidate_profile_text(other))
        if sim > 0:
            sims.append((other, sim))
    return sorted(sims, key=lambda x: x[1], reverse=True)[:n]


def works_by_year_df(candidate: Dict[str, Any]):
    import pandas as pd
    rows = [{"year": int(y), "works": int(c)} for y, c in candidate.get("years", {}).items() if y]
    if not rows:
        return pd.DataFrame(columns=["year", "works"])
    return pd.DataFrame(rows).sort_values("year")


def works_table(candidate: Dict[str, Any]):
    import pandas as pd
    rows = []
    for w in sorted(candidate.get("matching_works", []), key=lambda x: (x.get("year") or 0, x.get("cited_by_count") or 0), reverse=True):
        rows.append({
            "Year": w.get("year"),
            "Title": w.get("title"),
            "Topic": w.get("primary_topic"),
            "Citations": w.get("cited_by_count"),
            "URL": w.get("url"),
        })
    return pd.DataFrame(rows)
