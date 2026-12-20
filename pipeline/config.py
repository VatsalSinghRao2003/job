"""Configuration and default candidate profile settings."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from datetime import date

from dotenv import load_dotenv

load_dotenv()


def _parse_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


DEFAULT_PRIMARY_SKILLS: list[str] = [
    "Java",
    "Core Java",
    "Spring Boot",
    "Spring Cloud",
    "REST APIs",
    "Microservices",
    "MySQL",
    "Hibernate",
    "SQL",
]

DEFAULT_SECONDARY_SKILLS: list[str] = [
    "React",
    "JavaScript",
    "Python",
    "Git",
    "Spring AI",
]

DEFAULT_TARGET_DESIGNATIONS: list[str] = [
    "Java Developer",
    "Java Backend Developer",
    "Backend Software Engineer",
    "Software Engineer I",
    "SDE 1",
    "Associate Software Engineer",
    "Spring Boot Developer",
    "Java Microservices Developer",
    "Full Stack Developer (Java + React)",
    "Application Developer",
    "Software Development Engineer",
    "Software Engineer",
    "Programmer Analyst",
]

DEFAULT_PRIORITY_LOCATIONS: list[str] = ["Jaipur", "Ahmedabad", "Remote"]

DEFAULT_SECONDARY_LOCATIONS: list[str] = [
    "Bengaluru",
    "Pune",
    "Hyderabad",
    "Gurgaon",
    "Noida",
    "Mumbai",
]

DEFAULT_EXCLUDED_LOCATIONS: list[str] = [
    "Chennai",
    "Coimbatore",
    "Thiruvananthapuram",
    "Trivandrum",
    "Kerala",
    "Tamil Nadu",
    "Kolkata",
]

DEFAULT_SEARCH_KEYWORDS: list[str] = [
    "Java",
    "Spring Boot",
    "Microservices",
    "Backend",
    "REST API",
    "Hibernate",
    "SDE 1",
    "Software Engineer",
]

DEFAULT_RECRUITER_PHRASES: list[str] = [
    "We're hiring Java Developer",
    "Java Developer hiring",
    "Spring Boot Developer",
    "Backend Engineer",
    "Java Microservices",
    "Software Engineer",
    "Immediate joiners",
    "Hiring 1-3 years experience",
    "SDE 1 hiring",
]

DEFAULT_SCORE_WEIGHTS: dict[str, float] = {
    "skills": 35.0,
    "role": 20.0,
    "experience": 15.0,
    "location": 10.0,
    "salary": 10.0,
    "freshness": 10.0,
}

# Verified real public ATS career boards for optional initial watchlist
DEFAULT_WATCHLIST_COMPANIES: list[dict[str, object]] = [
    {
        "company_name": "Razorpay",
        "career_url": "https://boards.greenhouse.io/razorpaysoftwareprivatelimited",
        "ats_type": "greenhouse",
        "ats_identifier": "razorpaysoftwareprivatelimited",
        "location_hints": ["Bengaluru", "Remote", "India"],
    },
    {
        "company_name": "Paytm",
        "career_url": "https://jobs.lever.co/paytm",
        "ats_type": "lever",
        "ats_identifier": "paytm",
        "location_hints": ["Noida", "Bengaluru", "Mumbai", "India"],
    },
    {
        "company_name": "Stripe",
        "career_url": "https://boards.greenhouse.io/stripe",
        "ats_type": "greenhouse",
        "ats_identifier": "stripe",
        "location_hints": ["Bengaluru", "Remote", "India"],
    },
    {
        "company_name": "Databricks",
        "career_url": "https://boards.greenhouse.io/databricks",
        "ats_type": "greenhouse",
        "ats_identifier": "databricks",
        "location_hints": ["Bengaluru", "Remote", "India"],
    },
    {
        "company_name": "Coinbase",
        "career_url": "https://boards.greenhouse.io/coinbase",
        "ats_type": "greenhouse",
        "ats_identifier": "coinbase",
        "location_hints": ["Remote", "India"],
    },
]


@dataclass
class Settings:
    supabase_url: str = field(default_factory=lambda: os.getenv("SUPABASE_URL", "").strip())
    supabase_service_role_key: str = field(
        default_factory=lambda: os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()
    )
    pipeline_owner_user_id: str = field(
        default_factory=lambda: os.getenv("PIPELINE_OWNER_USER_ID", "").strip()
    )
    app_url: str = field(default_factory=lambda: os.getenv("NEXT_PUBLIC_APP_URL", "").strip())

    # Telegram
    telegram_bot_token: str = field(
        default_factory=lambda: os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    )
    telegram_chat_id: str = field(
        default_factory=lambda: os.getenv("TELEGRAM_CHAT_ID", "").strip()
    )

    # IMAP email job alerts (Naukri / Indeed permitted alert forwarding)
    alert_imap_host: str = field(
        default_factory=lambda: os.getenv("ALERT_IMAP_HOST", "imap.gmail.com").strip()
    )
    alert_imap_port: int = field(
        default_factory=lambda: int(os.getenv("ALERT_IMAP_PORT", "993"))
    )
    alert_imap_user: str = field(default_factory=lambda: os.getenv("ALERT_IMAP_USER", "").strip())
    alert_imap_password: str = field(
        default_factory=lambda: os.getenv("ALERT_IMAP_PASSWORD", "").strip()
    )
    alert_imap_folder: str = field(
        default_factory=lambda: os.getenv("ALERT_IMAP_FOLDER", "INBOX").strip()
    )
    alert_imap_lookback_days: int = field(
        default_factory=lambda: int(os.getenv("ALERT_IMAP_LOOKBACK_DAYS", "7"))
    )

    # Optional public RSS feeds (comma-separated URLs)
    linkedin_public_feeds: list[str] = field(
        default_factory=lambda: [
            u.strip() for u in os.getenv("LINKEDIN_PUBLIC_RSS_FEEDS", "").split(",") if u.strip()
        ]
    )
    indeed_public_feeds: list[str] = field(
        default_factory=lambda: [
            u.strip() for u in os.getenv("INDEED_PUBLIC_RSS_FEEDS", "").split(",") if u.strip()
        ]
    )

    # Pipeline controls
    relaxed_eligibility_mode: bool = field(
        default_factory=lambda: _parse_bool(os.getenv("RELAXED_ELIGIBILITY_MODE"), default=True)
    )
    timezone: str = field(default_factory=lambda: os.getenv("PIPELINE_TIMEZONE", "Asia/Kolkata"))
    max_retries: int = field(default_factory=lambda: int(os.getenv("PIPELINE_MAX_RETRIES", "3")))
    request_timeout: float = field(
        default_factory=lambda: float(os.getenv("PIPELINE_REQUEST_TIMEOUT", "20"))
    )
    user_agent: str = field(
        default_factory=lambda: os.getenv(
            "USER_AGENT", "PersonalJobSearchAssistant/1.0 (+job-discovery-automation)"
        )
    )

    @property
    def supabase_configured(self) -> bool:
        return bool(
            self.supabase_url and self.supabase_service_role_key and self.pipeline_owner_user_id
        )

    @property
    def telegram_configured(self) -> bool:
        return bool(self.telegram_bot_token and self.telegram_chat_id)

    @property
    def imap_configured(self) -> bool:
        return bool(self.alert_imap_host and self.alert_imap_user and self.alert_imap_password)


DEFAULT_CANDIDATE_PROFILE_DATA = {
    "full_name": "Vatsal Singh Rao",
    "current_employer": "Infosys",
    "current_designation": "System Engineer",
    "employment_start_date": date(2025, 6, 16),
    "education_degree": "B.Tech Information Technology",
    "education_college": "SKIT Jaipur",
    "education_university": "Rajasthan Technical University",
    "graduation_date": "May 2025",
    "cgpa": 8.7,
}
