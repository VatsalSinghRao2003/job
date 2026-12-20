# Free Cloud Deployment Guide

Deploy JobPilot publicly with **₹0 / $0 cost** using Supabase Free, GitHub Free + Actions, Vercel Hobby, and optional Telegram Bot API.

> **Important:** Because cloud accounts require your own authentication and secret keys, you must complete the steps below using your own Supabase, GitHub, and Vercel accounts.

---

## Step 1: Supabase Database & Auth (Free Plan)

1. Create a free account & project at [supabase.com](https://supabase.com).
2. Open **SQL Editor → New Query**, paste the entire contents of `supabase/migrations/0001_initial_schema.sql`, and click **Run**.
   - This creates all 14 normalized tables, indexes, Row Level Security (RLS) policies, auto-profile trigger for Vatsal Singh Rao, and the private `resumes` storage bucket.
3. Go to **Project Settings → API** and copy:
   - `Project URL` → `NEXT_PUBLIC_SUPABASE_URL` / `SUPABASE_URL`
   - `anon public` key → `NEXT_PUBLIC_SUPABASE_ANON_KEY`
   - `service_role secret` key → `SUPABASE_SERVICE_ROLE_KEY` (**server & GitHub Actions only — never put in Vercel client vars or git!**)
4. (Optional) Disable public signups after you create your account: **Authentication → Providers → Email → Disable Sign Ups**.

---

## Step 2: Push Repository to GitHub (Free)

```bash
git add .
git commit -m "Initial commit: Personal AI Job Search & Application Assistant"
gh repo create jobpilot --private --source=. --push
# Or create a private repo on github.com and run:
# git remote add origin https://github.com/<you>/jobpilot.git && git push -u origin main
```

---

## Step 3: Deploy Frontend on Vercel (Hobby Plan — Free)

1. Import your GitHub repository at [vercel.com/new](https://vercel.com/new).
2. Add Environment Variables:
   - `NEXT_PUBLIC_SUPABASE_URL`
   - `NEXT_PUBLIC_SUPABASE_ANON_KEY`
   - `NEXT_PUBLIC_APP_URL` (set after first deploy, e.g. `https://jobpilot.vercel.app`)
   - *(Optional, for "Run Job Search Now" button)*:
     - `GITHUB_OWNER`
     - `GITHUB_REPO`
     - `GITHUB_WORKFLOW_FILE` = `daily-job-pipeline.yml`
     - `GITHUB_WORKFLOW_REF` = `main`
     - `GITHUB_ACTIONS_TOKEN` (fine-grained GitHub PAT with `actions: write` scope on this repo only)
   - *(Optional, for Telegram test button)*:
     - `TELEGRAM_BOT_TOKEN`
     - `TELEGRAM_CHAT_ID`
3. Click **Deploy**.
4. Open your public Vercel URL, go to `/signup`, and register your account.
5. In Supabase → **Authentication → Users**, copy your User UUID → this is `PIPELINE_OWNER_USER_ID`.
6. Update Supabase → **Authentication → URL Configuration**:
   - **Site URL:** `https://<your-app>.vercel.app`
   - **Redirect URLs:** `https://<your-app>.vercel.app/auth/callback`
7. Log in to your deployed app, open **Company Watchlist**, and click **Add 5 Verified ATS Boards** (Razorpay, Paytm, Stripe, Databricks, Coinbase).

---

## Step 4: Configure GitHub Actions Daily Pipeline (Free)

In your GitHub repo → **Settings → Secrets and variables → Actions → New repository secret**, add:

| Secret | Required? | Purpose |
|---|---|---|
| `SUPABASE_URL` | **Yes** | Supabase Project URL |
| `SUPABASE_SERVICE_ROLE_KEY` | **Yes** | Service-role key for pipeline writes (scoped to your user UUID) |
| `PIPELINE_OWNER_USER_ID` | **Yes** | Your Supabase Auth user UUID |
| `NEXT_PUBLIC_APP_URL` | Optional | Dashboard link included in Telegram summary |
| `TELEGRAM_BOT_TOKEN` | Optional | From `@BotFather` |
| `TELEGRAM_CHAT_ID` | Optional | From `@userinfobot` or `getUpdates` |
| `ALERT_IMAP_HOST` | Optional | `imap.gmail.com` for Naukri email alerts |
| `ALERT_IMAP_PORT` | Optional | `993` |
| `ALERT_IMAP_USER` | Optional | Gmail address receiving forwarded Naukri alerts |
| `ALERT_IMAP_PASSWORD` | Optional | **16-char Gmail App Password** (NOT main password) |
| `LINKEDIN_PUBLIC_RSS_FEEDS` | Optional | Comma-separated public RSS feed URLs |
| `INDEED_PUBLIC_RSS_FEEDS` | Optional | Comma-separated permitted Indeed RSS feed URLs |

### Verify the pipeline immediately
1. Go to GitHub → **Actions → Daily Job Discovery Pipeline → Run workflow**.
2. Wait ~1–2 minutes for completion.
3. Open your deployed dashboard → **Automation Logs** and **All Jobs** to confirm live jobs persisted in Supabase.

---

## Optional Integrations Requiring Your Action

1. **Telegram Bot (2 min):** Message `@BotFather` → `/newbot` → copy token. Send any message to your bot, visit `https://api.telegram.org/bot<TOKEN>/getUpdates` to copy your `chat.id`.
2. **Naukri Job Alert Emails (5 min):** Set up official Naukri job alerts to your Gmail, enable 2FA on Gmail, create an **App Password**, and store it in GitHub Secrets (`ALERT_IMAP_USER`, `ALERT_IMAP_PASSWORD`). Never store your Naukri password anywhere.
3. **AmbitionBox / Indeed:** Because these sites apply bot protection to automated HTTP requests, use **Search Settings → Import CSV / JSON** or permitted RSS feeds (`INDEED_PUBLIC_RSS_FEEDS`).
4. **LinkedIn Hiring Posts:** Automated logged-in scraping is intentionally disabled. Use **Recruiter Posts → Quick-Paste** or add permitted public RSS feeds (`LINKEDIN_PUBLIC_RSS_FEEDS`).

---

## Environment Variable Checklist

- [ ] `NEXT_PUBLIC_SUPABASE_URL` (Vercel)
- [ ] `NEXT_PUBLIC_SUPABASE_ANON_KEY` (Vercel)
- [ ] `SUPABASE_URL` (GitHub Actions)
- [ ] `SUPABASE_SERVICE_ROLE_KEY` (GitHub Actions ONLY)
- [ ] `PIPELINE_OWNER_USER_ID` (GitHub Actions)
- [ ] `GITHUB_OWNER`, `GITHUB_REPO`, `GITHUB_ACTIONS_TOKEN` (Vercel, optional for Run Now button)
- [ ] `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` (GitHub Actions + Vercel, optional)
- [ ] `ALERT_IMAP_*` (GitHub Actions, optional for Naukri alerts)
