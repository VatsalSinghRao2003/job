"""Comprehensive unit & integration tests for the job discovery & matching pipeline."""

from __future__ import annotations

import csv
import tempfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from pipeline.config import Settings
from pipeline.connectors.ambitionbox import AmbitionBoxConnector
from pipeline.connectors.base import BaseConnector
from pipeline.connectors.csv_import import CSVImportConnector
from pipeline.connectors.linkedin_public import parse_recruiter_post_text
from pipeline.connectors.naukri_alerts import NaukriAlertsConnector
from pipeline.experience import calculate_experience_years, classify_experience, reconcile_observations
from pipeline.extractors import (
    analyze_location,
    extract_skills,
    parse_experience,
    parse_salary_lpa,
)
from pipeline.freshness import categorize_freshness
from pipeline.models import CandidateProfile, RawJobListing
from pipeline.notifier import format_telegram_summary
from pipeline.run_pipeline import run_pipeline
from pipeline.scoring import score_job
from pipeline.storage import SQLiteStorage, default_candidate_profile


def test_dynamic_experience_calculation():
    start = date(2025, 6, 16)
    assert calculate_experience_years(start, as_of=date(2025, 6, 16)) == 0.0
    assert calculate_experience_years(start, as_of=date(2026, 6, 16)) == 1.0
    yrs = calculate_experience_years(start, as_of=date(2026, 12, 16))
    assert 1.48 <= yrs <= 1.52


def test_missing_experience_remains_eligible_and_neutral():
    cat, ratio, text, warning = classify_experience(1.5, None, None, None, relaxed_mode=True)
    assert cat == "not_specified"
    assert ratio >= 0.65
    assert warning is None
    assert "not specified" in text.lower()


def test_slightly_higher_experience_not_rejected():
    cat, ratio, _text, warning = classify_experience(1.5, 2.0, 4.0, "2-4 years", relaxed_mode=True)
    assert cat == "slightly_higher"
    assert ratio >= 0.70
    assert warning is not None


def test_significantly_higher_experience_kept_with_warning():
    cat, ratio, _text, warning = classify_experience(1.5, 5.0, 8.0, "5-8 years", relaxed_mode=True)
    assert cat == "significantly_higher"
    assert ratio > 0
    assert warning is not None
    assert "not discarded" in warning.lower()


def test_conflicting_experience_ambitionbox_naukri_official():
    observations = [
        {"source_name": "ambitionbox", "experience_min": 1.0, "experience_max": 2.0, "experience_text": "1-2 years", "is_official": False},
        {"source_name": "naukri", "experience_min": 2.0, "experience_max": 4.0, "experience_text": "2-4 years", "is_official": False},
    ]
    rec = reconcile_observations(observations)
    assert rec["has_experience_conflict"] is True
    assert len(rec["experience_sources"]) == 2
    # Must NOT silently pick the highest requirement (2-4 years)
    assert rec["experience_min"] == 1.0

    # When official employer listing is present with unspecified experience, official is preferred
    observations.append(
        {"source_name": "career_page:Acme", "experience_min": None, "experience_max": None, "experience_text": "Not specified", "is_official": True}
    )
    rec2 = reconcile_observations(observations)
    assert rec2["official_source_present"] is True
    assert rec2["has_experience_conflict"] is True
    assert rec2["experience_min"] is None
    assert rec2["experience_text"] == "Not specified"


