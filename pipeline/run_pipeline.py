"""14-step daily job discovery & matching automation pipeline CLI.

Usage examples:
  python -m pipeline.run_pipeline --storage supabase --notify
  python -m pipeline.run_pipeline --storage sqlite --sqlite-path /tmp/jobs.db --dry-run
  python -m pipeline.run_pipeline --storage sqlite --import-csv sample.csv
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from .config import Settings
from .connectors.ambitionbox import AmbitionBoxConnector
from .connectors.base import BaseConnector
from .connectors.company_careers import CompanyCareersConnector
from .connectors.csv_import import CSVImportConnector
from .connectors.indeed import IndeedConnector
from .connectors.linkedin_public import LinkedInPublicConnector
from .connectors.naukri_alerts import NaukriAlertsConnector
from .freshness import categorize_freshness
from .models import PipelineReport
from .notifier import format_telegram_summary, send_telegram_messages
from .storage import SQLiteStorage, StorageBackend, SupabaseStorage


def build_connectors(
    selected: list[str],
    settings: Settings,
    storage: StorageBackend,
    import_csv: str | None = None,
) -> list[BaseConnector]:
    registry: dict[str, BaseConnector] = {
        "company_careers": CompanyCareersConnector(settings, storage),
        "ambitionbox": AmbitionBoxConnector(settings, storage),
        "naukri": NaukriAlertsConnector(settings, storage),
        "linkedin_public": LinkedInPublicConnector(settings, storage),
        "indeed": IndeedConnector(settings, storage),
    }
    if import_csv:
        registry["csv_import"] = CSVImportConnector(settings, storage, file_path=import_csv)

    if "all" in selected:
        return list(registry.values())
    return [registry[name] for name in selected if name in registry]


def run_pipeline(
    *,
    storage: StorageBackend,
    settings: Settings,
    connectors_names: list[str] | None = None,
    import_csv: str | None = None,
    trigger_type: str = "scheduled",
    dry_run: bool = False,
    notify: bool = False,
    scheduled_for: datetime | None = None,
) -> PipelineReport:
    # STEP 1: Start scheduled job
    report = PipelineReport(
        pipeline_run_id=str(uuid4()),
        trigger_type=trigger_type,  # type: ignore[arg-type]
        scheduled_for=scheduled_for,
        started_at=datetime.now(timezone.utc),
    )

    # STEP 2: Load candidate profile & preferences
    profile = storage.load_profile()
    if not settings.relaxed_eligibility_mode:
        # Respect explicit env override only if explicitly set false, else keep profile preference
        pass

    # STEP 3: Execute all available source connectors (isolated failure handling!)
    selected = connectors_names or ["all"]
    connectors = build_connectors(selected, settings, storage, import_csv=import_csv)

    for connector in connectors:
        # STEPS 4-10 happen inside connector.run() with retry + dedup + reconciliation + scoring
        try:
            res = connector.run(profile, dry_run=dry_run)
        except Exception as exc:
            # Ultimate safety net — one connector crash never stops others
            from .models import ConnectorRunResult

            res = ConnectorRunResult(
                source_name=connector.source_name,
                status="failed",
                error_message=f"Unhandled connector error: {exc}",
                finished_at=datetime.now(timezone.utc),
            )

        report.connector_results.append(res)
        report.total_fetched += res.jobs_fetched
        report.total_valid += res.jobs_valid
        report.total_new += res.jobs_new
        report.total_updated += res.jobs_updated
        report.total_duplicates_merged += res.duplicates_merged
        report.total_conflicts_detected += res.conflicts_detected

        # STEP 13: Save per-source execution log
        if not dry_run:
            try:
                storage.record_source_run(
                    report.pipeline_run_id,
                    trigger_type,
                    res,
                    scheduled_for=scheduled_for,
                )
            except Exception as log_exc:
                print(f"[WARN] Could not persist source_run for {res.source_name}: {log_exc}", file=sys.stderr)

    # STEP 11: Compute summary stats from persisted jobs
    if not dry_run:
        all_jobs = storage.list_jobs(limit=300)
        now = datetime.now(timezone.utc)
        for job in all_jobs:
            posted_raw = job.get("posted_at")
            posted_dt = (
                datetime.fromisoformat(str(posted_raw).replace("Z", "+00:00"))
                if posted_raw
                else None
            )
            shared_raw = job.get("shared_at")
            shared_dt = (
                datetime.fromisoformat(str(shared_raw).replace("Z", "+00:00"))
                if shared_raw
                else None
            )
            fresh_cat, _, _ = categorize_freshness(posted_dt, shared_at=shared_dt, now=now)
            if fresh_cat in {"last_3h", "last_24h"}:
                report.fresh_24h_count += 1
            if job.get("is_recruiter_post"):
                report.recruiter_posts_count += 1
            if job.get("experience_min") is None and job.get("experience_max") is None:
                report.unspecified_experience_count += 1

        report.top_matches = sorted(
            all_jobs, key=lambda j: float(j.get("match_score") or 0), reverse=True
        )[:10]

    # STEP 12: Telegram notification (optional, free)
    report.finished_at = datetime.now(timezone.utc)
    if notify and not dry_run:
        token = settings.telegram_bot_token
        chat_id = profile.telegram_chat_id or settings.telegram_chat_id
        enabled = profile.telegram_enabled or bool(settings.telegram_configured)
        if token and chat_id and enabled:
            chunks = format_telegram_summary(report, dashboard_url=settings.app_url or None)
            ok, err = send_telegram_messages(token, chat_id, chunks, timeout=settings.request_timeout)
            report.telegram_status = "sent" if ok else f"failed: {err}"
            storage.record_notification(
                channel="telegram",
                notification_type="daily_summary",
                title=f"Daily Job Summary ({report.total_new} new, {report.fresh_24h_count} fresh)",
                body="\n\n".join(chunks),
                status="sent" if ok else "failed",
                payload={"pipeline_run_id": report.pipeline_run_id, "total_new": report.total_new},
                error_message=err,
            )
        else:
            report.telegram_status = "skipped (not configured)"

    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Run Personal AI Job Search pipeline")
    parser.add_argument("--storage", choices=["supabase", "sqlite"], default="supabase")
    parser.add_argument("--sqlite-path", default="pipeline/data/jobs.db")
    parser.add_argument("--connectors", nargs="+", default=["all"])
    parser.add_argument("--import-csv", default=None)
    parser.add_argument("--trigger", choices=["scheduled", "manual", "cli"], default="cli")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--notify", action="store_true")
    parser.add_argument("--json-out", default=None)
    args = parser.parse_args()

    settings = Settings()

    if args.storage == "supabase":
        if not settings.supabase_configured:
            print(
                "[ERROR] Supabase credentials missing (SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY, PIPELINE_OWNER_USER_ID).",
                file=sys.stderr,
            )
            return 2
        storage: StorageBackend = SupabaseStorage(settings)
    else:
        db_file = Path(args.sqlite_path)
        db_file.parent.mkdir(parents=True, exist_ok=True)
        storage = SQLiteStorage(db_file)

    report = run_pipeline(
        storage=storage,
        settings=settings,
        connectors_names=args.connectors,
        import_csv=args.import_csv,
        trigger_type=args.trigger,
        dry_run=args.dry_run,
        notify=args.notify,
    )

    print(f"=== Pipeline Run {report.pipeline_run_id} ({report.trigger_type}) ===")
    print(f"Fetched: {report.total_fetched} | Valid: {report.total_valid} | New: {report.total_new} | Updated: {report.total_updated}")
    print(f"Duplicates merged: {report.total_duplicates_merged} | Conflicts: {report.total_conflicts_detected}")
    print(f"Telegram: {report.telegram_status}")
    for c in report.connector_results:
        err = f" — {c.error_message}" if c.error_message else ""
        print(f"  [{c.status.upper():11}] {c.source_name}: fetched={c.jobs_fetched}, valid={c.jobs_valid}, new={c.jobs_new}{err}")

    if args.json_out:
        Path(args.json_out).write_text(report.model_dump_json(indent=2), encoding="utf-8")

    # STEP 14: Succeed even if individual connectors were unavailable/failed
    # Only exit non-zero if storage failed outright (handled by exception above).
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
