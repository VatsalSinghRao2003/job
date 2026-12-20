"""Telegram Bot API daily summary notification sender (100% Free)."""

from __future__ import annotations

import html
from typing import Any

import httpx

from .models import PipelineReport

TELEGRAM_MAX_LEN = 3900


def format_telegram_summary(report: PipelineReport, dashboard_url: str | None = None) -> list[str]:
    """Format a rich, HTML-safe Telegram summary split into <= 3900-char chunks."""
    esc = html.escape
    lines: list[str] = [
        "<b>Daily Job Search Summary</b>",
        f"Run ID: <code>{esc(report.pipeline_run_id[:8])}</code> | Trigger: {esc(report.trigger_type)}",
        "",
        f"<b>Total fetched:</b> {report.total_fetched}",
        f"<b>Newly discovered:</b> {report.total_new}",
        f"<b>Updated / merged:</b> {report.total_updated} (duplicates merged: {report.total_duplicates_merged})",
        f"<b>Posted in last 24h:</b> {report.fresh_24h_count}",
        f"<b>Recruiter posts:</b> {report.recruiter_posts_count}",
        f"<b>Unspecified experience:</b> {report.unspecified_experience_count}",
        f"<b>Experience conflicts:</b> {report.total_conflicts_detected}",
    ]

    if report.top_matches:
        lines.append("")
        lines.append("<b>Top Matches:</b>")
        for idx, job in enumerate(report.top_matches[:10], start=1):
            title = esc(str(job.get("title", "Untitled")))
            company = esc(str(job.get("company", "Unknown")))
            score = job.get("match_score", 0)
            exp = esc(str(job.get("experience_text") or "Not specified"))
            loc = esc(str(job.get("location") or "Unknown"))
            url = job.get("application_url") or job.get("job_url") or ""
            conflict_flag = " [CONFLICT]" if job.get("has_experience_conflict") else ""
            recruiter_flag = " [RECRUITER]" if job.get("is_recruiter_post") else ""
            link_part = f' — <a href="{esc(str(url))}">Apply</a>' if url else ""
            lines.append(
                f"{idx}. <b>{title}</b> @ {company} ({score:.0f}%){conflict_flag}{recruiter_flag}\n"
                f"   Exp: {exp} | Loc: {loc}{link_part}"
            )

    failed = [c for c in report.connector_results if c.status in {"failed", "unavailable"}]
    if failed:
        lines.append("")
        lines.append("<b>Connector Status / Warnings:</b>")
        for c in failed:
            msg = esc((c.error_message or c.status)[:160])
            lines.append(f"• {esc(c.source_name)}: <i>{esc(c.status)}</i> — {msg}")

    if dashboard_url:
        lines.append("")
        lines.append(f'<a href="{esc(dashboard_url)}">Open Dashboard</a>')

    full_text = "\n".join(lines)
    if len(full_text) <= TELEGRAM_MAX_LEN:
        return [full_text]

    # Split safely on newlines
    chunks: list[str] = []
    current: list[str] = []
    current_len = 0
    for line in lines:
        if current and current_len + len(line) + 1 > TELEGRAM_MAX_LEN:
            chunks.append("\n".join(current))
            current = [line]
            current_len = len(line)
        else:
            current.append(line)
            current_len += len(line) + 1
    if current:
        chunks.append("\n".join(current))
    return chunks


def send_telegram_messages(
    bot_token: str,
    chat_id: str,
    messages: list[str],
    timeout: float = 15.0,
) -> tuple[bool, str | None]:
    """Send pre-formatted HTML messages via Telegram Bot API."""
    if not bot_token or not chat_id:
        return False, "Telegram bot token or chat ID not configured."

    endpoint = f"https://api.telegram.org/bot{bot_token}/sendMessage"
    try:
        with httpx.Client(timeout=timeout) as client:
            for msg in messages:
                resp = client.post(
                    endpoint,
                    json={
                        "chat_id": chat_id,
                        "text": msg,
                        "parse_mode": "HTML",
                        "disable_web_page_preview": True,
                    },
                )
                if resp.status_code != 200:
                    return False, f"Telegram API HTTP {resp.status_code}: {resp.text[:250]}"
        return True, None
    except Exception as exc:
        return False, f"Telegram send failed: {exc}"
