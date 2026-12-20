"""Dynamic experience calculation, classification, and multi-source conflict reconciliation."""

from __future__ import annotations

from datetime import date
from typing import Any

from .models import ExperienceCategory


def calculate_experience_years(start_date: date, as_of: date | None = None) -> float:
    """Dynamically calculate experience in years from employment_start_date.

    Never hardcodes a stale experience value.
    """
    ref = as_of or date.today()
    if ref <= start_date:
        return 0.0
    days = (ref - start_date).days
    return round(days / 365.25, 2)


def format_experience_human(start_date: date, as_of: date | None = None) -> str:
    ref = as_of or date.today()
    if ref <= start_date:
        return "0 months (starting soon)"
    total_months = (ref.year - start_date.year) * 12 + (ref.month - start_date.month)
    if ref.day < start_date.day:
        total_months -= 1
    total_months = max(total_months, 0)
    years, months = divmod(total_months, 12)
    if years == 0:
        return f"{months} month{'s' if months != 1 else ''}"
    if months == 0:
        return f"{years} year{'s' if years != 1 else ''}"
    return f"{years} yr{'s' if years != 1 else ''} {months} mo"


def classify_experience(
    candidate_years: float,
    exp_min: float | None,
    exp_max: float | None,
    exp_text: str | None = None,
    relaxed_mode: bool = True,
) -> tuple[ExperienceCategory, float, str, str | None]:
    """Classify experience compatibility without ever rejecting a job.

    Returns (category, ratio_0_to_1, explanation_text, optional_warning).
    """
    low_text = (exp_text or "").lower()

    if exp_min is None and exp_max is None:
        return (
            "not_specified",
            0.70,  # Neutral positive — never penalize missing requirement harshly
            "Experience requirement not specified (eligible for matching).",
            None,
        )

    eff_min = exp_min if exp_min is not None else 0.0
    eff_max = exp_max

    if (
        "fresher" in low_text
        or "entry" in low_text
        or "new grad" in low_text
        or (eff_min == 0.0 and eff_max is not None and eff_max <= 1.0)
    ):
        return (
            "entry_level_fresher",
            0.95,
            f"Entry-level / fresher friendly ({exp_text or '0-1 yrs'}). You have {candidate_years:.1f} yrs.",
            None,
        )

    # Exact match: candidate lies inside [exp_min, exp_max] (or >= exp_min with no max)
    if candidate_years >= eff_min and (eff_max is None or candidate_years <= eff_max + 0.5):
        return (
            "exact_match",
            1.0,
            f"Exact match: {exp_text or f'{eff_min}+ yrs'} vs your {candidate_years:.1f} yrs.",
            None,
        )

    # Candidate has more experience than max
    if eff_max is not None and candidate_years > eff_max + 0.5:
        diff = round(candidate_years - eff_max, 1)
        return (
            "good_match",
            0.90,
            f"Good match: asks up to {eff_max:g} yrs, you have {candidate_years:.1f} yrs (+{diff} yrs).",
            None,
        )

    # Candidate has slightly less than minimum (<= 1.0 yr gap)
    gap = round(eff_min - candidate_years, 1)
    if gap <= 1.0:
        ratio = 0.78 if relaxed_mode else 0.60
        return (
            "slightly_higher",
            ratio,
            f"Slightly higher experience requested: asks {exp_min:g}+ yrs, you have {candidate_years:.1f} yrs (gap ~{gap} yr).",
            f"Requests ~{gap} yr more than your current {candidate_years:.1f} yrs — still worth applying.",
        )

    # Significantly higher (> 1.0 yr gap) — KEEP the job, add warning
    if gap <= 2.5:
        ratio = 0.50 if relaxed_mode else 0.30
    else:
        ratio = 0.30 if relaxed_mode else 0.15
    return (
        "significantly_higher",
        ratio,
        f"Significantly higher experience requested: asks {exp_min:g}+ yrs, you have {candidate_years:.1f} yrs (gap ~{gap} yrs).",
        f"Experience gap of ~{gap} yrs ({exp_text or f'{eff_min}+ yrs'} requested vs {candidate_years:.1f} yrs current). Not discarded under relaxed eligibility mode.",
    )


