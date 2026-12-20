"""Deterministic extractors for skills, experience, salary, dates, locations, and URLs."""

from __future__ import annotations

import hashlib
import re
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

# Known technical skills lexicon (case-insensitive matching)
TECH_SKILL_LEXICON: list[str] = [
    "Java",
    "Core Java",
    "Java 8",
    "Java 11",
    "Java 17",
    "Java 21",
    "Spring Boot",
    "Spring Cloud",
    "Spring Security",
    "Spring MVC",
    "Spring Data JPA",
    "Spring AI",
    "Spring",
    "Hibernate",
    "JPA",
    "Microservices",
    "REST APIs",
    "REST API",
    "GraphQL",
    "gRPC",
    "MySQL",
    "PostgreSQL",
    "Oracle",
    "MongoDB",
    "Redis",
    "SQL",
    "NoSQL",
    "Kafka",
    "RabbitMQ",
    "Docker",
    "Kubernetes",
    "AWS",
    "Azure",
    "GCP",
    "CI/CD",
    "Jenkins",
    "Maven",
    "Gradle",
    "JUnit",
    "Mockito",
    "Git",
    "React",
    "TypeScript",
    "JavaScript",
    "Node.js",
    "Next.js",
    "HTML",
    "CSS",
    "Python",
    "Django",
    "FastAPI",
    "Linux",
    "Elasticsearch",
    "System Design",
    "DSA",
    "Data Structures",
    "Algorithms",
    "Multithreading",
    "Concurrency",
    "OAuth",
    "JWT",
    "Swagger",
    "OpenAPI",
]

# Skill aliases normalized to canonical name
SKILL_ALIASES: dict[str, str] = {
    "rest": "REST APIs",
    "rest api": "REST APIs",
    "restful api": "REST APIs",
    "restful apis": "REST APIs",
    "restful web services": "REST APIs",
    "spring-boot": "Spring Boot",
    "springboot": "Spring Boot",
    "springcloud": "Spring Cloud",
    "spring-cloud": "Spring Cloud",
    "springai": "Spring AI",
    "micro-services": "Microservices",
    "microservice": "Microservices",
    "core-java": "Core Java",
    "reactjs": "React",
    "react.js": "React",
    "js": "JavaScript",
    "node": "Node.js",
    "postgres": "PostgreSQL",
    "k8s": "Kubernetes",
    "my sql": "MySQL",
}

_TRACKING_PARAMS = {
    "utm_source",
    "utm_medium",
    "utm_campaign",
    "utm_term",
    "utm_content",
    "fbclid",
    "gclid",
    "ref",
    "refid",
    "src",
    "trackingid",
    "trk",
    "jk_source",
}


def normalize_whitespace(text: str | None) -> str:
    if not text:
        return ""
    return re.sub(r"\s+", " ", text).strip()


def normalize_company(company: str) -> str:
    value = normalize_whitespace(company).lower()
    # Strip common legal suffixes for better duplicate detection
    value = re.sub(
        r"\b(pvt\.?\s*ltd\.?|private limited|limited|ltd\.?|inc\.?|llc|llp|corp\.?|corporation|technologies|technology|solutions|india|software)\b",
        "",
        value,
    )
    value = re.sub(r"[^a-z0-9]+", " ", value)
    return normalize_whitespace(value) or normalize_whitespace(company).lower()


def normalize_title(title: str) -> str:
    value = normalize_whitespace(title).lower()
    # Normalize common roman numerals / labels
    value = re.sub(r"\bsde[\s\-]*i\b", "sde 1", value)
    value = re.sub(r"\bsde[\s\-]*ii\b", "sde 2", value)
    value = re.sub(r"\bsoftware engineer[\s\-]*i\b", "software engineer 1", value)
    value = re.sub(r"\bsoftware engineer[\s\-]*ii\b", "software engineer 2", value)
    value = re.sub(r"[^a-z0-9+# ]+", " ", value)
    return normalize_whitespace(value)


