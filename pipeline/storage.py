"""Persistence layer supporting Supabase PostgreSQL (REST) and local SQLite (tests/CLI)."""

from __future__ import annotations

import json
import sqlite3
from abc import ABC, abstractmethod
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

import httpx

from .config import (
    DEFAULT_CANDIDATE_PROFILE_DATA,
    DEFAULT_EXCLUDED_LOCATIONS,
    DEFAULT_PRIMARY_SKILLS,
    DEFAULT_PRIORITY_LOCATIONS,
    DEFAULT_RECRUITER_PHRASES,
    DEFAULT_SCORE_WEIGHTS,
    DEFAULT_SEARCH_KEYWORDS,
    DEFAULT_SECONDARY_LOCATIONS,
    DEFAULT_SECONDARY_SKILLS,
    DEFAULT_TARGET_DESIGNATIONS,
    DEFAULT_WATCHLIST_COMPANIES,
    Settings,
)
from .dedup import find_matching_existing_job
from .experience import reconcile_observations
from .extractors import canonicalize_url
from .models import (
    CandidateProfile,
    CompanyWatchlistItem,
    ConnectorRunResult,
    JobMatchResult,
    NormalizedJob,
)
from .scoring import score_job


def _iso(dt: datetime | date | None) -> str | None:
    if dt is None:
        return None
    if isinstance(dt, datetime):
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.isoformat()
    return dt.isoformat()


def default_candidate_profile(owner_id: str = "local-owner") -> CandidateProfile:
    return CandidateProfile(
        id=f"profile-{owner_id}",
        user_id=owner_id,
        full_name=str(DEFAULT_CANDIDATE_PROFILE_DATA["full_name"]),
        current_employer=str(DEFAULT_CANDIDATE_PROFILE_DATA["current_employer"]),
        current_designation=str(DEFAULT_CANDIDATE_PROFILE_DATA["current_designation"]),
        employment_start_date=DEFAULT_CANDIDATE_PROFILE_DATA["employment_start_date"],  # type: ignore[arg-type]
        education_degree=str(DEFAULT_CANDIDATE_PROFILE_DATA["education_degree"]),
        education_college=str(DEFAULT_CANDIDATE_PROFILE_DATA["education_college"]),
        education_university=str(DEFAULT_CANDIDATE_PROFILE_DATA["education_university"]),
        graduation_date=str(DEFAULT_CANDIDATE_PROFILE_DATA["graduation_date"]),
        cgpa=float(DEFAULT_CANDIDATE_PROFILE_DATA["cgpa"]),
        primary_skills=list(DEFAULT_PRIMARY_SKILLS),
        secondary_skills=list(DEFAULT_SECONDARY_SKILLS),
        target_designations=list(DEFAULT_TARGET_DESIGNATIONS),
        priority_locations=list(DEFAULT_PRIORITY_LOCATIONS),
        secondary_locations=list(DEFAULT_SECONDARY_LOCATIONS),
        excluded_locations=list(DEFAULT_EXCLUDED_LOCATIONS),
        min_salary_lpa=10.0,
        target_salary_lpa=15.0,
        relaxed_eligibility_mode=True,
        score_weights=dict(DEFAULT_SCORE_WEIGHTS),
        search_keywords=list(DEFAULT_SEARCH_KEYWORDS),
        recruiter_search_phrases=list(DEFAULT_RECRUITER_PHRASES),
    )


class StorageBackend(ABC):
    @abstractmethod
    def load_profile(self) -> CandidateProfile: ...

    @abstractmethod
    def load_watchlist(self) -> list[CompanyWatchlistItem]: ...

    @abstractmethod
    def upsert_normalized_job(
        self,
        job: NormalizedJob,
        profile: CandidateProfile,
    ) -> dict[str, Any]:
        """Insert or consolidate normalized job + observations + match score.

        Returns stats dict: {job_id, is_new, is_updated, duplicate_merged, conflict_detected, match_score}
        """

    @abstractmethod
    def record_source_run(
        self,
        pipeline_run_id: str,
        trigger_type: str,
        result: ConnectorRunResult,
        scheduled_for: datetime | None = None,
    ) -> None: ...

    @abstractmethod
    def record_notification(
        self,
        channel: str,
        notification_type: str,
        title: str,
        body: str,
        status: str,
        payload: dict[str, Any] | None = None,
        error_message: str | None = None,
    ) -> None: ...

    @abstractmethod
    def list_jobs(self, limit: int = 500) -> list[dict[str, Any]]: ...


