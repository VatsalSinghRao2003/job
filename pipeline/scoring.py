"""Explainable 0-100 job matching engine with configurable weights & relaxed eligibility."""

from __future__ import annotations

import re
from datetime import date, datetime

from .experience import calculate_experience_years, classify_experience
from .extractors import normalize_location, normalize_title
from .freshness import categorize_freshness
from .models import CandidateProfile, JobMatchResult

# Semantic role token families for Java backend / full-stack relevance
_STRONG_ROLE_TERMS = {
    "java": 1.0,
    "spring": 1.0,
    "spring boot": 1.0,
    "microservices": 0.95,
    "backend": 0.92,
    "back-end": 0.92,
    "back end": 0.92,
    "sde": 0.90,
    "sde 1": 0.98,
    "software engineer": 0.88,
    "software development engineer": 0.90,
    "software developer": 0.86,
    "application developer": 0.85,
    "associate software engineer": 0.92,
    "programmer analyst": 0.80,
    "full stack": 0.85,
    "fullstack": 0.85,
    "api developer": 0.88,
    "platform engineer": 0.78,
    "member of technical staff": 0.85,
    "mts": 0.80,
    "engineer": 0.60,
    "developer": 0.65,
}

_NEGATIVE_ROLE_TERMS = {
    "ios",
    "android",
    "flutter",
    "react native",
    "qa manual",
    "manual tester",
    "sales",
    "hr ",
    "recruiter",
    "marketing",
    "accountant",
    "graphic designer",
    "devops lead",
    "principal",
    "staff engineer",
    "director",
    "vp ",
    "engineering manager",
    "architect",
}


def _normalize_weights(weights: dict[str, float]) -> dict[str, float]:
    keys = ["skills", "role", "experience", "location", "salary", "freshness"]
    raw = {k: max(float(weights.get(k, 0.0)), 0.0) for k in keys}
    total = sum(raw.values())
    if total <= 0:
        return {
            "skills": 35.0,
            "role": 20.0,
            "experience": 15.0,
            "location": 10.0,
            "salary": 10.0,
            "freshness": 10.0,
        }
    return {k: (v / total) * 100.0 for k, v in raw.items()}


def _score_skills(
    job_skills: list[str],
    description: str | None,
    title: str,
    profile: CandidateProfile,
) -> tuple[float, list[str], list[str], str]:
    primary_norm = {s.lower().strip(): s for s in profile.primary_skills}
    secondary_norm = {s.lower().strip(): s for s in profile.secondary_skills}
    other_norm = {s.lower().strip(): s for s in profile.other_skills}
    all_candidate = {**other_norm, **secondary_norm, **primary_norm}

    job_norm = {s.lower().strip(): s for s in job_skills}

    # Check direct title/desc presence too for robustness
    combined_low = f"{title} {description or ''}".lower()

    matched_primary: list[str] = []
    matched_secondary: list[str] = []
    matched_other: list[str] = []
    missing_skills: list[str] = []

    for j_low, j_orig in job_norm.items():
        if j_low in primary_norm:
            matched_primary.append(primary_norm[j_low])
        elif j_low in secondary_norm:
            matched_secondary.append(secondary_norm[j_low])
        elif j_low in other_norm:
            matched_other.append(other_norm[j_low])
        else:
            missing_skills.append(j_orig)

    # Deduplicate matched
    matched_all = list(dict.fromkeys(matched_primary + matched_secondary + matched_other))

    # If no explicit skills extracted from job, neutral-moderate ratio rather than 0
    if not job_norm:
        if any(k in combined_low for k in ("java", "spring", "backend", "api", "sql")):
            return 0.65, ["Java/Backend (inferred)"], [], "Limited structured skills listed; inferred backend relevance."
        return 0.45, [], [], "No structured skills extracted from listing (neutral treatment)."

    # Weighted coverage: matching primary skills gives strong signal
    primary_bonus = min(len(matched_primary) * 0.22, 0.80)
    secondary_bonus = min(len(matched_secondary) * 0.10, 0.25)
    coverage = len(matched_all) / max(len(job_norm), 1)
    ratio = min(0.55 * coverage + 0.45 * min(primary_bonus + secondary_bonus, 1.0), 1.0)

    # Extra boost when core Java + Spring Boot both match
    matched_low = {s.lower() for s in matched_all}
    if ("java" in matched_low or "core java" in matched_low) and "spring boot" in matched_low:
        ratio = max(ratio, 0.90)

    # Check how many candidate skills aren't even relevant — avoid punishing broad JD lists
    if not matched_all and all_candidate:
        ratio = 0.15

    note = f"{len(matched_all)} of {len(job_norm)} listed skills match ({len(matched_primary)} primary)."
    return round(ratio, 4), matched_all, sorted(missing_skills, key=str.lower)[:12], note


