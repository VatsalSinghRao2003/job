"""CSV and JSON import connector for manual exports (AmbitionBox, Naukri, LinkedIn, Indeed)."""

from __future__ import annotations

import csv
import json
from pathlib import Path

from ..models import CandidateProfile, RawJobListing
from .base import BaseConnector, ConnectorUnavailableError

_ALIASES: dict[str, list[str]] = {
    "title": ["title", "job_title", "role", "position", "designation"],
    "company": ["company", "company_name", "employer", "organization"],
    "location": ["location", "city", "locations"],
    "description": ["description", "job_description", "jd", "summary"],
    "skills": ["skills", "key_skills", "required_skills"],
    "salary_text": ["salary", "salary_text", "ctc", "compensation"],
    "experience_text": ["experience", "experience_text", "exp", "years_of_experience"],
    "posted_at": ["posted_at", "posted_date", "date_posted", "date"],
    "shared_at": ["shared_at", "post_date"],
    "job_url": ["job_url", "url", "source_url", "link", "original_url"],
    "application_url": ["application_url", "apply_url", "naukri_url", "external_url"],
    "external_job_id": ["external_job_id", "job_id", "id"],
    "source_name": ["source", "source_name", "platform"],
    "is_official": ["is_official", "official"],
    "is_recruiter_post": ["is_recruiter_post", "recruiter_post"],
    "recruiter_name": ["recruiter_name", "poster_name", "author"],
}


def _pick(row: dict[str, object], field: str) -> str | None:
    lower_map = {str(k).strip().lower(): v for k, v in row.items()}
    for alias in _ALIASES.get(field, [field]):
        val = lower_map.get(alias)
        if val is not None and str(val).strip():
            return str(val).strip()
    return None


def _to_bool(value: str | None) -> bool:
    if not value:
        return False
    return value.strip().lower() in {"1", "true", "yes", "y"}


def parse_rows(rows: list[dict[str, object]], default_source: str = "csv_import") -> list[RawJobListing]:
    out: list[RawJobListing] = []
    for row in rows:
        title = _pick(row, "title")
        company = _pick(row, "company")
        job_url = _pick(row, "job_url") or _pick(row, "application_url")
        if not title or not company or not job_url:
            continue
        skills_raw = _pick(row, "skills") or ""
        skills = [s.strip() for s in skills_raw.replace(";", ",").split(",") if s.strip()]
        out.append(
            RawJobListing(
                source_name=_pick(row, "source_name") or default_source,
                title=title,
                company=company,
                location=_pick(row, "location"),
                description=_pick(row, "description"),
                skills=skills,
                salary_text=_pick(row, "salary_text"),
                experience_text=_pick(row, "experience_text"),
                posted_at=_pick(row, "posted_at"),
                shared_at=_pick(row, "shared_at"),
                job_url=job_url,
                application_url=_pick(row, "application_url") or job_url,
                external_job_id=_pick(row, "external_job_id"),
                is_official=_to_bool(_pick(row, "is_official")),
                is_recruiter_post=_to_bool(_pick(row, "is_recruiter_post")),
                recruiter_name=_pick(row, "recruiter_name"),
                raw_payload={"imported_from": default_source},
            )
        )
    return out


class CSVImportConnector(BaseConnector):
    source_name = "csv_import"

    def __init__(self, settings, storage=None, file_path: str | Path | None = None) -> None:
        super().__init__(settings, storage)
        self.file_path = Path(file_path) if file_path else None

    def fetch_jobs(self, profile: CandidateProfile) -> list[RawJobListing]:
        if not self.file_path or not self.file_path.exists():
            raise ConnectorUnavailableError("No CSV/JSON import file provided.")

        if self.file_path.suffix.lower() == ".json":
            data = json.loads(self.file_path.read_text(encoding="utf-8"))
            rows = data if isinstance(data, list) else data.get("jobs", [])
            return parse_rows(rows, default_source="json_import")

        with self.file_path.open("r", encoding="utf-8-sig", newline="") as fh:
            reader = csv.DictReader(fh)
            return parse_rows(list(reader), default_source="csv_import")