# =============================================================================
# Supabase PostgreSQL REST Storage (Production / GitHub Actions)
# =============================================================================
class SupabaseStorage(StorageBackend):
    def __init__(self, settings: Settings) -> None:
        if not settings.supabase_configured:
            raise ValueError(
                "Supabase is not configured. Set SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY, and PIPELINE_OWNER_USER_ID."
            )
        self.base_url = settings.supabase_url.rstrip("/") + "/rest/v1"
        self.owner_id = settings.pipeline_owner_user_id
        self.headers = {
            "apikey": settings.supabase_service_role_key,
            "Authorization": f"Bearer {settings.supabase_service_role_key}",
            "Content-Type": "application/json",
            "Prefer": "return=representation",
        }
        self.timeout = settings.request_timeout

    def _req(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, str] | None = None,
        json_body: Any = None,
        prefer: str | None = None,
    ) -> Any:
        headers = dict(self.headers)
        if prefer:
            headers["Prefer"] = prefer
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.request(
                method,
                f"{self.base_url}/{path}",
                headers=headers,
                params=params,
                json=json_body,
            )
            if resp.status_code >= 400:
                raise RuntimeError(f"Supabase {method} {path} failed ({resp.status_code}): {resp.text[:400]}")
            if not resp.text:
                return None
            return resp.json()

    def load_profile(self) -> CandidateProfile:
        rows = self._req(
            "GET",
            "profiles",
            params={"user_id": f"eq.{self.owner_id}", "select": "*", "limit": "1"},
        )
        if not rows:
            return default_candidate_profile(self.owner_id)
        p = rows[0]
        profile_id = p["id"]

        skills_rows = self._req(
            "GET",
            "candidate_skills",
            params={"profile_id": f"eq.{profile_id}", "select": "name,category"},
        ) or []
        prefs_rows = self._req(
            "GET",
            "candidate_preferences",
            params={"profile_id": f"eq.{profile_id}", "select": "*", "limit": "1"},
        ) or []
        prefs = prefs_rows[0] if prefs_rows else {}

        start_date_raw = p.get("employment_start_date") or "2025-06-16"
        return CandidateProfile(
            id=profile_id,
            user_id=self.owner_id,
            full_name=p.get("full_name") or "Vatsal Singh Rao",
            email=p.get("email"),
            phone=p.get("phone"),
            current_employer=p.get("current_employer") or "Infosys",
            current_designation=p.get("current_designation") or "System Engineer",
            employment_start_date=date.fromisoformat(str(start_date_raw)[:10]),
            notice_period=p.get("notice_period"),
            education_degree=p.get("education_degree") or "B.Tech Information Technology",
            education_college=p.get("education_college") or "SKIT Jaipur",
            education_university=p.get("education_university") or "Rajasthan Technical University",
            graduation_date=p.get("graduation_date") or "May 2025",
            cgpa=float(p.get("cgpa") or 8.7),
            primary_skills=[r["name"] for r in skills_rows if r["category"] == "primary"] or list(DEFAULT_PRIMARY_SKILLS),
            secondary_skills=[r["name"] for r in skills_rows if r["category"] == "secondary"] or list(DEFAULT_SECONDARY_SKILLS),
            other_skills=[r["name"] for r in skills_rows if r["category"] == "other"],
            target_designations=prefs.get("target_designations") or list(DEFAULT_TARGET_DESIGNATIONS),
            priority_locations=prefs.get("priority_locations") or list(DEFAULT_PRIORITY_LOCATIONS),
            secondary_locations=prefs.get("secondary_locations") or list(DEFAULT_SECONDARY_LOCATIONS),
            excluded_locations=prefs.get("excluded_locations") or list(DEFAULT_EXCLUDED_LOCATIONS),
            min_salary_lpa=float(prefs["min_salary_lpa"]) if prefs.get("min_salary_lpa") is not None else 10.0,
            target_salary_lpa=float(prefs["target_salary_lpa"]) if prefs.get("target_salary_lpa") is not None else 15.0,
            relaxed_eligibility_mode=bool(prefs.get("relaxed_eligibility_mode", True)),
            score_weights=prefs.get("score_weights") or dict(DEFAULT_SCORE_WEIGHTS),
            search_keywords=prefs.get("search_keywords") or list(DEFAULT_SEARCH_KEYWORDS),
            recruiter_search_phrases=prefs.get("recruiter_search_phrases") or list(DEFAULT_RECRUITER_PHRASES),
            telegram_chat_id=p.get("telegram_chat_id"),
            telegram_enabled=bool(p.get("telegram_enabled", False)),
        )

    def load_watchlist(self) -> list[CompanyWatchlistItem]:
        rows = self._req(
            "GET",
            "company_watchlist",
            params={"owner_id": f"eq.{self.owner_id}", "active": "eq.true", "select": "*"},
        ) or []
        return [
            CompanyWatchlistItem(
                id=str(r["id"]),
                company_name=r["company_name"],
                career_url=r["career_url"],
                ats_type=r.get("ats_type") or "manual",
                ats_identifier=r.get("ats_identifier"),
                location_hints=r.get("location_hints") or [],
                active=bool(r.get("active", True)),
            )
            for r in rows
        ]

    def list_jobs(self, limit: int = 500) -> list[dict[str, Any]]:
        return self._req(
            "GET",
            "jobs",
            params={
                "owner_id": f"eq.{self.owner_id}",
                "select": "*",
                "order": "match_score.desc,discovered_at.desc",
                "limit": str(limit),
            },
        ) or []

    def upsert_normalized_job(self, job: NormalizedJob, profile: CandidateProfile) -> dict[str, Any]:
        # Load candidate matches within the same owner (company match or URL match)
        existing_jobs = self._req(
            "GET",
            "jobs",
            params={
                "owner_id": f"eq.{self.owner_id}",
                "select": "*",
                "or": f"(content_hash.eq.{job.content_hash},company_normalized.eq.{job.company_normalized})",
                "limit": "100",
            },
        ) or []

        sources_by_job: dict[str, list[dict[str, Any]]] = {}
        if existing_jobs:
            ids_csv = ",".join(str(j["id"]) for j in existing_jobs)
            src_rows = self._req(
                "GET",
                "job_sources",
                params={"owner_id": f"eq.{self.owner_id}", "job_id": f"in.({ids_csv})", "select": "*"},
            ) or []
            for s in src_rows:
                sources_by_job.setdefault(str(s["job_id"]), []).append(s)

        matched_job, _reason = find_matching_existing_job(job, existing_jobs, sources_by_job)
        is_new = matched_job is None
        duplicate_merged = False

        if is_new:
            initial_match = score_job(job.model_dump(), profile)
            inserted = self._req(
                "POST",
                "jobs",
                json_body={
                    "owner_id": self.owner_id,
                    "title": job.title,
                    "title_normalized": job.title_normalized,
                    "company": job.company,
                    "company_normalized": job.company_normalized,
                    "location": job.location,
                    "location_normalized": job.location_normalized,
                    "is_remote": job.is_remote,
                    "is_relocation_required": job.is_relocation_required,
                    "is_excluded_location": job.is_excluded_location,
                    "description": job.description,
                    "skills": job.skills,
                    "salary_min": job.salary_min,
                    "salary_max": job.salary_max,
                    "salary_text": job.salary_text,
                    "experience_min": job.experience_min,
                    "experience_max": job.experience_max,
                    "experience_text": job.experience_text,
                    "experience_category": initial_match.experience_category,
                    "has_experience_conflict": False,
                    "has_salary_conflict": False,
                    "official_source_present": job.is_official,
                    "posted_at": _iso(job.posted_at),
                    "updated_by_employer_at": _iso(job.updated_by_employer_at),
                    "shared_at": _iso(job.shared_at),
                    "discovered_at": _iso(job.discovered_at),
                    "job_url": job.job_url,
                    "application_url": job.application_url or job.job_url,
                    "canonical_external_id": job.external_job_id,
                    "status": "New",
                    "match_score": initial_match.total_score,
                    "source": job.source_name,
                    "is_recruiter_post": job.is_recruiter_post,
                    "recruiter_name": job.recruiter_name,
                    "content_hash": job.content_hash,
                },
                prefer="return=representation",
            )
            job_row = inserted[0]
            job_id = str(job_row["id"])
        else:
            job_row = matched_job
            job_id = str(job_row["id"])
            if job_row.get("source") != job.source_name or canonicalize_url(job_row.get("job_url")) != canonicalize_url(job.job_url):
                duplicate_merged = True

        # Upsert job_sources
        self._req(
            "POST",
            "job_sources",
            params={"on_conflict": "owner_id,job_id,source_name,source_url"},
            json_body={
                "owner_id": self.owner_id,
                "job_id": job_id,
                "source_name": job.source_name,
                "source_url": job.job_url,
                "application_url": job.application_url or job.job_url,
                "external_job_id": job.external_job_id,
                "is_official": job.is_official,
                "last_seen_at": _iso(datetime.now(timezone.utc)),
            },
            prefer="resolution=merge-duplicates,return=minimal",
        )

        # Upsert job_source_observations (retains conflicting source data!)
        self._req(
            "POST",
            "job_source_observations",
            params={"on_conflict": "owner_id,job_id,source_name,content_hash"},
            json_body={
                "owner_id": self.owner_id,
                "job_id": job_id,
                "source_name": job.source_name,
                "source_url": job.job_url,
                "application_url": job.application_url or job.job_url,
                "title": job.title,
                "company": job.company,
                "location": job.location,
                "experience_min": job.experience_min,
                "experience_max": job.experience_max,
                "experience_text": job.experience_text,
                "salary_min": job.salary_min,
                "salary_max": job.salary_max,
                "salary_text": job.salary_text,
                "description": job.description,
                "skills": job.skills,
                "posted_at": _iso(job.posted_at),
                "updated_by_employer_at": _iso(job.updated_by_employer_at),
                "shared_at": _iso(job.shared_at),
                "recruiter_name": job.recruiter_name,
                "is_official": job.is_official,
                "raw_payload": job.raw_payload,
                "content_hash": job.observation_hash,
                "observed_at": _iso(datetime.now(timezone.utc)),
            },
            prefer="resolution=merge-duplicates,return=minimal",
        )

        # Reconcile all observations for this job
        obs_rows = self._req(
            "GET",
            "job_source_observations",
            params={"job_id": f"eq.{job_id}", "select": "*"},
        ) or []
        rec = reconcile_observations(obs_rows)

        # Merge skills across observations
        merged_skills = sorted({s for o in obs_rows for s in (o.get("skills") or [])}, key=str.lower) or job.skills
        best_desc = job_row.get("description")
        if job.description and (not best_desc or len(job.description) > len(best_desc)):
            best_desc = job.description

        # Preserve earliest real posted_at (never overwrite with discovery time)
        posted_candidates = [o.get("posted_at") for o in obs_rows if o.get("posted_at")]
        best_posted = min(posted_candidates) if posted_candidates else job_row.get("posted_at")

        # Update consolidated job
        merged_for_score = {
            **job_row,
            "description": best_desc,
            "skills": merged_skills,
            "experience_min": rec["experience_min"],
            "experience_max": rec["experience_max"],
            "experience_text": rec["experience_text"],
            "has_experience_conflict": rec["has_experience_conflict"],
            "salary_min": rec["salary_min"],
            "salary_max": rec["salary_max"],
            "salary_text": rec["salary_text"],
            "posted_at": datetime.fromisoformat(str(best_posted).replace("Z", "+00:00")) if best_posted else None,
        }
        match: JobMatchResult = score_job(merged_for_score, profile)

        update_payload: dict[str, Any] = {
            "description": best_desc,
            "skills": merged_skills,
            "experience_min": rec["experience_min"],
            "experience_max": rec["experience_max"],
            "experience_text": rec["experience_text"],
            "experience_category": match.experience_category,
            "has_experience_conflict": rec["has_experience_conflict"],
            "has_salary_conflict": rec["has_salary_conflict"],
            "official_source_present": rec["official_source_present"],
            "salary_min": rec["salary_min"],
            "salary_max": rec["salary_max"],
            "salary_text": rec["salary_text"],
            "posted_at": best_posted,
            "match_score": match.total_score,
        }
        if job.is_official and job.application_url:
            update_payload["application_url"] = job.application_url

        self._req(
            "PATCH",
            "jobs",
            params={"id": f"eq.{job_id}"},
            json_body=update_payload,
            prefer="return=minimal",
        )

        # Upsert job_skills
        matched_low = {s.lower() for s in match.matching_skills}
        primary_low = {s.lower() for s in profile.primary_skills}
        if merged_skills:
            skill_rows = [
                {
                    "owner_id": self.owner_id,
                    "job_id": job_id,
                    "skill_name": s,
                    "skill_normalized": s.lower().strip(),
                    "is_matched": s.lower() in matched_low,
                    "is_primary_match": s.lower() in matched_low and s.lower() in primary_low,
                }
                for s in merged_skills
            ]
            self._req(
                "POST",
                "job_skills",
                params={"on_conflict": "job_id,skill_normalized"},
                json_body=skill_rows,
                prefer="resolution=merge-duplicates,return=minimal",
            )

        # Upsert job_matches
        self._req(
            "POST",
            "job_matches",
            params={"on_conflict": "job_id,profile_id"},
            json_body={
                "owner_id": self.owner_id,
                "job_id": job_id,
                "profile_id": profile.id,
                "total_score": match.total_score,
                "skills_score": match.skills_score,
                "role_score": match.role_score,
                "experience_score": match.experience_score,
                "location_score": match.location_score,
                "salary_score": match.salary_score,
                "freshness_score": match.freshness_score,
                "confidence": match.confidence,
                "candidate_experience_years": match.candidate_experience_years,
                "experience_category": match.experience_category,
                "experience_diff_text": match.experience_diff_text,
                "matching_skills": match.matching_skills,
                "missing_skills": match.missing_skills,
                "location_match_type": match.location_match_type,
                "salary_match_type": match.salary_match_type,
                "recommendation_reasons": match.recommendation_reasons,
                "warnings": match.warnings,
                "explanation": {
                    **match.explanation,
                    "experience_sources": rec["experience_sources"],
                    "salary_sources": rec["salary_sources"],
                },
                "scored_at": _iso(datetime.now(timezone.utc)),
            },
            prefer="resolution=merge-duplicates,return=minimal",
        )

        return {
            "job_id": job_id,
            "is_new": is_new,
            "is_updated": not is_new,
            "duplicate_merged": duplicate_merged,
            "conflict_detected": bool(rec["has_experience_conflict"]),
            "match_score": match.total_score,
        }

    def record_source_run(
        self,
        pipeline_run_id: str,
        trigger_type: str,
        result: ConnectorRunResult,
        scheduled_for: datetime | None = None,
    ) -> None:
        self._req(
            "POST",
            "source_runs",
            json_body={
                "owner_id": self.owner_id,
                "pipeline_run_id": pipeline_run_id,
                "source_name": result.source_name,
                "trigger_type": trigger_type,
                "status": result.status,
                "jobs_fetched": result.jobs_fetched,
                "jobs_normalized": result.jobs_normalized,
                "jobs_valid": result.jobs_valid,
                "jobs_new": result.jobs_new,
                "jobs_updated": result.jobs_updated,
                "duplicates_merged": result.duplicates_merged,
                "conflicts_detected": result.conflicts_detected,
                "error_message": result.error_message,
                "metadata": result.metadata,
                "scheduled_for": _iso(scheduled_for),
                "started_at": _iso(result.started_at),
                "finished_at": _iso(result.finished_at or datetime.now(timezone.utc)),
            },
            prefer="return=minimal",
        )

    def record_notification(
        self,
        channel: str,
        notification_type: str,
        title: str,
        body: str,
        status: str,
        payload: dict[str, Any] | None = None,
        error_message: str | None = None,
    ) -> None:
        self._req(
            "POST",
            "notifications",
            json_body={
                "owner_id": self.owner_id,
                "channel": channel,
                "notification_type": notification_type,
                "title": title,
                "body": body,
                "payload": payload or {},
                "status": status,
                "error_message": error_message,
                "sent_at": _iso(datetime.now(timezone.utc)) if status == "sent" else None,
            },
            prefer="return=minimal",
        )


