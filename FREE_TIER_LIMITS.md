# Free-Tier Limits & Fallback Strategy

| Service | Free Plan Allowance | Expected Usage (1 User, Daily Pipeline) | Fallback if Limit Changes |
|---|---|---|---|
| **Vercel Hobby** | 100 GB bandwidth/mo, serverless functions (10s timeout), unlimited deploys | < 1 GB/mo, tiny personal traffic | Cloudflare Pages or Netlify Free |
| **Supabase Free** | 500 MB PostgreSQL DB, 1 GB file storage, 50,000 MAU auth, 5 GB egress/mo. *Note: Free projects pause after 7 days of zero activity.* | Daily pipeline keeps DB active automatically (< 50 MB for thousands of jobs) | Neon Free Postgres + Clerk/Auth.js, or Turso/SQLite backup |
| **GitHub Actions Free** | 2,000 min/mo (private repo) or unlimited (public repo) | ~2 min/day = ~60 min/mo (3% of private quota) | cron-job.org + Cloudflare Worker or GitLab CI Free (400 min/mo) |
| **GitHub Free** | Unlimited private/public repos | 1 lightweight repo | GitLab Free / Codeberg |
| **Telegram Bot API** | Free, up to ~30 msg/sec, 4,096 chars/msg | 1–3 summary messages/day | Discord Webhook (free) or Gotify / ntfy.sh (free) |
| **Gmail IMAP (App Password)** | Free personal Gmail IMAP | 1 read-only check/day over last 7 days | Dedicated alert inbox or CSV import |

## Important Operational Notes
- **Supabase inactivity pause:** Because the daily GitHub Actions workflow reads `profiles` and writes `source_runs` every 24 hours, your free Supabase project stays continuously active without manual wake-ups.
- **GitHub Actions cron jitter:** Scheduled workflows (`30 2 * * *` UTC / 08:00 IST) may start 5–30 minutes after the nominal minute under high GitHub load. The dashboard displays the **actual** `started_at` and `finished_at` IST timestamps recorded in `source_runs`.
- **Telegram message length:** `pipeline/notifier.py` automatically splits summaries exceeding 3,900 characters into multiple safe HTML messages.
