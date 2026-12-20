# JobPilot — Personal AI Job Search & Application Assistant

A personal, cloud-automated job discovery, deduplication, flexible experience matching, and approval-based application management platform built entirely on **100% free tiers and open-source technologies**.

- **Frontend:** Next.js 15 (App Router) + TypeScript + Tailwind CSS (Vercel Hobby)
- **Database & Auth:** Supabase PostgreSQL + Row Level Security + Private Storage (Supabase Free)
- **Automation Pipeline:** Python 3.12+ modular connectors + matching engine (GitHub Actions Free, daily at **08:00 Asia/Kolkata**)
- **Notifications:** Telegram Bot API (Free, optional)

---

## Key Features

1. **Dynamic Experience Matching (`RELAXED_ELIGIBILITY_MODE = TRUE`)**
   - Experience is calculated dynamically from `employment_start_date` (`2025-06-16`, Infosys — System Engineer). Never hardcoded.
   - Missing experience is scored neutrally and marked **Not specified**.
   - Slightly or significantly higher requirements are **retained with clear warnings** rather than discarded.
   - Conflicting requirements across AmbitionBox, Naukri, and official employer pages are **preserved separately** as `job_source_observations`, reconciled (preferring official employer listings), and flagged clearly.

2. **Explainable 0–100 Advisory Scoring Engine**
   - Configurable weights (defaults: Technical skills 35, Role 20, Experience 15, Location 10, Salary 10, Freshness 10).
   - Undisclosed salary receives neutral treatment; excluded cities (Chennai, Coimbatore, Thiruvananthapuram, Kerala, Tamil Nadu, Kolkata) are warned instead of silently dropped.

3. **Fresh Job Monitoring (`Just Posted`)**
   - Strictly separates `posted_at` (original posting date), `shared_at` (recruiter share date), `updated_by_employer_at`, and `discovered_at` (first seen by crawler).
   - Categories: Last 3 hours, Last 24 hours, Last 3 days, Last 7 days, Older, Date Unavailable.

4. **Compliant Modular Source Connectors**
   - `company_careers`: Live official public ATS APIs (**Greenhouse, Lever, Ashby, SmartRecruiters**), RSS, and JSON-LD. Verified live boards: Razorpay, Paytm, Stripe, Databricks, Coinbase.
   - `naukri`: Permitted **IMAP email job-alert ingestion** (Gmail App Password). Never stores Naukri passwords.
   - `ambitionbox`: Polite public listing fetcher that preserves exact Naukri links when present; honestly reports `unavailable` when bot-protected (CSV import fallback included).
   - `linkedin_public`: Permitted public RSS feeds + compliant recruiter-post quick-paste parser. Never automates logged-in scraping.
   - `indeed`: Permitted RSS feed connector + CSV fallback.
   - `csv_import`: Upload CSV/JSON exports from any job board.

5. **Approval-Based Application Workflow**
   - Statuses: New, Shortlisted, Saved, Ready to Apply, Approval Pending, Approved, Applied, Interview, Rejected, Offer, Withdrawn.
   - Grounded cover letter generator using **only real profile facts**.
   - Explicit user approval checkbox & server-enforced guard before transitioning to `Approved` or `Applied`.
   - Full `application_history` audit trail and duplicate application guard.

6. **Zero Fake Data**
   - When Supabase is not connected, the UI displays an honest **Setup Required** screen rather than sample/demo jobs.
   - Disconnected/blocked connectors report `unavailable` with exact instructions.

---

## Repository Structure

```text
.
├── .github/workflows/
│   ├── daily-job-pipeline.yml     # Scheduled daily 08:00 IST cloud pipeline
│   └── ci.yml                     # Python pytest + Next.js typecheck & build
├── pipeline/
│   ├── config.py                  # Settings, defaults, verified ATS boards
│   ├── models.py                  # Pydantic data models
│   ├── extractors.py              # Skills, experience, salary, date, URL, location parsers
│   ├── experience.py              # Dynamic experience & conflict reconciliation
│   ├── freshness.py               # Strict posting-date freshness categories
│   ├── scoring.py                 # Explainable 0–100 scoring engine
│   ├── dedup.py                   # Multi-source duplicate detection
│   ├── notifier.py                # Telegram Bot API formatter & sender
│   ├── storage.py                 # SupabaseStorage (REST) + SQLiteStorage (tests)
│   ├── run_pipeline.py            # 14-step CLI orchestrator
│   ├── requirements.txt
│   ├── connectors/
│   │   ├── base.py
│   │   ├── company_careers.py     # Greenhouse, Lever, Ashby, SmartRecruiters, RSS, JSON-LD
│   │   ├── ambitionbox.py         # Public listing parser (preserves Naukri links)
│   │   ├── naukri_alerts.py       # IMAP job-alert ingestion
│   │   ├── linkedin_public.py     # Public RSS + recruiter post text parser
│   │   ├── indeed.py              # Public RSS feed connector
│   │   └── csv_import.py          # CSV/JSON importer
│   └── tests/test_pipeline.py     # 12 unit & integration tests
├── supabase/
│   ├── migrations/0001_initial_schema.sql  # All 14 tables, indexes, RLS, storage bucket
│   └── seed.sql                            # Optional verified ATS watchlist seed
├── src/
│   ├── app/                       # Next.js App Router pages & protected API routes
│   ├── components/                # DashboardClient, JobCard, Modals, Profile, Settings, Logs
│   └── lib/                       # Supabase SSR helpers, types, utils, Zod validation
├── .env.example
├── DEPLOYMENT.md                  # Step-by-step free cloud deployment guide
├── SECURITY.md                    # Auth, RLS, secrets, and compliance docs
└── FREE_TIER_LIMITS.md            # Free-tier quotas & fallback options
```

---

## Local Development

```bash
# 1. Python pipeline & tests
python3 -m venv .venv
.venv/bin/pip install -r pipeline/requirements.txt
.venv/bin/python -m pytest -v pipeline/tests/test_pipeline.py

# 2. Live dry-run against local SQLite (no Supabase needed)
.venv/bin/python -m pipeline.run_pipeline --storage sqlite --sqlite-path pipeline/data/jobs.db --connectors company_careers

# 3. Next.js web dashboard
cp .env.example .env.local
# Fill NEXT_PUBLIC_SUPABASE_URL and NEXT_PUBLIC_SUPABASE_ANON_KEY
npm install
npm run dev
```

See [DEPLOYMENT.md](DEPLOYMENT.md) to deploy publicly on Vercel + Supabase + GitHub Actions for free.