def _score_role(title: str, profile: CandidateProfile) -> tuple[float, str]:
    t_norm = normalize_title(title)
    t_tokens = set(t_norm.split())

    # Exact or substring match with user's target designations
    for target in profile.target_designations:
        target_norm = normalize_title(target)
        if not target_norm:
            continue
        if target_norm == t_norm:
            return 1.0, f"Exact target role match: {target}"
        if target_norm in t_norm or t_norm in target_norm:
            return 0.95, f"Strong role match with target designation: {target}"

    best_semantic = 0.0
    matched_term = None
    for term, score in _STRONG_ROLE_TERMS.items():
        if re.search(rf"(?<![a-z0-9]){re.escape(term)}(?![a-z0-9])", t_norm):
            if score > best_semantic:
                best_semantic = score
                matched_term = term

    # Jaccard overlap with target titles as fallback
    best_overlap = 0.0
    for target in profile.target_designations:
        tgt_tokens = set(normalize_title(target).split())
        if tgt_tokens and t_tokens:
            overlap = len(t_tokens & tgt_tokens) / len(t_tokens | tgt_tokens)
            best_overlap = max(best_overlap, overlap)

    ratio = max(best_semantic, best_overlap * 0.95)

    # Gentle reduction for obviously unrelated roles (never hard-reject!)
    if any(neg in f" {t_norm} " for neg in _NEGATIVE_ROLE_TERMS) and "java" not in t_norm:
        ratio = min(ratio, 0.25)
        return ratio, f"Role title '{title}' appears less aligned with backend/Java targets."

    if ratio >= 0.85:
        return ratio, f"Semantically similar to target roles ({matched_term or 'title overlap'})."
    if ratio >= 0.55:
        return ratio, f"Moderately related engineering role ({matched_term or 'partial overlap'})."
    return max(ratio, 0.20), "Title differs from target designations; review description."


def _score_location(
    location: str | None,
    is_remote: bool,
    is_excluded: bool,
    profile: CandidateProfile,
) -> tuple[float, str, str, str | None]:
    norm = normalize_location(location)
    if not norm:
        return 0.55, "unknown", "Location not specified (neutral).", None

    if is_remote:
        return 1.0, "priority_remote", "Remote role — matches priority preference.", None

    priority = [normalize_location(loc) for loc in profile.priority_locations if loc.strip()]
    if any(p and p in norm for p in priority):
        return 1.0, "priority_city", f"Matches priority location ({location}).", None

    if is_excluded:
        return (
            0.15,
            "excluded",
            f"Location '{location}' is in your excluded list.",
            f"Excluded location preference ({location}). Relocation would be required.",
        )

    secondary = [normalize_location(loc) for loc in profile.secondary_locations if loc.strip()]
    if any(s and s in norm for s in secondary):
        return 0.72, "secondary_relocation", f"Acceptable city ({location}); relocation required.", "Relocation required."

    if norm == "india":
        return 0.65, "india_unspecified", "India (city not specified).", None

    return 0.50, "other_indian_city", f"Other location ({location}); relocation required.", "Relocation required."


def _score_salary(
    salary_min: float | None,
    salary_max: float | None,
    profile: CandidateProfile,
) -> tuple[float, str, str]:
    if salary_min is None and salary_max is None:
        return 0.65, "undisclosed", "Salary undisclosed (neutral treatment; job included)."

    min_pref = profile.min_salary_lpa or 10.0
    target_pref = profile.target_salary_lpa or 15.0

    # Use upper bound if available to judge upside, else min
    best = salary_max if salary_max is not None else salary_min
    low = salary_min if salary_min is not None else salary_max
    assert best is not None and low is not None

    if best >= target_pref:
        return 1.0, "meets_target", f"Salary meets/exceeds target (₹{min_pref:g}–{target_pref:g}+ LPA)."
    if best >= min_pref:
        return 0.85, "within_range", f"Salary overlaps target preference (₹{min_pref:g}–{target_pref:g} LPA)."
    if best >= min_pref * 0.75:
        return 0.55, "slightly_below", f"Salary slightly below ₹{min_pref:g} LPA preference (preference only)."
    return 0.35, "below_preference", f"Salary below ₹{min_pref:g} LPA preference (not rejected)."


