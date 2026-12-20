-- =============================================================================
-- Personal AI Job Search & Application Assistant
-- Migration 0001: Initial normalized schema + indexes + RLS policies
-- Target: Supabase PostgreSQL (Free Tier)
-- =============================================================================

create extension if not exists "pgcrypto";

-- Helper trigger to keep updated_at current
create or replace function public.set_updated_at()
returns trigger
language plpgsql
as $$
begin
  new.updated_at = now();
  return new;
end;
$$;

-- =============================================================================
-- 1. profiles
-- =============================================================================
create table if not exists public.profiles (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null unique references auth.users(id) on delete cascade,
  full_name text not null default '',
  email text,
  phone text,
  current_employer text,
  current_designation text,
  employment_start_date date,
  notice_period text,
  education_degree text,
  education_college text,
  education_university text,
  graduation_date text,
  cgpa numeric(4,2),
  resume_url text,
  resume_storage_path text,
  resume_filename text,
  linkedin_url text,
  github_url text,
  portfolio_url text,
  bio text,
  telegram_chat_id text,
  telegram_enabled boolean not null default false,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create trigger trg_profiles_updated_at
  before update on public.profiles
  for each row execute function public.set_updated_at();

-- =============================================================================
-- 2. candidate_skills
-- =============================================================================
create table if not exists public.candidate_skills (
  id uuid primary key default gen_random_uuid(),
  owner_id uuid not null references auth.users(id) on delete cascade,
  profile_id uuid not null references public.profiles(id) on delete cascade,
  name text not null,
  name_normalized text generated always as (lower(trim(name))) stored,
  category text not null default 'primary' check (category in ('primary', 'secondary', 'other')),
  proficiency text,
  created_at timestamptz not null default now(),
  unique (profile_id, name_normalized)
);

create index if not exists idx_candidate_skills_owner on public.candidate_skills(owner_id);

-- =============================================================================
-- 3. candidate_preferences
-- =============================================================================
create table if not exists public.candidate_preferences (
  id uuid primary key default gen_random_uuid(),
  owner_id uuid not null references auth.users(id) on delete cascade,
  profile_id uuid not null unique references public.profiles(id) on delete cascade,
  target_designations text[] not null default array[]::text[],
  priority_locations text[] not null default array[]::text[],
  secondary_locations text[] not null default array[]::text[],
  excluded_locations text[] not null default array[]::text[],
  min_salary_lpa numeric(6,2),
  target_salary_lpa numeric(6,2),
  relaxed_eligibility_mode boolean not null default true,
  score_weights jsonb not null default '{"skills": 35, "role": 20, "experience": 15, "location": 10, "salary": 10, "freshness": 10}'::jsonb,
  search_keywords text[] not null default array[]::text[],
  recruiter_search_phrases text[] not null default array[]::text[],
  updated_at timestamptz not null default now()
);

create trigger trg_candidate_preferences_updated_at
  before update on public.candidate_preferences
  for each row execute function public.set_updated_at();

-- =============================================================================
-- 4. jobs (Consolidated canonical vacancies)
-- =============================================================================
create table if not exists public.jobs (
  id uuid primary key default gen_random_uuid(),
  owner_id uuid not null references auth.users(id) on delete cascade,
  title text not null,
  title_normalized text not null,
  company text not null,
  company_normalized text not null,
  location text,
  location_normalized text,
  is_remote boolean not null default false,
  is_relocation_required boolean not null default false,
  is_excluded_location boolean not null default false,
  description text,
  skills text[] not null default array[]::text[],
  salary_min numeric(10,2),
  salary_max numeric(10,2),
  salary_text text,
  experience_min numeric(5,2),
  experience_max numeric(5,2),
  experience_text text,
  experience_category text not null default 'not_specified' check (
    experience_category in (
      'exact_match',
      'good_match',
      'slightly_higher',
      'significantly_higher',
      'not_specified',
      'entry_level_fresher'
    )
  ),
  has_experience_conflict boolean not null default false,
  has_salary_conflict boolean not null default false,
  official_source_present boolean not null default false,
  posted_at timestamptz,
  updated_by_employer_at timestamptz,
  shared_at timestamptz,
  discovered_at timestamptz not null default now(),
  job_url text not null,
  application_url text,
  canonical_external_id text,
  status text not null default 'New' check (
    status in (
      'New', 'Shortlisted', 'Saved', 'Ready to Apply',
      'Approval Pending', 'Approved', 'Applied',
      'Interview', 'Rejected', 'Offer', 'Withdrawn'
    )
  ),
  match_score numeric(5,2) not null default 0,
  source text not null,
  is_recruiter_post boolean not null default false,
  recruiter_name text,
  content_hash text not null,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (owner_id, content_hash)
);

create index if not exists idx_jobs_owner_posted on public.jobs(owner_id, posted_at desc nulls last);
create index if not exists idx_jobs_owner_discovered on public.jobs(owner_id, discovered_at desc);
create index if not exists idx_jobs_owner_match_score on public.jobs(owner_id, match_score desc);
create index if not exists idx_jobs_owner_company_norm on public.jobs(owner_id, company_normalized);
create index if not exists idx_jobs_owner_status on public.jobs(owner_id, status);
create index if not exists idx_jobs_owner_recruiter on public.jobs(owner_id, is_recruiter_post);
create index if not exists idx_jobs_owner_ext_id on public.jobs(owner_id, canonical_external_id) where canonical_external_id is not null;

create trigger trg_jobs_updated_at
  before update on public.jobs
  for each row execute function public.set_updated_at();

-- =============================================================================
-- 5. job_sources (Unique source references linked to each consolidated job)
-- =============================================================================
create table if not exists public.job_sources (
  id uuid primary key default gen_random_uuid(),
  owner_id uuid not null references auth.users(id) on delete cascade,
  job_id uuid not null references public.jobs(id) on delete cascade,
  source_name text not null,
  source_url text not null,
  application_url text,
  external_job_id text,
  is_official boolean not null default false,
  first_seen_at timestamptz not null default now(),
  last_seen_at timestamptz not null default now(),
  unique (owner_id, job_id, source_name, source_url)
);

create index if not exists idx_job_sources_job on public.job_sources(job_id);
create index if not exists idx_job_sources_external on public.job_sources(owner_id, external_job_id) where external_job_id is not null;

-- =============================================================================
-- 6. job_source_observations (Retains source-specific conflicts faithfully)
-- =============================================================================
create table if not exists public.job_source_observations (
  id uuid primary key default gen_random_uuid(),
  owner_id uuid not null references auth.users(id) on delete cascade,
  job_id uuid not null references public.jobs(id) on delete cascade,
  source_name text not null,
  source_url text not null,
  application_url text,
  title text not null,
  company text not null,
  location text,
  experience_min numeric(5,2),
  experience_max numeric(5,2),
  experience_text text,
  salary_min numeric(10,2),
  salary_max numeric(10,2),
  salary_text text,
  description text,
  skills text[] not null default array[]::text[],
  posted_at timestamptz,
  updated_by_employer_at timestamptz,
  shared_at timestamptz,
  recruiter_name text,
  is_official boolean not null default false,
  raw_payload jsonb not null default '{}'::jsonb,
  content_hash text not null,
  observed_at timestamptz not null default now(),
  unique (owner_id, job_id, source_name, content_hash)
);

create index if not exists idx_observations_job on public.job_source_observations(job_id);
create index if not exists idx_observations_owner_source on public.job_source_observations(owner_id, source_name);

-- =============================================================================
-- 7. job_skills
-- =============================================================================
create table if not exists public.job_skills (
  id uuid primary key default gen_random_uuid(),
  owner_id uuid not null references auth.users(id) on delete cascade,
  job_id uuid not null references public.jobs(id) on delete cascade,
  skill_name text not null,
  skill_normalized text not null,
  is_matched boolean not null default false,
  is_primary_match boolean not null default false,
  unique (job_id, skill_normalized)
);

create index if not exists idx_job_skills_owner_norm on public.job_skills(owner_id, skill_normalized);

-- =============================================================================
-- 8. job_matches (Explainable score breakdowns)
-- =============================================================================
create table if not exists public.job_matches (
  id uuid primary key default gen_random_uuid(),
  owner_id uuid not null references auth.users(id) on delete cascade,
  job_id uuid not null references public.jobs(id) on delete cascade,
  profile_id uuid not null references public.profiles(id) on delete cascade,
  total_score numeric(5,2) not null default 0,
  skills_score numeric(5,2) not null default 0,
  role_score numeric(5,2) not null default 0,
  experience_score numeric(5,2) not null default 0,
  location_score numeric(5,2) not null default 0,
  salary_score numeric(5,2) not null default 0,
  freshness_score numeric(5,2) not null default 0,
  confidence text not null default 'medium' check (confidence in ('high', 'medium', 'low')),
  candidate_experience_years numeric(5,2),
  experience_category text not null default 'not_specified',
  experience_diff_text text,
  matching_skills text[] not null default array[]::text[],
  missing_skills text[] not null default array[]::text[],
  location_match_type text,
  salary_match_type text,
  recommendation_reasons text[] not null default array[]::text[],
  warnings text[] not null default array[]::text[],
  explanation jsonb not null default '{}'::jsonb,
  scored_at timestamptz not null default now(),
  unique (job_id, profile_id)
);

create index if not exists idx_job_matches_owner_score on public.job_matches(owner_id, total_score desc);

-- =============================================================================
-- 9. saved_jobs
-- =============================================================================
create table if not exists public.saved_jobs (
  id uuid primary key default gen_random_uuid(),
  owner_id uuid not null references auth.users(id) on delete cascade,
  job_id uuid not null references public.jobs(id) on delete cascade,
  note text,
  saved_at timestamptz not null default now(),
  unique (owner_id, job_id)
);

-- =============================================================================
-- 10. applications (Approval-based tracking)
-- =============================================================================
create table if not exists public.applications (
  id uuid primary key default gen_random_uuid(),
  owner_id uuid not null references auth.users(id) on delete cascade,
  job_id uuid not null references public.jobs(id) on delete cascade,
  status text not null default 'New' check (
    status in (
      'New', 'Shortlisted', 'Saved', 'Ready to Apply',
      'Approval Pending', 'Approved', 'Applied',
      'Interview', 'Rejected', 'Offer', 'Withdrawn'
    )
  ),
  resume_used text,
  cover_letter text,
  application_notes text,
  candidate_snapshot jsonb not null default '{}'::jsonb,
  approved_at timestamptz,
  approved_by uuid references auth.users(id) on delete set null,
  applied_at timestamptz,
  interview_date timestamptz,
  rejection_reason text,
  external_confirmation_ref text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (owner_id, job_id)
);

create index if not exists idx_applications_owner_status on public.applications(owner_id, status);

create trigger trg_applications_updated_at
  before update on public.applications
  for each row execute function public.set_updated_at();

-- =============================================================================
-- 11. application_history (Audit log for status transitions)
-- =============================================================================
create table if not exists public.application_history (
  id uuid primary key default gen_random_uuid(),
  owner_id uuid not null references auth.users(id) on delete cascade,
  application_id uuid not null references public.applications(id) on delete cascade,
  from_status text,
  to_status text not null,
  note text,
  changed_by uuid references auth.users(id) on delete set null,
  changed_at timestamptz not null default now()
);

create index if not exists idx_app_history_application on public.application_history(application_id, changed_at desc);

-- =============================================================================
-- 12. source_runs (Connector & pipeline execution logs)
-- =============================================================================
create table if not exists public.source_runs (
  id uuid primary key default gen_random_uuid(),
  owner_id uuid not null references auth.users(id) on delete cascade,
  pipeline_run_id uuid not null,
  source_name text not null,
  trigger_type text not null default 'scheduled' check (trigger_type in ('scheduled', 'manual', 'cli')),
  status text not null check (status in ('running', 'success', 'partial', 'failed', 'unavailable', 'skipped')),
  jobs_fetched integer not null default 0,
  jobs_normalized integer not null default 0,
  jobs_valid integer not null default 0,
  jobs_new integer not null default 0,
  jobs_updated integer not null default 0,
  duplicates_merged integer not null default 0,
  conflicts_detected integer not null default 0,
  error_message text,
  metadata jsonb not null default '{}'::jsonb,
  scheduled_for timestamptz,
  started_at timestamptz not null default now(),
  finished_at timestamptz
);

create index if not exists idx_source_runs_owner_started on public.source_runs(owner_id, started_at desc);
create index if not exists idx_source_runs_pipeline on public.source_runs(pipeline_run_id);

-- =============================================================================
-- 13. notifications
-- =============================================================================
create table if not exists public.notifications (
  id uuid primary key default gen_random_uuid(),
  owner_id uuid not null references auth.users(id) on delete cascade,
  channel text not null default 'telegram' check (channel in ('telegram', 'in_app')),
  notification_type text not null default 'daily_summary',
  title text not null,
  body text not null,
  payload jsonb not null default '{}'::jsonb,
  status text not null default 'pending' check (status in ('pending', 'sent', 'failed', 'skipped')),
  error_message text,
  sent_at timestamptz,
  created_at timestamptz not null default now()
);

create index if not exists idx_notifications_owner_created on public.notifications(owner_id, created_at desc);

-- =============================================================================
-- 14. company_watchlist
-- =============================================================================
create table if not exists public.company_watchlist (
  id uuid primary key default gen_random_uuid(),
  owner_id uuid not null references auth.users(id) on delete cascade,
  company_name text not null,
  career_url text not null,
  ats_type text not null default 'manual' check (
    ats_type in ('greenhouse', 'lever', 'ashby', 'smartrecruiters', 'rss', 'custom_html', 'manual')
  ),
  ats_identifier text,
  location_hints text[] not null default array[]::text[],
  active boolean not null default true,
  last_checked_at timestamptz,
  last_status text,
  last_error text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (owner_id, company_name)
);

create trigger trg_company_watchlist_updated_at
  before update on public.company_watchlist
  for each row execute function public.set_updated_at();

-- =============================================================================
-- Row Level Security (RLS) — Personal private data protected per user
-- =============================================================================
alter table public.profiles enable row level security;
alter table public.candidate_skills enable row level security;
alter table public.candidate_preferences enable row level security;
alter table public.jobs enable row level security;
alter table public.job_sources enable row level security;
alter table public.job_source_observations enable row level security;
alter table public.job_skills enable row level security;
alter table public.job_matches enable row level security;
alter table public.saved_jobs enable row level security;
alter table public.applications enable row level security;
alter table public.application_history enable row level security;
alter table public.source_runs enable row level security;
alter table public.notifications enable row level security;
alter table public.company_watchlist enable row level security;

-- profiles policies
create policy "profiles_select_own" on public.profiles for select using (auth.uid() = user_id);
create policy "profiles_insert_own" on public.profiles for insert with check (auth.uid() = user_id);
create policy "profiles_update_own" on public.profiles for update using (auth.uid() = user_id) with check (auth.uid() = user_id);
create policy "profiles_delete_own" on public.profiles for delete using (auth.uid() = user_id);

-- Macro-style explicit owner_id policies for all other tables
do $$
declare
  tbl text;
begin
  foreach tbl in array array[
    'candidate_skills',
    'candidate_preferences',
    'jobs',
    'job_sources',
    'job_source_observations',
    'job_skills',
    'job_matches',
    'saved_jobs',
    'applications',
    'application_history',
    'source_runs',
    'notifications',
    'company_watchlist'
  ]
  loop
    execute format('create policy "%s_select_own" on public.%I for select using (auth.uid() = owner_id)', tbl, tbl);
    execute format('create policy "%s_insert_own" on public.%I for insert with check (auth.uid() = owner_id)', tbl, tbl);
    execute format('create policy "%s_update_own" on public.%I for update using (auth.uid() = owner_id) with check (auth.uid() = owner_id)', tbl, tbl);
    execute format('create policy "%s_delete_own" on public.%I for delete using (auth.uid() = owner_id)', tbl, tbl);
  end loop;
end $$;

-- =============================================================================
-- Auto-bootstrap profile & preferences on signup
-- =============================================================================
create or replace function public.handle_new_user()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
declare
  v_profile_id uuid;
begin
  insert into public.profiles (
    user_id,
    full_name,
    email,
    current_employer,
    current_designation,
    employment_start_date,
    education_degree,
    education_college,
    education_university,
    graduation_date,
    cgpa
  ) values (
    new.id,
    coalesce(nullif(new.raw_user_meta_data ->> 'full_name', ''), 'Vatsal Singh Rao'),
    new.email,
    'Infosys',
    'System Engineer',
    '2025-06-16',
    'B.Tech Information Technology',
    'SKIT Jaipur',
    'Rajasthan Technical University',
    'May 2025',
    8.70
  )
  on conflict (user_id) do nothing
  returning id into v_profile_id;

  if v_profile_id is not null then
    insert into public.candidate_preferences (
      owner_id,
      profile_id,
      target_designations,
      priority_locations,
      secondary_locations,
      excluded_locations,
      min_salary_lpa,
      target_salary_lpa,
      relaxed_eligibility_mode,
      search_keywords,
      recruiter_search_phrases
    ) values (
      new.id,
      v_profile_id,
      array[
        'Java Developer', 'Java Backend Developer', 'Backend Software Engineer',
        'Software Engineer I', 'SDE 1', 'Associate Software Engineer',
        'Spring Boot Developer', 'Java Microservices Developer',
        'Full Stack Developer (Java + React)', 'Application Developer',
        'Software Development Engineer', 'Software Engineer', 'Programmer Analyst'
      ],
      array['Jaipur', 'Ahmedabad', 'Remote'],
      array['Bengaluru', 'Pune', 'Hyderabad', 'Gurgaon', 'Noida', 'Mumbai'],
      array['Chennai', 'Coimbatore', 'Thiruvananthapuram', 'Trivandrum', 'Kerala', 'Tamil Nadu', 'Kolkata'],
      10,
      15,
      true,
      array['Java', 'Spring Boot', 'Microservices', 'Backend', 'REST API', 'Hibernate', 'React'],
      array[
        'We''re hiring Java Developer', 'Java Developer hiring', 'Spring Boot Developer',
        'Backend Engineer', 'Java Microservices', 'Software Engineer',
        'Immediate joiners', 'Hiring 1-3 years experience', 'SDE 1 hiring'
      ]
    ) on conflict (profile_id) do nothing;

    insert into public.candidate_skills (owner_id, profile_id, name, category)
    select new.id, v_profile_id, s.name, s.category
    from (values
      ('Java', 'primary'),
      ('Core Java', 'primary'),
      ('Spring Boot', 'primary'),
      ('Spring Cloud', 'primary'),
      ('REST APIs', 'primary'),
      ('Microservices', 'primary'),
      ('MySQL', 'primary'),
      ('Hibernate', 'primary'),
      ('SQL', 'primary'),
      ('React', 'secondary'),
      ('JavaScript', 'secondary'),
      ('Python', 'secondary'),
      ('Git', 'secondary'),
      ('Spring AI', 'secondary')
    ) as s(name, category)
    on conflict (profile_id, name_normalized) do nothing;
  end if;

  return new;
end;
$$;

drop trigger if exists on_auth_user_created on auth.users;
create trigger on_auth_user_created
  after insert on auth.users
  for each row execute function public.handle_new_user();

-- =============================================================================
-- Storage bucket for resumes (private, owner-scoped)
-- =============================================================================
insert into storage.buckets (id, name, public)
values ('resumes', 'resumes', false)
on conflict (id) do nothing;

create policy "resumes_select_own" on storage.objects
  for select using (bucket_id = 'resumes' and auth.uid()::text = (storage.foldername(name))[1]);

create policy "resumes_insert_own" on storage.objects
  for insert with check (bucket_id = 'resumes' and auth.uid()::text = (storage.foldername(name))[1]);

create policy "resumes_update_own" on storage.objects
  for update using (bucket_id = 'resumes' and auth.uid()::text = (storage.foldername(name))[1]);

create policy "resumes_delete_own" on storage.objects
  for delete using (bucket_id = 'resumes' and auth.uid()::text = (storage.foldername(name))[1]);
