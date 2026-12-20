-- =============================================================================
-- Optional seed script for initial company watchlist (VERIFIED real public ATS boards)
-- Replace <YOUR_USER_UUID> with your auth.users id after registering.
-- NOTE: This script does NOT insert any fake/demo jobs.
-- =============================================================================

/*
insert into public.company_watchlist (owner_id, company_name, career_url, ats_type, ats_identifier, location_hints, active)
values
  ('<YOUR_USER_UUID>', 'Razorpay', 'https://boards.greenhouse.io/razorpaysoftwareprivatelimited', 'greenhouse', 'razorpaysoftwareprivatelimited', array['Bengaluru', 'Remote', 'India'], true),
  ('<YOUR_USER_UUID>', 'Paytm', 'https://jobs.lever.co/paytm', 'lever', 'paytm', array['Noida', 'Bengaluru', 'Mumbai', 'India'], true),
  ('<YOUR_USER_UUID>', 'Stripe', 'https://boards.greenhouse.io/stripe', 'greenhouse', 'stripe', array['Bengaluru', 'Remote', 'India'], true),
  ('<YOUR_USER_UUID>', 'Databricks', 'https://boards.greenhouse.io/databricks', 'greenhouse', 'databricks', array['Bengaluru', 'Remote', 'India'], true),
  ('<YOUR_USER_UUID>', 'Coinbase', 'https://boards.greenhouse.io/coinbase', 'greenhouse', 'coinbase', array['Remote', 'India'], true)
on conflict (owner_id, company_name) do nothing;
*/
