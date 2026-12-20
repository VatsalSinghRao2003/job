"""Common BaseConnector interface for all independent job sources."""

from __future__ import annotations

import time
from abc import ABC, abstractmethod
from datetime import datetime, timezone

from ..config import Settings
from ..extractors import (
    analyze_location,
    extract_skills,
    make_content_hash,
    make_observation_hash,
    normalize_company,
    normalize_location,
    normalize_title,
    normalize_whitespace,
    parse_datetime,
    parse_experience,
    parse_salary_lpa,
    sanitize_url,
)
from ..models import (
    CandidateProfile,
    ConnectorRunResult,
    NormalizedJob,
    RawJobListing,
)
from ..storage import StorageBackend


class ConnectorUnavailableError(RuntimeError):
    """Raised honestly when a source cannot be accessed without violating rules/missing config."""


class BaseConnector(ABC):
    source_name: str = "base"

    def __init__(self, settings: Settings, storage: StorageBackend | None = None) -> None:
        self.settings = settings
        self.storage = storage

    @abstractmethod
    def fetch_jobs(self, profile: CandidateProfile) -> list[RawJobListing]:
        """Fetch raw job listings from this source."""

    def normalize_job(self, raw: RawJobListing, profile: CandidateProfile) -> NormalizedJob:
        title = normalize_whitespace(raw.title)
        company = normalize_whitespace(raw.company) or "Unknown Company"
        location = normalize_whitespace(raw.location) or None
        description = normalize_whitespace(raw.description) or None

        title_norm = normalize_title(title)
        company_norm = normalize_company(company)
        location_norm = normalize_location(location)

        is_remote, is_relocation, is_excluded = analyze_location(
            location,
            profile.priority_locations,
            profile.excluded_locations,
        )

        # Extract experience from explicit field or description
        exp_min, exp_max, exp_text = parse_experience(
            raw.experience_text,
            explicit_min=raw.experience_min,
            explicit_max=raw.experience_max,
        )
        if exp_min is None and exp_max is None and description:
            d_min, d_max, d_text = parse_experience(description)
            if d_min is not None or d_max is not None:
                exp_min, exp_max, exp_text = d_min, d_max, d_text

        sal_min, sal_max, sal_text = parse_salary_lpa(
            raw.salary_text,
            explicit_min=raw.salary_min,
            explicit_max=raw.salary_max,
        )

        extra_skills = list(profile.primary_skills) + list(profile.secondary_skills) + list(profile.other_skills)
        skills = extract_skills(
            f"{title}\n{description or ''}",
            explicit_skills=raw.skills,
            extra_watchlist=extra_skills,
        )

        job_url = sanitize_url(raw.job_url) or ""
        app_url = sanitize_url(raw.application_url) or job_url

        posted_at = parse_datetime(raw.posted_at)
        updated_at = parse_datetime(raw.updated_by_employer_at)
        shared_at = parse_datetime(raw.shared_at)

        content_hash = make_content_hash(company_norm, title_norm, location_norm, raw.external_job_id)
        obs_hash = make_observation_hash(
            self.source_name,
            job_url,
            exp_text,
            sal_text,
            title,
            description,
        )

        return NormalizedJob(
            source_name=raw.source_name or self.source_name,
            title=title,
            title_normalized=title_norm,
            company=company,
            company_normalized=company_norm,
            location=location,
            location_normalized=location_norm or None,
            is_remote=is_remote,
            is_relocation_required=is_relocation,
            is_excluded_location=is_excluded,
            description=description,
            skills=skills,
            salary_min=sal_min,
            salary_max=sal_max,
            salary_text=sal_text,
            experience_min=exp_min,
            experience_max=exp_max,
            experience_text=exp_text,
            posted_at=posted_at,
            updated_by_employer_at=updated_at,
            shared_at=shared_at,
            discovered_at=datetime.now(timezone.utc),
            job_url=job_url,
            application_url=app_url,
            external_job_id=raw.external_job_id,
            is_official=raw.is_official,
            is_recruiter_post=raw.is_recruiter_post,
            recruiter_name=raw.recruiter_name,
            content_hash=content_hash,
            observation_hash=obs_hash,
            raw_payload=raw.raw_payload,
        )

    def validate_job(self, job: NormalizedJob) -> tuple[bool, str | None]:
        if not job.title or len(job.title) < 2:
            return False, "Missing or invalid title"
        if not job.company:
            return False, "Missing company"
        if not job.job_url or not job.job_url.startswith(("http://", "https://")):
            return False, "Missing or invalid job URL"
        # NEVER reject based on experience or missing salary!
        return True, None

    def save_jobs(self, jobs: list[NormalizedJob], profile: CandidateProfile) -> dict[str, int]:
        stats = {
            "jobs_new": 0,
            "jobs_updated": 0,
            "duplicates_merged": 0,
            "conflicts_detected": 0,
        }
        if not self.storage:
            return stats
        for job in jobs:
            res = self.storage.upsert_normalized_job(job, profile)
            if res["is_new"]:
                stats["jobs_new"] += 1
            else:
                stats["jobs_updated"] += 1
            if res["duplicate_merged"]:
                stats["duplicates_merged"] += 1
            if res["conflict_detected"]:
                stats["conflicts_detected"] += 1
        return stats

    def run(self, profile: CandidateProfile, *, dry_run: bool = False) -> ConnectorRunResult:
        started = datetime.now(timezone.utc)
        result = ConnectorRunResult(source_name=self.source_name, status="running", started_at=started)
        max_attempts = max(1, self.settings.max_retries)

        raw_jobs: list[RawJobListing] = []
        last_err: Exception | None = None

        for attempt in range(1, max_attempts + 1):
            try:
                raw_jobs = self.fetch_jobs(profile)
                last_err = None
                break
            except ConnectorUnavailableError as exc:
                result.status = "unavailable"
                result.error_message = str(exc)
                result.finished_at = datetime.now(timezone.utc)
                return result
            except Exception as exc:
                last_err = exc
                if attempt < max_attempts:
                    time.sleep(min(2.0 * attempt, 5.0))

        if last_err is not None:
            result.status = "failed"
            result.error_message = str(last_err)
            result.finished_at = datetime.now(timezone.utc)
            return result

        result.jobs_fetched = len(raw_jobs)
        normalized: list[NormalizedJob] = []
        invalid_count = 0

        for raw in raw_jobs:
            try:
                norm = self.normalize_job(raw, profile)
                result.jobs_normalized += 1
                valid, _reason = self.validate_job(norm)
                if valid:
                    normalized.append(norm)
                else:
                    invalid_count += 1
            except Exception:
                invalid_count += 1

        result.jobs_valid = len(normalized)
        if not dry_run and normalized and self.storage is not None:
            stats = self.save_jobs(normalized, profile)
            result.jobs_new = stats["jobs_new"]
            result.jobs_updated = stats["jobs_updated"]
            result.duplicates_merged = stats["duplicates_merged"]
            result.conflicts_detected = stats["conflicts_detected"]

        if result.metadata is None:
            result.metadata = {}
        result.metadata["invalid_skipped"] = invalid_count
        result.status = "partial" if (invalid_count > 0 and normalized) else "success"
        result.finished_at = datetime.now(timezone.utc)
        return result