def normalize_location(location: str | None) -> str:
    if not location:
        return ""
    value = normalize_whitespace(location).lower()
    aliases = {
        "bangalore": "bengaluru",
        "blr": "bengaluru",
        "gurugram": "gurgaon",
        "ggn": "gurgaon",
        "hyd": "hyderabad",
        "trivandrum": "thiruvananthapuram",
        "calcutta": "kolkata",
        "bombay": "mumbai",
        "wfh": "remote",
        "work from home": "remote",
    }
    for src, target in aliases.items():
        value = re.sub(rf"\b{re.escape(src)}\b", target, value)
    return normalize_whitespace(value)


def analyze_location(
    location: str | None,
    priority_locations: list[str],
    excluded_locations: list[str],
) -> tuple[bool, bool, bool]:
    """Returns (is_remote, is_relocation_required, is_excluded_location)."""
    norm = normalize_location(location)
    if not norm:
        return False, False, False

    is_remote = bool(re.search(r"\b(remote|work from home|wfh|anywhere)\b", norm))

    norm_excluded = [normalize_location(loc) for loc in excluded_locations if loc.strip()]
    is_excluded = False
    if norm_excluded and not is_remote:
        # Mark excluded only if every city token mentioned is excluded (or any excluded city appears)
        if any(ex and ex in norm for ex in norm_excluded):
            is_excluded = True

    norm_priority = [normalize_location(loc) for loc in priority_locations if loc.strip()]
    matches_priority = is_remote or any(p and p in norm for p in norm_priority)
    # Relocation likely required if location is specified, non-remote, and not Jaipur/Ahmedabad/Remote
    is_relocation_required = bool(norm) and not matches_priority and "india" != norm

    return is_remote, is_relocation_required, is_excluded


def sanitize_url(url: str | None) -> str | None:
    if not url:
        return None
    cleaned = url.strip()
    if not cleaned:
        return None
    parts = urlsplit(cleaned)
    if parts.scheme.lower() not in {"http", "https"} or not parts.netloc:
        return None
    return cleaned


def canonicalize_url(url: str | None) -> str:
    safe = sanitize_url(url)
    if not safe:
        return ""
    parts = urlsplit(safe)
    query_pairs = [
        (k, v)
        for k, v in parse_qsl(parts.query, keep_blank_values=False)
        if k.lower() not in _TRACKING_PARAMS
    ]
    query_pairs.sort()
    path = parts.path.rstrip("/")
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), path, urlencode(query_pairs), ""))


def extract_skills(
    text: str | None,
    explicit_skills: list[str] | None = None,
    extra_watchlist: list[str] | None = None,
) -> list[str]:
    """Extract normalized technical skills from explicit list + description/title text."""
    found: dict[str, str] = {}

    def _add(raw_skill: str) -> None:
        cleaned = normalize_whitespace(raw_skill)
        if not cleaned or len(cleaned) < 2:
            return
        lower = cleaned.lower()
        canonical = SKILL_ALIASES.get(lower, cleaned)
        found[canonical.lower()] = canonical

    for item in explicit_skills or []:
        _add(item)

    corpus = (text or "").lower()
    if corpus:
        candidates = list(TECH_SKILL_LEXICON) + list(extra_watchlist or [])
        for skill in candidates:
            s_lower = skill.lower().strip()
            if not s_lower:
                continue
            # Careful word boundary matching so "Java" doesn't match "JavaScript"
            if s_lower == "java":
                if re.search(r"\bjava\b(?!\s*script)", corpus):
                    _add("Java")
                continue
            if s_lower == "spring":
                if re.search(r"\bspring\b(?!\s*(boot|cloud|security|mvc|data|ai))", corpus):
                    _add("Spring")
                continue
            if re.search(rf"(?<![a-z0-9]){re.escape(s_lower)}(?![a-z0-9])", corpus):
                _add(skill)

    # Also match aliases directly inside text
    for alias, canonical in SKILL_ALIASES.items():
        if len(alias) >= 4 and re.search(rf"(?<![a-z0-9]){re.escape(alias)}(?![a-z0-9])", corpus):
            _add(canonical)

    return sorted(found.values(), key=lambda x: x.lower())