# =============================================================================
# Local SQLite Storage (Offline tests, dry-runs, CI verification)
# =============================================================================
class SQLiteStorage(StorageBackend):
    def __init__(self, db_path: str | Path = ":memory:", owner_id: str = "local-owner") -> None:
        self.db_path = str(db_path)
        self.owner_id = owner_id
        self.conn = sqlite3.connect(self.db_path)
        self.conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        self.conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS jobs (
              id TEXT PRIMARY KEY,
              owner_id TEXT NOT NULL,
              title TEXT NOT NULL,
              title_normalized TEXT NOT NULL,
              company TEXT NOT NULL,
              company_normalized TEXT NOT NULL,
              location TEXT,
              location_normalized TEXT,
              is_remote INTEGER DEFAULT 0,
              is_relocation_required INTEGER DEFAULT 0,
              is_excluded_location INTEGER DEFAULT 0,
              description TEXT,
              skills_json TEXT DEFAULT '[]',
              salary_min REAL,
              salary_max REAL,
              salary_text TEXT,
              experience_min REAL,
              experience_max REAL,
              experience_text TEXT,
              experience_category TEXT DEFAULT 'not_specified',
              has_experience_conflict INTEGER DEFAULT 0,
              has_salary_conflict INTEGER DEFAULT 0,
              official_source_present INTEGER DEFAULT 0,
              posted_at TEXT,
              updated_by_employer_at TEXT,
              shared_at TEXT,
              discovered_at TEXT NOT NULL,
              job_url TEXT NOT NULL,
              application_url TEXT,
              canonical_external_id TEXT,
              status TEXT DEFAULT 'New',
              match_score REAL DEFAULT 0,
              source TEXT NOT NULL,
              is_recruiter_post INTEGER DEFAULT 0,
              recruiter_name TEXT,
              content_hash TEXT NOT NULL,
              UNIQUE(owner_id, content_hash)
            );
            CREATE TABLE IF NOT EXISTS job_sources (
              id TEXT PRIMARY KEY,
              owner_id TEXT NOT NULL,
              job_id TEXT NOT NULL,
              source_name TEXT NOT NULL,
              source_url TEXT NOT NULL,
              application_url TEXT,
              external_job_id TEXT,
              is_official INTEGER DEFAULT 0,
              last_seen_at TEXT,
              UNIQUE(owner_id, job_id, source_name, source_url)
            );
            CREATE TABLE IF NOT EXISTS job_source_observations (
              id TEXT PRIMARY KEY,
              owner_id TEXT NOT NULL,
              job_id TEXT NOT NULL,
              source_name TEXT NOT NULL,
              source_url TEXT NOT NULL,
              application_url TEXT,
              title TEXT NOT NULL,
              company TEXT NOT NULL,
              location TEXT,
              experience_min REAL,
              experience_max REAL,
              experience_text TEXT,
              salary_min REAL,
              salary_max REAL,
              salary_text TEXT,
              description TEXT,
              skills_json TEXT DEFAULT '[]',
              posted_at TEXT,
              updated_by_employer_at TEXT,
              shared_at TEXT,
              recruiter_name TEXT,
              is_official INTEGER DEFAULT 0,
              raw_payload_json TEXT DEFAULT '{}',
              content_hash TEXT NOT NULL,
              observed_at TEXT,
              UNIQUE(owner_id, job_id, source_name, content_hash)
            );
            CREATE TABLE IF NOT EXISTS job_matches (
              id TEXT PRIMARY KEY,
              job_id TEXT NOT NULL,
              profile_id TEXT NOT NULL,
              total_score REAL,
              experience_category TEXT,
              explanation_json TEXT,
              warnings_json TEXT,
              matching_skills_json TEXT,
              missing_skills_json TEXT,
              UNIQUE(job_id, profile_id)
            );
            CREATE TABLE IF NOT EXISTS source_runs (
              id TEXT PRIMARY KEY,
              pipeline_run_id TEXT NOT NULL,
              source_name TEXT NOT NULL,
              trigger_type TEXT,
              status TEXT,
              jobs_fetched INTEGER,
              jobs_valid INTEGER,
              jobs_new INTEGER,
              jobs_updated INTEGER,
              duplicates_merged INTEGER,
              conflicts_detected INTEGER,
              error_message TEXT,
              started_at TEXT,
              finished_at TEXT
            );
            CREATE TABLE IF NOT EXISTS notifications (
              id TEXT PRIMARY KEY,
              channel TEXT,
              notification_type TEXT,
              title TEXT,
              body TEXT,
              status TEXT,
              error_message TEXT,
              created_at TEXT
            );
            """
        )
        self.conn.commit()

    def load_profile(self) -> CandidateProfile:
        return default_candidate_profile(self.owner_id)

    def load_watchlist(self) -> list[CompanyWatchlistItem]:
        return [
            CompanyWatchlistItem(
                company_name=str(c["company_name"]),
                career_url=str(c["career_url"]),
                ats_type=c["ats_type"],  # type: ignore[arg-type]
                ats_identifier=str(c["ats_identifier"]),
                location_hints=list(c["location_hints"]),  # type: ignore[arg-type]
                active=True,
            )
            for c in DEFAULT_WATCHLIST_COMPANIES
        ]

    def _row_to_job_dict(self, row: sqlite3.Row) -> dict[str, Any]:
        d = dict(row)
        d["skills"] = json.loads(d.pop("skills_json", "[]") or "[]")
        for bfield in ("is_remote", "is_relocation_required", "is_excluded_location", "has_experience_conflict", "has_salary_conflict", "official_source_present", "is_recruiter_post"):
            d[bfield] = bool(d.get(bfield))
        return d

    def list_jobs(self, limit: int = 500) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT * FROM jobs WHERE owner_id = ? ORDER BY match_score DESC, discovered_at DESC LIMIT ?",
            (self.owner_id, limit),
        ).fetchall()
        return [self._row_to_job_dict(r) for r in rows]

    def list_observations(self, job_id: str) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT * FROM job_source_observations WHERE job_id = ?", (job_id,)
        ).fetchall()
        result = []
        for r in rows:
            d = dict(r)
            d["skills"] = json.loads(d.pop("skills_json", "[]") or "[]")
            d["raw_payload"] = json.loads(d.pop("raw_payload_json", "{}") or "{}")
            d["is_official"] = bool(d.get("is_official"))
            result.append(d)
        return result

    def upsert_normalized_job(self, job: NormalizedJob, profile: CandidateProfile) -> dict[str, Any]:
        existing = self.list_jobs(limit=1000)
        sources_by_job: dict[str, list[dict[str, Any]]] = {}
        for r in self.conn.execute("SELECT * FROM job_sources WHERE owner_id = ?", (self.owner_id,)).fetchall():
            sources_by_job.setdefault(r["job_id"], []).append(dict(r))

        matched, _reason = find_matching_existing_job(job, existing, sources_by_job)
        is_new = matched is None
        duplicate_merged = False

        if is_new:
            job_id = str(uuid4())
            self.conn.execute(
                """INSERT INTO jobs (
                    id, owner_id, title, title_normalized, company, company_normalized,
                    location, location_normalized, is_remote, is_relocation_required,
                    is_excluded_location, description, skills_json, salary_min, salary_max,
                    salary_text, experience_min, experience_max, experience_text,
                    posted_at, updated_by_employer_at, shared_at, discovered_at,
                    job_url, application_url, canonical_external_id, status, source,
                    is_recruiter_post, recruiter_name, content_hash
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    job_id,
                    self.owner_id,
                    job.title,
                    job.title_normalized,
                    job.company,
                    job.company_normalized,
                    job.location,
                    job.location_normalized,
                    int(job.is_remote),
                    int(job.is_relocation_required),
                    int(job.is_excluded_location),
                    job.description,
                    json.dumps(job.skills),
                    job.salary_min,
                    job.salary_max,
                    job.salary_text,
                    job.experience_min,
                    job.experience_max,
                    job.experience_text,
                    _iso(job.posted_at),
                    _iso(job.updated_by_employer_at),
                    _iso(job.shared_at),
                    _iso(job.discovered_at),
                    job.job_url,
                    job.application_url or job.job_url,
                    job.external_job_id,
                    "New",
                    job.source_name,
                    int(job.is_recruiter_post),
                    job.recruiter_name,
                    job.content_hash,
                ),
            )
            job_row = self._row_to_job_dict(self.conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone())
        else:
            job_row = matched
            job_id = str(job_row["id"])
            if job_row.get("source") != job.source_name or canonicalize_url(job_row.get("job_url")) != canonicalize_url(job.job_url):
                duplicate_merged = True

        self.conn.execute(
            """INSERT INTO job_sources (id, owner_id, job_id, source_name, source_url, application_url, external_job_id, is_official, last_seen_at)
               VALUES (?,?,?,?,?,?,?,?,?)
               ON CONFLICT(owner_id, job_id, source_name, source_url) DO UPDATE SET last_seen_at = excluded.last_seen_at""",
            (
                str(uuid4()),
                self.owner_id,
                job_id,
                job.source_name,
                job.job_url,
                job.application_url or job.job_url,
                job.external_job_id,
                int(job.is_official),
                _iso(datetime.now(timezone.utc)),
            ),
        )

        self.conn.execute(
            """INSERT INTO job_source_observations (
                id, owner_id, job_id, source_name, source_url, application_url, title, company,
                location, experience_min, experience_max, experience_text, salary_min, salary_max,
                salary_text, description, skills_json, posted_at, updated_by_employer_at, shared_at,
                recruiter_name, is_official, raw_payload_json, content_hash, observed_at
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(owner_id, job_id, source_name, content_hash) DO UPDATE SET observed_at = excluded.observed_at""",
            (
                str(uuid4()),
                self.owner_id,
                job_id,
                job.source_name,
                job.job_url,
                job.application_url or job.job_url,
                job.title,
                job.company,
                job.location,
                job.experience_min,
                job.experience_max,
                job.experience_text,
                job.salary_min,
                job.salary_max,
                job.salary_text,
                job.description,
                json.dumps(job.skills),
                _iso(job.posted_at),
                _iso(job.updated_by_employer_at),
                _iso(job.shared_at),
                job.recruiter_name,
                int(job.is_official),
                json.dumps(job.raw_payload),
                job.observation_hash,
                _iso(datetime.now(timezone.utc)),
            ),
        )

        obs_rows = self.list_observations(job_id)
        rec = reconcile_observations(obs_rows)
        merged_skills = sorted({s for o in obs_rows for s in (o.get("skills") or [])}, key=str.lower) or job.skills
        best_desc = job_row.get("description")
        if job.description and (not best_desc or len(job.description) > len(best_desc)):
            best_desc = job.description
        posted_candidates = [o.get("posted_at") for o in obs_rows if o.get("posted_at")]
        best_posted = min(posted_candidates) if posted_candidates else job_row.get("posted_at")

        merged_for_score = {
            **job_row,
            "description": best_desc,
            "skills": merged_skills,
            "experience_min": rec["experience_min"],
            "experience_max": rec["experience_max"],
            "experience_text": rec["experience_text"],
            "has_experience_conflict": rec["has_experience_conflict"],
            "salary_min": rec["salary_min"],
            "salary_max": rec["salary_max"],
            "salary_text": rec["salary_text"],
            "posted_at": datetime.fromisoformat(str(best_posted).replace("Z", "+00:00")) if best_posted else None,
        }
        match = score_job(merged_for_score, profile)

        self.conn.execute(
            """UPDATE jobs SET
                description = ?, skills_json = ?,
                experience_min = ?, experience_max = ?, experience_text = ?,
                experience_category = ?, has_experience_conflict = ?, has_salary_conflict = ?,
                official_source_present = ?, salary_min = ?, salary_max = ?, salary_text = ?,
                posted_at = ?, match_score = ?
               WHERE id = ?""",
            (
                best_desc,
                json.dumps(merged_skills),
                rec["experience_min"],
                rec["experience_max"],
                rec["experience_text"],
                match.experience_category,
                int(rec["has_experience_conflict"]),
                int(rec["has_salary_conflict"]),
                int(rec["official_source_present"]),
                rec["salary_min"],
                rec["salary_max"],
                rec["salary_text"],
                best_posted,
                match.total_score,
                job_id,
            ),
        )

        self.conn.execute(
            """INSERT INTO job_matches (
                id, job_id, profile_id, total_score, experience_category,
                explanation_json, warnings_json, matching_skills_json, missing_skills_json
            ) VALUES (?,?,?,?,?,?,?,?,?)
            ON CONFLICT(job_id, profile_id) DO UPDATE SET
                total_score = excluded.total_score,
                experience_category = excluded.experience_category,
                explanation_json = excluded.explanation_json,
                warnings_json = excluded.warnings_json,
                matching_skills_json = excluded.matching_skills_json,
                missing_skills_json = excluded.missing_skills_json""",
            (
                str(uuid4()),
                job_id,
                profile.id,
                match.total_score,
                match.experience_category,
                json.dumps({**match.explanation, "experience_sources": rec["experience_sources"]}),
                json.dumps(match.warnings),
                json.dumps(match.matching_skills),
                json.dumps(match.missing_skills),
            ),
        )
        self.conn.commit()

        return {
            "job_id": job_id,
            "is_new": is_new,
            "is_updated": not is_new,
            "duplicate_merged": duplicate_merged,
            "conflict_detected": bool(rec["has_experience_conflict"]),
            "match_score": match.total_score,
        }

    def record_source_run(
        self,
        pipeline_run_id: str,
        trigger_type: str,
        result: ConnectorRunResult,
        scheduled_for: datetime | None = None,
    ) -> None:
        self.conn.execute(
            """INSERT INTO source_runs (
                id, pipeline_run_id, source_name, trigger_type, status,
                jobs_fetched, jobs_valid, jobs_new, jobs_updated,
                duplicates_merged, conflicts_detected, error_message, started_at, finished_at
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                str(uuid4()),
                pipeline_run_id,
                result.source_name,
                trigger_type,
                result.status,
                result.jobs_fetched,
                result.jobs_valid,
                result.jobs_new,
                result.jobs_updated,
                result.duplicates_merged,
                result.conflicts_detected,
                result.error_message,
                _iso(result.started_at),
                _iso(result.finished_at or datetime.now(timezone.utc)),
            ),
        )
        self.conn.commit()

    def record_notification(
        self,
        channel: str,
        notification_type: str,
        title: str,
        body: str,
        status: str,
        payload: dict[str, Any] | None = None,
        error_message: str | None = None,
    ) -> None:
        self.conn.execute(
            """INSERT INTO notifications (id, channel, notification_type, title, body, status, error_message, created_at)
               VALUES (?,?,?,?,?,?,?,?)""",
            (str(uuid4()), channel, notification_type, title, body, status, error_message, _iso(datetime.now(timezone.utc))),
        )
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()
