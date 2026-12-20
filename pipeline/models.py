"""Pydantic data models shared across connectors, matching, storage, and notifier."""

from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any, Literal
from uuid import uuid4

from pydantic import BaseModel, Field

ExperienceCategory = Literal[
    "exact_match",
    "good_match",
    "slightly_higher",
    "significantly_higher",
    "not_specified",
    "entry_level_fresher",
]

FreshnessCategory = Literal[
    "last_3h",
    "last_24h",
    "last_3d",
    "last_7d",
    "older",
    "unknown",
]

ApplicationStatus = Literal[
    "New",
    "Shortlisted",
    "Saved",
    "Ready to Apply",
    "Approval Pending",
    "Approved",
    "Applied",
    "Interview",
    "Rejected",
    "Offer",
    "Withdrawn",
]

ConnectorStatus = Literal[
    "running",
    "success",
    "partial",
    "failed",
    "unavailable",
    "skipped",
]


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class CandidateProfile(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid4()))
    user_id: str = "local-owner"
    full_name: str = "Vatsal Singh Rao"
    email: str | None = None
    phone: str | None = None
    current_employer: str = "Infosys"
    current_designation: str = "System Engineer"
    employment_start_date: date = date(2025, 6, 16)
    notice_period: str | None = None
    education_degree: str = "B.Tech Information Technology"
    education_college: str = "SKIT Jaipur"
    education_university: str = "Rajasthan Technical University"
    graduation_date: str = "May 2025"
    cgpa: float = 8.7
    primary_skills: list[str] = Field(default_factory=list)
    secondary_skills: list[str] = Field(default_factory=list)
    other_skills: list[str] = Field(default_factory=list)
    target_designations: list[str] = Field(default_factory=list)
    priority_locations: list[str] = Field(default_factory=list)
    secondary_locations: list[str] = Field(default_factory=list)
    excluded_locations: list[str] = Field(default_factory=list)
    min_salary_lpa: float | None = 10.0
    target_salary_lpa: float | None = 15.0
    relaxed_eligibility_mode: bool = True
    score_weights: dict[str, float] = Field(
        default_factory=lambda: {
            "skills": 35.0,
            "role": 20.0,
            "experience": 15.0,
            "location": 10.0,
            "salary": 10.0,
            "freshness": 10.0,
        }
    )
    search_keywords: list[str] = Field(default_factory=list)
    recruiter_search_phrases: list[str] = Field(default_factory=list)
    telegram_chat_id: str | None = None
    telegram_enabled: bool = False


class RawJobListing(BaseModel):
    """Unnormalized record yielded by a source connector."""

    source_name: str
    title: str
    company: str
    location: str | None = None
    description: str | None = None
    skills: list[str] = Field(default_factory=list)
    salary_text: str | None = None
    salary_min: float | None = None
    salary_max: float | None = None
    experience_text: str | None = None
    experience_min: float | None = None
    experience_max: float | None = None
    posted_at: datetime | str | None = None
    updated_by_employer_at: datetime | str | None = None
    shared_at: datetime | str | None = None
    job_url: str
    application_url: str | None = None
    external_job_id: str | None = None
    is_official: bool = False
    is_recruiter_post: bool = False
    recruiter_name: str | None = None
    raw_payload: dict[str, Any] = Field(default_factory=dict)


class NormalizedJob(BaseModel):
    """Cleaned, validated, normalized job observation ready for dedup & scoring."""

    source_name: str
    title: str
    title_normalized: str
    company: str
    company_normalized: str
    location: str | None = None
    location_normalized: str | None = None
    is_remote: bool = False
    is_relocation_required: bool = False
    is_excluded_location: bool = False
    description: str | None = None
    skills: list[str] = Field(default_factory=list)
    salary_min: float | None = None
    salary_max: float | None = None
    salary_text: str | None = None
    experience_min: float | None = None
    experience_max: float | None = None
    experience_text: str | None = None
    posted_at: datetime | None = None
    updated_by_employer_at: datetime | None = None
    shared_at: datetime | None = None
    discovered_at: datetime = Field(default_factory=utcnow)
    job_url: str
    application_url: str | None = None
    external_job_id: str | None = None
    is_official: bool = False
    is_recruiter_post: bool = False
    recruiter_name: str | None = None
    content_hash: str
    observation_hash: str
    raw_payload: dict[str, Any] = Field(default_factory=dict)


class JobObservation(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid4()))
    job_id: str
    source_name: str
    source_url: str
    application_url: str | None = None
    title: str
    company: str
    location: str | None = None
    experience_min: float | None = None
    experience_max: float | None = None
    experience_text: str | None = None
    salary_min: float | None = None
    salary_max: float | None = None
    salary_text: str | None = None
    description: str | None = None
    skills: list[str] = Field(default_factory=list)
    posted_at: datetime | None = None
    updated_by_employer_at: datetime | None = None
    shared_at: datetime | None = None
    recruiter_name: str | None = None
    is_official: bool = False
    raw_payload: dict[str, Any] = Field(default_factory=dict)
    content_hash: str
    observed_at: datetime = Field(default_factory=utcnow)


class JobMatchResult(BaseModel):
    total_score: float
    skills_score: float
    role_score: float
    experience_score: float
    location_score: float
    salary_score: float
    freshness_score: float
    confidence: Literal["high", "medium", "low"] = "medium"
    candidate_experience_years: float
    experience_category: ExperienceCategory = "not_specified"
    experience_diff_text: str = "Experience not specified"
    matching_skills: list[str] = Field(default_factory=list)
    missing_skills: list[str] = Field(default_factory=list)
    location_match_type: str = "unknown"
    salary_match_type: str = "undisclosed"
    freshness_category: FreshnessCategory = "unknown"
    recommendation_reasons: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    explanation: dict[str, Any] = Field(default_factory=dict)


class CompanyWatchlistItem(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid4()))
    company_name: str
    career_url: str
    ats_type: Literal[
        "greenhouse", "lever", "ashby", "smartrecruiters", "rss", "custom_html", "manual"
    ] = "manual"
    ats_identifier: str | None = None
    location_hints: list[str] = Field(default_factory=list)
    active: bool = True


class ConnectorRunResult(BaseModel):
    source_name: str
    status: ConnectorStatus
    jobs_fetched: int = 0
    jobs_normalized: int = 0
    jobs_valid: int = 0
    jobs_new: int = 0
    jobs_updated: int = 0
    duplicates_merged: int = 0
    conflicts_detected: int = 0
    error_message: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
    started_at: datetime = Field(default_factory=utcnow)
    finished_at: datetime | None = None


class PipelineReport(BaseModel):
    pipeline_run_id: str = Field(default_factory=lambda: str(uuid4()))
    trigger_type: Literal["scheduled", "manual", "cli"] = "scheduled"
    scheduled_for: datetime | None = None
    started_at: datetime = Field(default_factory=utcnow)
    finished_at: datetime | None = None
    total_fetched: int = 0
    total_valid: int = 0
    total_new: int = 0
    total_updated: int = 0
    total_duplicates_merged: int = 0
    total_conflicts_detected: int = 0
    fresh_24h_count: int = 0
    recruiter_posts_count: int = 0
    unspecified_experience_count: int = 0
    top_matches: list[dict[str, Any]] = Field(default_factory=list)
    connector_results: list[ConnectorRunResult] = Field(default_factory=list)
    telegram_status: str = "skipped"