def parse_experience(
    text: str | None,
    explicit_min: float | None = None,
    explicit_max: float | None = None,
) -> tuple[float | None, float | None, str | None]:
    """Parse experience requirement without inventing values.

    Returns (exp_min, exp_max, normalized_text).
    """
    raw_text = normalize_whitespace(text) if text else None

    if explicit_min is not None or explicit_max is not None:
        exp_min = float(explicit_min) if explicit_min is not None else None
        exp_max = float(explicit_max) if explicit_max is not None else None
        if not raw_text:
            if exp_min is not None and exp_max is not None:
                raw_text = f"{_fmt_num(exp_min)}-{_fmt_num(exp_max)} years"
            elif exp_min is not None:
                raw_text = f"{_fmt_num(exp_min)}+ years"
            elif exp_max is not None:
                raw_text = f"Up to {_fmt_num(exp_max)} years"
        return exp_min, exp_max, raw_text

    if not raw_text:
        return None, None, None

    low = raw_text.lower()

    if any(
        marker in low
        for marker in ["not specified", "not mentioned", "undisclosed", "n/a", "none"]
    ):
        return None, None, "Not specified"

    if re.search(r"\b(fresher|freshers|entry[\s\-]*level|new grad|graduate|campus)\b", low):
        range_match = re.search(r"(\d+(?:\.\d+)?)\s*(?:-|to|–|—)\s*(\d+(?:\.\d+)?)\s*(?:yrs?|years?)", low)
        if range_match:
            return float(range_match.group(1)), float(range_match.group(2)), f"{_fmt_num(float(range_match.group(1)))}-{_fmt_num(float(range_match.group(2)))} years"
        short_label = raw_text if len(raw_text) <= 40 else "Entry-level / fresher"
        return 0.0, 1.0, short_label

    # Range: "1-3 years", "2 to 4 yrs", "0 - 2 yr"
    m = re.search(
        r"(\d+(?:\.\d+)?)\s*(?:-|to|–|—)\s*(\d+(?:\.\d+)?)\s*\+?\s*(?:yrs?|years?|yoe)\b",
        low,
    )
    if m:
        lo, hi = float(m.group(1)), float(m.group(2))
        if lo <= hi <= 30:
            return lo, hi, f"{_fmt_num(lo)}-{_fmt_num(hi)} years"

    # Explicit "experience: 1-3" without the word years
    m = re.search(
        r"(?:experience|exp)\s*[:\-]?\s*(\d+(?:\.\d+)?)\s*(?:-|to|–|—)\s*(\d+(?:\.\d+)?)\b",
        low,
    )
    if m:
        lo, hi = float(m.group(1)), float(m.group(2))
        if lo <= hi <= 30:
            return lo, hi, f"{_fmt_num(lo)}-{_fmt_num(hi)} years"

    # Minimum / plus: "2+ years", "minimum 3 years", "at least 1.5 yrs"
    m = re.search(
        r"(?:min(?:imum)?\.?\s*|at\s+least\s+)?(\d+(?:\.\d+)?)\s*\+?\s*(?:yrs?|years?|yoe)\b(?:\s*(?:or\s+more|plus|\+|of\s+experience))?",
        low,
    )
    if m:
        val = float(m.group(1))
        if 0 <= val <= 30:
            if "+" in m.group(0) or "min" in m.group(0) or "at least" in m.group(0) or "more" in m.group(0):
                return val, None, f"{_fmt_num(val)}+ years"
            if re.search(r"\b(up\s*to|max|maximum|less\s*than)\b", low):
                return 0.0, val, f"Up to {_fmt_num(val)} years"
            return val, val, f"{_fmt_num(val)} years"

    return None, None, None


