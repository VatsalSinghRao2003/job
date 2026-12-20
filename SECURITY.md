# Security & Compliance Documentation

## Authentication & Authorization
- All dashboard views and `/api/*` endpoints (except `/api/health`) require a valid Supabase Auth session checked server-side in both `src/middleware.ts` and individual route handlers.
- After creating your personal account, disable public signups in Supabase Authentication settings so the deployment remains strictly private.

## Database Row Level Security (RLS)
- RLS is enabled on **all 14 tables** (`profiles`, `candidate_skills`, `candidate_preferences`, `jobs`, `job_sources`, `job_source_observations`, `job_skills`, `job_matches`, `saved_jobs`, `applications`, `application_history`, `source_runs`, `notifications`, `company_watchlist`).
- Every policy enforces `auth.uid() = owner_id` (or `auth.uid() = user_id` on `profiles`).
- The private `resumes` storage bucket enforces `auth.uid()::text = (storage.foldername(name))[1]` so users can only access their own uploaded resumes.

## Secret Isolation
- `SUPABASE_SERVICE_ROLE_KEY`, `TELEGRAM_BOT_TOKEN`, `ALERT_IMAP_PASSWORD`, and `GITHUB_ACTIONS_TOKEN` are **never** prefixed with `NEXT_PUBLIC_` and **never** imported into client components.
- The service-role key is used solely inside the GitHub Actions Python pipeline and explicitly scopes every write to `PIPELINE_OWNER_USER_ID`.

## Application Approval Guard
- `/api/applications` rejects transitions to `Approved` without `explicit_approval: true`.
- Transitions to `Applied` are rejected unless the application already has `approved_at` recorded or `explicit_approval: true` is supplied.
- Every status transition appends an immutable row to `application_history`.

## Input Validation & HTTP Hardening
- All API payloads are validated with `zod`.
- External URLs are validated strictly to `http://` or `https://` (`javascript:` and `data:` schemes are rejected in both Python and TypeScript).
- Security headers (`X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy`, `Permissions-Policy`) are set in `next.config.ts`.
- `/api/pipeline/trigger` includes a 60-second per-user cooldown rate limit.

## Platform Compliance
- No Naukri, LinkedIn, Indeed, or AmbitionBox passwords are ever requested or stored.
- No CAPTCHAs, logins, rate limits, or anti-bot protections are bypassed.
- Blocked/unconfigured connectors cleanly report `unavailable`.