def score_job(
    job: dict,
    profile: CandidateProfile,
    *,
    as_of_date: date | None = None,
    now: datetime | None = None,
) -> JobMatchResult:
    """Compute explainable 0-100 match score with full breakdown & warnings."""
    weights = _normalize_weights(profile.score_weights)
    candidate_years = calculate_experience_years(profile.employment_start_date, as_of=as_of_date)

    title = job.get("title") or ""
    description = job.get("description")
    skills = list(job.get("skills") or [])
    location = job.get("location")
    is_remote = bool(job.get("is_remote"))
    is_excluded = bool(job.get("is_excluded_location"))
    exp_min = job.get("experience_min")
    exp_max = job.get("experience_max")
    exp_text = job.get("experience_text")
    has_exp_conflict = bool(job.get("has_experience_conflict"))
    sal_min = job.get("salary_min")
    sal_max = job.get("salary_max")
    posted_at = job.get("posted_at")
    shared_at = job.get("shared_at")

    sk_ratio, matched_skills, missing_skills, sk_note = _score_skills(skills, description, title, profile)
    role_ratio, role_note = _score_role(title, profile)
    exp_cat, exp_ratio, exp_note, exp_warning = classify_experience(
        candidate_years,
        exp_min,
        exp_max,
        exp_text=exp_text,
        relaxed_mode=profile.relaxed_eligibility_mode,
    )
    loc_ratio, loc_type, loc_note, loc_warning = _score_location(location, is_remote, is_excluded, profile)
    sal_ratio, sal_type, sal_note = _score_salary(sal_min, sal_max, profile)
    fresh_cat, fresh_ratio, fresh_note = categorize_freshness(posted_at, shared_at=shared_at, now=now)

    skills_pts = round(sk_ratio * weights["skills"], 2)
    role_pts = round(role_ratio * weights["role"], 2)
    exp_pts = round(exp_ratio * weights["experience"], 2)
    loc_pts = round(loc_ratio * weights["location"], 2)
    sal_pts = round(sal_ratio * weights["salary"], 2)
    fresh_pts = round(fresh_ratio * weights["freshness"], 2)
    total = round(min(skills_pts + role_pts + exp_pts + loc_pts + sal_pts + fresh_pts, 100.0), 2)

    reasons: list[str] = []
    if matched_skills:
        reasons.append(f"Matching skills: {', '.join(matched_skills[:6])}")
    if role_ratio >= 0.80:
        reasons.append(role_note)
    if exp_cat in {"exact_match", "entry_level_fresher", "good_match"}:
        reasons.append(exp_note)
    if loc_type in {"priority_remote", "priority_city"}:
        reasons.append(loc_note)
    if fresh_cat in {"last_3h", "last_24h"}:
        reasons.append(fresh_note)
    if not reasons:
        reasons.append("Retained under advisory ranking & relaxed eligibility mode.")

    warnings: list[str] = []
    if exp_warning:
        warnings.append(exp_warning)
    if has_exp_conflict:
        warnings.append("Conflicting experience requirements reported across sources — inspect all source observations.")
    if loc_warning:
        warnings.append(loc_warning)
    if sal_type == "below_preference":
        warnings.append(sal_note)
    if not description or len(description.strip()) < 60:
        confidence = "low"
        warnings.append("Limited job description available — confidence reduced, not rejected.")
    elif skills and posted_at is not None:
        confidence = "high"
    else:
        confidence = "medium"

    return JobMatchResult(
        total_score=total,
        skills_score=skills_pts,
        role_score=role_pts,
        experience_score=exp_pts,
        location_score=loc_pts,
        salary_score=sal_pts,
        freshness_score=fresh_pts,
        confidence=confidence,
        candidate_experience_years=candidate_years,
        experience_category=exp_cat,
        experience_diff_text=exp_note,
        matching_skills=matched_skills,
        missing_skills=missing_skills,
        location_match_type=loc_type,
        salary_match_type=sal_type,
        freshness_category=fresh_cat,
        recommendation_reasons=reasons,
        warnings=warnings,
        explanation={
            "weights": weights,
            "skills_note": sk_note,
            "role_note": role_note,
            "experience_note": exp_note,
            "location_note": loc_note,
            "salary_note": sal_note,
            "freshness_note": fresh_note,
            "relaxed_eligibility_mode": profile.relaxed_eligibility_mode,
        },
    )