def parse_salary_lpa(
    text: str | None,
    explicit_min: float | None = None,
    explicit_max: float | None = None,
) -> tuple[float | None, float | None, str | None]:
    """Parse salary in INR LPA when present. Never guesses undisclosed salaries."""
    raw_text = normalize_whitespace(text) if text else None

    if explicit_min is not None or explicit_max is not None:
        return (
            float(explicit_min) if explicit_min is not None else None,
            float(explicit_max) if explicit_max is not None else None,
            raw_text,
        )

    if not raw_text:
        return None, None, None

    low = raw_text.lower().replace(",", "")
    if any(m in low for m in ["not disclosed", "undisclosed", "confidential", "competitive", "n/a"]):
        return None, None, "Not disclosed"

    # "10-15 LPA", "₹12L - ₹18L", "8 - 14 lacs"
    m = re.search(
        r"(?:₹|rs\.?|inr)?\s*(\d+(?:\.\d+)?)\s*(?:l|lac|lacs|lakh|lakhs|lpa)?\s*(?:-|to|–|—)\s*(?:₹|rs\.?|inr)?\s*(\d+(?:\.\d+)?)\s*(?:l|lac|lacs|lakh|lakhs|lpa)\b",
        low,
    )
    if m:
        lo, hi = float(m.group(1)), float(m.group(2))
        if 0 < lo <= hi <= 500:
            return lo, hi, raw_text

    # Single LPA: "12 LPA"
    m = re.search(r"(?:₹|rs\.?|inr)?\s*(\d+(?:\.\d+)?)\s*(?:lpa|lakhs?\s*(?:pa|p\.a\.|per\s*annum)?)\b", low)
    if m:
        val = float(m.group(1))
        if 0 < val <= 500:
            return val, val, raw_text

    # Raw rupees per annum: "800000 - 1500000 PA"
    m = re.search(r"(\d{6,8})\s*(?:-|to|–|—)\s*(\d{6,8})", low)
    if m:
        lo, hi = round(float(m.group(1)) / 100000.0, 2), round(float(m.group(2)) / 100000.0, 2)
        if 0 < lo <= hi <= 500:
            return lo, hi, raw_text

    return None, None, raw_text


def parse_datetime(value: datetime | str | int | float | None, now: datetime | None = None) -> datetime | None:
    """Parse timestamps cleanly. Never substitutes current time for missing posting dates."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    if isinstance(value, (int, float)):
        # Handle milliseconds vs seconds epoch
        ts = value / 1000.0 if value > 1e12 else float(value)
        try:
            return datetime.fromtimestamp(ts, tz=timezone.utc)
        except (OSError, OverflowError, ValueError):
            return None

    raw = normalize_whitespace(str(value))
    if not raw:
        return None

    low = raw.lower()
    ref = now or datetime.now(timezone.utc)

    if low in {"just now", "just posted", "today", "few minutes ago", "moments ago"}:
        return ref
    if low == "yesterday":
        return ref - timedelta(days=1)

    rel = re.search(r"(\d+)\s*(min|minute|minutes|hr|hrs|hour|hours|d|day|days|wk|week|weeks|mo|month|months)\s*ago", low)
    if rel:
        qty = int(rel.group(1))
        unit = rel.group(2)
        if unit.startswith("min"):
            return ref - timedelta(minutes=qty)
        if unit.startswith(("hr", "hour")):
            return ref - timedelta(hours=qty)
        if unit.startswith("d"):
            return ref - timedelta(days=qty)
        if unit.startswith("w"):
            return ref - timedelta(weeks=qty)
        if unit.startswith("mo"):
            return ref - timedelta(days=qty * 30)

    # ISO 8601
    try:
        iso_str = raw.replace("Z", "+00:00")
        dt = datetime.fromisoformat(iso_str)
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        pass

    # RFC 2822 (RSS feeds / emails)
    try:
        dt = parsedate_to_datetime(raw)
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError, IndexError):
        pass

    # Common date formats
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%d %b %Y", "%d %B %Y", "%b %d, %Y", "%B %d, %Y"):
        try:
            return datetime.strptime(raw, fmt).replace(tzinfo=timezone.utc)
        except ValueError:
            continue

    return None


def make_content_hash(company_norm: str, title_norm: str, location_norm: str, external_id: str | None = None) -> str:
    payload = f"{company_norm}|{title_norm}|{location_norm}|{external_id or ''}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:32]


def make_observation_hash(
    source_name: str,
    source_url: str,
    exp_text: str | None,
    salary_text: str | None,
    title: str,
    description: str | None,
) -> str:
    desc_sig = (description or "")[:240]
    payload = f"{source_name.lower()}|{canonicalize_url(source_url)}|{exp_text or ''}|{salary_text or ''}|{title}|{desc_sig}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:32]


def _fmt_num(val: float) -> str:
    return str(int(val)) if float(val).is_integer() else f"{val:.1f}"