def test_duplicate_detection_preserves_both_sources_and_conflict():
    storage = SQLiteStorage(":memory:")
    profile = default_candidate_profile()

    ab_connector = AmbitionBoxConnector(Settings(), storage)
    naukri_connector = NaukriAlertsConnector(Settings(), storage)

    raw_ab = RawJobListing(
        source_name="ambitionbox",
        title="Java Backend Developer",
        company="FinTech Corp Pvt Ltd",
        location="Jaipur",
        experience_text="1-2 years",
        salary_text="10-14 LPA",
        description="Spring Boot, Microservices, MySQL, REST APIs, Hibernate",
        job_url="https://www.ambitionbox.com/jobs/fintech-java-123",
        application_url="https://www.naukri.com/job-listings-java-backend-fintech-1234567890",
        posted_at="2026-12-20T06:00:00Z",
    )
    raw_nk = RawJobListing(
        source_name="naukri",
        title="Java Backend Developer",
        company="FinTech Corp",
        location="Jaipur",
        experience_text="2-4 years",
        salary_text="Not disclosed",
        description="Spring Boot, Microservices, MySQL, REST APIs, Hibernate, Docker",
        job_url="https://www.naukri.com/job-listings-java-backend-fintech-1234567890",
        application_url="https://www.naukri.com/job-listings-java-backend-fintech-1234567890",
        external_job_id="1234567890",
        posted_at="2026-12-19T10:00:00Z",
    )

    res1 = storage.upsert_normalized_job(ab_connector.normalize_job(raw_ab, profile), profile)
    res2 = storage.upsert_normalized_job(naukri_connector.normalize_job(raw_nk, profile), profile)

    assert res1["is_new"] is True
    assert res2["is_new"] is False
    assert res2["duplicate_merged"] is True
    assert res2["conflict_detected"] is True

    jobs = storage.list_jobs()
    assert len(jobs) == 1
    job = jobs[0]
    assert job["has_experience_conflict"] is True
    assert "Docker" in job["skills"]
    assert "Spring Boot" in job["skills"]

    obs = storage.list_observations(job["id"])
    assert len(obs) == 2
    assert {o["source_name"] for o in obs} == {"ambitionbox", "naukri"}
    # Re-running the same observation is idempotent
    res3 = storage.upsert_normalized_job(naukri_connector.normalize_job(raw_nk, profile), profile)
    assert res3["is_new"] is False
    assert len(storage.list_observations(job["id"])) == 2
    storage.close()


def test_freshness_never_uses_discovery_time():
    now = datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc)
    assert categorize_freshness(None, None, now=now)[0] == "unknown"
    assert categorize_freshness(now - timedelta(hours=1), now=now)[0] == "last_3h"
    assert categorize_freshness(now - timedelta(hours=10), now=now)[0] == "last_24h"
    assert categorize_freshness(now - timedelta(days=2), now=now)[0] == "last_3d"
    assert categorize_freshness(now - timedelta(days=5), now=now)[0] == "last_7d"
    assert categorize_freshness(now - timedelta(days=15), now=now)[0] == "older"


def test_location_and_salary_scoring_rules():
    profile = default_candidate_profile()
    is_rem, is_reloc, is_excl = analyze_location("Chennai, Tamil Nadu", profile.priority_locations, profile.excluded_locations)
    assert is_rem is False
    assert is_reloc is True
    assert is_excl is True

    is_rem2, is_reloc2, is_excl2 = analyze_location("Jaipur, Rajasthan", profile.priority_locations, profile.excluded_locations)
    assert is_rem2 is False
    assert is_reloc2 is False
    assert is_excl2 is False

    assert parse_salary_lpa("10-15 LPA")[:2] == (10.0, 15.0)
    assert parse_salary_lpa("Not disclosed")[:2] == (None, None)
    assert parse_experience("1-3 yrs")[:2] == (1.0, 3.0)
    assert parse_experience("Not specified")[:2] == (None, None)

    skills = extract_skills("Strong Java, Spring Boot, REST APIs, ReactJS, MySQL, JavaScript")
    assert "Java" in skills
    assert "Spring Boot" in skills
    assert "REST APIs" in skills
    assert "React" in skills
    assert "JavaScript" in skills

    # Undisclosed salary + unspecified experience must still yield solid advisory score
    match = score_job(
        {
            "title": "Java Backend Developer",
            "description": "Build Spring Boot microservices with MySQL and REST APIs.",
            "skills": ["Java", "Spring Boot", "Microservices", "MySQL", "REST APIs"],
            "location": "Remote",
            "is_remote": True,
            "is_excluded_location": False,
            "experience_min": None,
            "experience_max": None,
            "salary_min": None,
            "salary_max": None,
            "posted_at": datetime.now(timezone.utc) - timedelta(hours=2),
        },
        profile,
    )
    assert match.total_score >= 80
    assert match.salary_match_type == "undisclosed"
    assert match.experience_category == "not_specified"