def _exp_signature(obs: dict[str, Any]) -> tuple[float | None, float | None] | None:
    emin = obs.get("experience_min")
    emax = obs.get("experience_max")
    if emin is None and emax is None:
        return None
    return (round(float(emin), 1) if emin is not None else None, round(float(emax), 1) if emax is not None else None)


def _salary_signature(obs: dict[str, Any]) -> tuple[float | None, float | None] | None:
    smin = obs.get("salary_min")
    smax = obs.get("salary_max")
    if smin is None and smax is None:
        return None
    return (round(float(smin), 1) if smin is not None else None, round(float(smax), 1) if smax is not None else None)


def reconcile_observations(observations: list[dict[str, Any]]) -> dict[str, Any]:
    """Reconcile multiple source observations for one vacancy.

    Rules:
    1. Prefer official employer listing when available.
    2. Detect disagreements in experience and salary across sources.
    3. Never silently choose the highest experience requirement.
    4. Preserve all distinct observations (handled by caller/storage).
    """
    if not observations:
        return {
            "experience_min": None,
            "experience_max": None,
            "experience_text": None,
            "has_experience_conflict": False,
            "salary_min": None,
            "salary_max": None,
            "salary_text": None,
            "has_salary_conflict": False,
            "official_source_present": False,
            "experience_sources": [],
            "salary_sources": [],
        }

    official_obs = [o for o in observations if o.get("is_official")]
    official_present = bool(official_obs)

    exp_sigs = {sig for o in observations if (sig := _exp_signature(o)) is not None}
    has_exp_conflict = len(exp_sigs) > 1

    sal_sigs = {sig for o in observations if (sig := _salary_signature(o)) is not None}
    has_sal_conflict = len(sal_sigs) > 1

    # Choose canonical experience: prefer official if it specifies or explicitly says not specified;
    # otherwise choose the LOWEST minimum requirement (relaxed eligibility — never silently pick highest!)
    chosen_exp = None
    if official_obs:
        chosen_exp = official_obs[0]
    else:
        with_exp = [o for o in observations if _exp_signature(o) is not None]
        if with_exp:
            chosen_exp = sorted(
                with_exp,
                key=lambda o: (
                    float(o["experience_min"]) if o.get("experience_min") is not None else 0.0,
                    float(o["experience_max"]) if o.get("experience_max") is not None else 99.0,
                ),
            )[0]
        else:
            chosen_exp = observations[0]

    # Choose canonical salary: prefer official with salary, else first with salary
    chosen_sal = None
    official_with_sal = [o for o in official_obs if _salary_signature(o) is not None]
    if official_with_sal:
        chosen_sal = official_with_sal[0]
    else:
        with_sal = [o for o in observations if _salary_signature(o) is not None]
        chosen_sal = with_sal[0] if with_sal else observations[0]

    exp_sources = [
        {
            "source_name": o.get("source_name"),
            "experience_text": o.get("experience_text") or "Not specified",
            "experience_min": o.get("experience_min"),
            "experience_max": o.get("experience_max"),
            "is_official": bool(o.get("is_official")),
        }
        for o in observations
    ]

    salary_sources = [
        {
            "source_name": o.get("source_name"),
            "salary_text": o.get("salary_text") or "Not disclosed",
            "salary_min": o.get("salary_min"),
            "salary_max": o.get("salary_max"),
            "is_official": bool(o.get("is_official")),
        }
        for o in observations
    ]

    return {
        "experience_min": chosen_exp.get("experience_min"),
        "experience_max": chosen_exp.get("experience_max"),
        "experience_text": chosen_exp.get("experience_text") or ("Not specified" if chosen_exp.get("experience_min") is None and chosen_exp.get("experience_max") is None else None),
        "has_experience_conflict": has_exp_conflict,
        "salary_min": chosen_sal.get("salary_min"),
        "salary_max": chosen_sal.get("salary_max"),
        "salary_text": chosen_sal.get("salary_text"),
        "has_salary_conflict": has_sal_conflict,
        "official_source_present": official_present,
        "experience_sources": exp_sources,
        "salary_sources": salary_sources,
    }
