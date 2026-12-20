"""Freshness categorization strictly using original publication/share dates."""

from __future__ import annotations

from datetime import datetime, timezone

from .models import FreshnessCategory


def categorize_freshness(
    posted_at: datetime | None,
    shared_at: datetime | None = None,
    now: datetime | None = None,
) -> tuple[FreshnessCategory, float, str]:
    """Classify freshness WITHOUT ever substituting discovered_at for posted_at.

    Returns (category, score_ratio_0_to_1, human_label).
    """
    effective = posted_at or shared_at
    if effective is None:
        return "unknown", 0.50, "Posting date unavailable"

    if effective.tzinfo is None:
        effective = effective.replace(tzinfo=timezone.utc)

    ref = now or datetime.now(timezone.utc)
    if ref.tzinfo is None:
        ref = ref.replace(tzinfo=timezone.utc)

    age_seconds = max((ref - effective).total_seconds(), 0.0)
    age_hours = age_seconds / 3600.0
    age_days = age_hours / 24.0

    if age_hours <= 3:
        return "last_3h", 1.0, "Posted in last 3 hours"
    if age_hours <= 24:
        return "last_24h", 0.92, "Posted in last 24 hours"
    if age_days <= 3:
        return "last_3d", 0.78, "Posted in last 3 days"
    if age_days <= 7:
        return "last_7d", 0.62, "Posted in last 7 days"
    return "older", 0.35, f"Posted {int(age_days)} days ago"