def test_ambitionbox_preserves_naukri_link():
    html = """
    <div data-testid="job-card">
      <a class="title" href="/jobs/java-dev-99">Java Developer</a>
      <span class="company">Example Tech</span>
      <span class="location">Ahmedabad</span>
      <span class="experience">1-3 yrs</span>
      <a href="https://www.naukri.com/job-listings-java-dev-9988776655">Apply on Naukri</a>
    </div>
    """
    conn = AmbitionBoxConnector(Settings())
    items = conn.parse_html(html)
    assert len(items) == 1
    assert items[0].application_url == "https://www.naukri.com/job-listings-java-dev-9988776655"


def test_naukri_alert_email_parser():
    html = """
    <html><body>
      <div>
        <a href="https://www.naukri.com/job-listings-spring-boot-dev-acme-1122334455">Spring Boot Developer</a>
        | Acme Systems | 1-3 yrs | ₹12-16 LPA | Pune
      </div>
    </body></html>
    """
    conn = NaukriAlertsConnector(Settings())
    items = conn.parse_alert_email(html_body=html, email_date="Sat, 20 Dec 2026 08:00:00 +0530", subject="Naukri Job Alert")
    assert len(items) == 1
    assert items[0].external_job_id == "1122334455"
    assert items[0].experience_text == "1-3 yrs"
    assert items[0].company == "Acme Systems"


def test_linkedin_recruiter_post_parser():
    text = "We're hiring a Java Backend Developer at CloudNest in Jaipur. 1-3 years experience in Spring Boot & Microservices. Apply: https://careers.cloudnest.example/apply/42"
    raw = parse_recruiter_post_text(
        text,
        "https://www.linkedin.com/posts/example-recruiter-123",
        poster_name="Priya Sharma",
        shared_at="2026-12-20T05:00:00Z",
    )
    assert raw.is_recruiter_post is True
    assert raw.recruiter_name == "Priya Sharma"
    assert raw.location == "Jaipur"
    assert raw.application_url == "https://careers.cloudnest.example/apply/42"


def test_connector_failure_isolation_and_csv_import():
    storage = SQLiteStorage(":memory:")
    settings = Settings()

    with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False, newline="") as fh:
        writer = csv.DictWriter(
            fh,
            fieldnames=["title", "company", "location", "experience", "salary", "job_url", "source", "posted_at"],
        )
        writer.writeheader()
        writer.writerow(
            {
                "title": "SDE 1",
                "company": "Jaipur Labs",
                "location": "Jaipur",
                "experience": "0-2 years",
                "salary": "11-15 LPA",
                "job_url": "https://jaipurlabs.example/jobs/sde1",
                "source": "csv_import",
                "posted_at": "2026-12-20T07:00:00Z",
            }
        )
        csv_path = fh.name

    try:
        # Running naukri (unconfigured -> unavailable) + linkedin (unavailable) + csv_import (success)
        report = run_pipeline(
            storage=storage,
            settings=settings,
            connectors_names=["naukri", "linkedin_public", "indeed", "csv_import"],
            import_csv=csv_path,
            trigger_type="cli",
            dry_run=False,
            notify=False,
        )
        statuses = {c.source_name: c.status for c in report.connector_results}
        assert statuses["naukri"] == "unavailable"
        assert statuses["linkedin_public"] == "unavailable"
        assert statuses["indeed"] == "unavailable"
        assert statuses["csv_import"] == "success"
        assert report.total_new == 1

        chunks = format_telegram_summary(report, dashboard_url="https://example.vercel.app")
        assert len(chunks) >= 1
        assert "SDE 1" in chunks[0]
        assert "naukri" in chunks[0]
    finally:
        Path(csv_path).unlink(missing_ok=True)
        storage.close()
