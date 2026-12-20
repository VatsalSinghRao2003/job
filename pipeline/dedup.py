"""Duplicate job detection & multi-source consolidation helpers."""

from __future__ import annotations

import re
from typing import Any

from .extractors import canonicalize_url
from .models import NormalizedJob


def _tokenize(text: str | None) -> set[str]:
    if not text:
        return set()
    return {tok for tok in re.findall(r"[a-z0-9]{3,}", text.lower()) if tok not in {"the", "and", "for", "with", "you", "will", "are", "this", "that", "from", "our", "have"}}


def jaccard_similarity(text_a: str | None, text_b: str | None) -> float:
    ta, tb = _tokenize(text_a), _tokenize(text_b)
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


def find_matching_existing_job(
    candidate: NormalizedJob,
    existing_jobs: list[dict[str, Any]],
    existing_sources_by_job: dict[str, list[dict[str, Any]]] | None = None,
) -> tuple[dict[str, Any] | None, str | None]:
    """Identify whether `candidate` matches an existing consolidated job.

    Returns (matching_job_dict, match_reason) or (None, None).
    Checks:
    1. Exact content hash
    2. Exact canonical external_job_id (from same company or source)
    3. Exact normalized application URL (including preserved Naukri link from AmbitionBox!)
    4. Exact canonical company + title + compatible location
    5. Same company + high title similarity + description similarity
    """
    cand_app_url = canonicalize_url(candidate.application_url)
    cand_job_url = canonicalize_url(candidate.job_url)

    for job in existing_jobs:
        if job.get("content_hash") == candidate.content_hash:
            return job, "exact_content_hash"

    for job in existing_jobs:
        job_id = str(job["id"])
        sources = (existing_sources_by_job or {}).get(job_id, [])

        # External job ID match
        if candidate.external_job_id:
            if job.get("canonical_external_id") == candidate.external_job_id and (
                job.get("company_normalized") == candidate.company_normalized
            ):
                return job, "external_job_id"
            for src in sources:
                if (
                    src.get("external_job_id") == candidate.external_job_id
                    and job.get("company_normalized") == candidate.company_normalized
                ):
                    return job, "source_external_job_id"

        # Application URL / preserved Naukri URL match
        existing_app_url = canonicalize_url(job.get("application_url"))
        existing_job_url = canonicalize_url(job.get("job_url"))
        if cand_app_url and cand_app_url in {existing_app_url, existing_job_url}:
            return job, "application_url"
        if cand_job_url and cand_job_url in {existing_app_url, existing_job_url}:
            return job, "job_url"
        for src in sources:
            s_url = canonicalize_url(src.get("source_url"))
            s_app = canonicalize_url(src.get("application_url"))
            if cand_app_url and cand_app_url in {s_url, s_app}:
                return job, "source_application_url"
            if cand_job_url and cand_job_url in {s_url, s_app}:
                return job, "source_url"

        # Company + title + location / description similarity
        if job.get("company_normalized") != candidate.company_normalized:
            continue

        title_sim = jaccard_similarity(job.get("title_normalized"), candidate.title_normalized)
        exact_title = job.get("title_normalized") == candidate.title_normalized

        if exact_title:
            loc_a = (job.get("location_normalized") or "").strip()
            loc_b = (candidate.location_normalized or "").strip()
            if not loc_a or not loc_b or loc_a == loc_b or loc_a in loc_b or loc_b in loc_a:
                return job, "company_title_location"
            # Different location text — only merge if description is clearly identical
            if jaccard_similarity(job.get("description"), candidate.description) >= 0.72:
                return job, "company_title_description"

        if title_sim >= 0.75:
            desc_sim = jaccard_similarity(job.get("description"), candidate.description)
            if desc_sim >= 0.55:
                return job, "company_similar_title_description"

    return None, None
