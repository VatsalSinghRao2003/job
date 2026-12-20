export type ApplicationStatus =
  | "New"
  | "Shortlisted"
  | "Saved"
  | "Ready to Apply"
  | "Approval Pending"
  | "Approved"
  | "Applied"
  | "Interview"
  | "Rejected"
  | "Offer"
  | "Withdrawn";

export const APPLICATION_STATUSES: ApplicationStatus[] = [
  "New",
  "Shortlisted",
  "Saved",
  "Ready to Apply",
  "Approval Pending",
  "Approved",
  "Applied",
  "Interview",
  "Rejected",
  "Offer",
  "Withdrawn",
];

export type ExperienceCategory =
  | "exact_match"
  | "good_match"
  | "slightly_higher"
  | "significantly_higher"
  | "not_specified"
  | "entry_level_fresher";

export type FreshnessCategory =
  | "last_3h"
  | "last_24h"
  | "last_3d"
  | "last_7d"
  | "older"
  | "unknown";

export interface ScoreWeights {
  skills: number;
  role: number;
  experience: number;
  location: number;
  salary: number;
  freshness: number;
}

export interface Profile {
  id: string;
  user_id: string;
  full_name: string;
  email: string | null;
  phone: string | null;
  current_employer: string | null;
  current_designation: string | null;
  employment_start_date: string | null;
  notice_period: string | null;
  education_degree: string | null;
  education_college: string | null;
  education_university: string | null;
  graduation_date: string | null;
  cgpa: number | null;
  resume_url: string | null;
  resume_storage_path: string | null;
  resume_filename: string | null;
  linkedin_url: string | null;
  github_url: string | null;
  portfolio_url: string | null;
  bio: string | null;
  telegram_chat_id: string | null;
  telegram_enabled: boolean;
}

export interface CandidateSkill {
  id: string;
  name: string;
  category: "primary" | "secondary" | "other";
  proficiency: string | null;
}

export interface CandidatePreferences {
  id: string;
  profile_id: string;
  target_designations: string[];
  priority_locations: string[];
  secondary_locations: string[];
  excluded_locations: string[];
  min_salary_lpa: number | null;
  target_salary_lpa: number | null;
  relaxed_eligibility_mode: boolean;
  score_weights: ScoreWeights;
  search_keywords: string[];
  recruiter_search_phrases: string[];
}

export interface JobSource {
  id: string;
  job_id: string;
  source_name: string;
  source_url: string;
  application_url: string | null;
  external_job_id: string | null;
  is_official: boolean;
  first_seen_at: string;
  last_seen_at: string;
}

export interface JobSourceObservation {
  id: string;
  job_id: string;
  source_name: string;
  source_url: string;
  application_url: string | null;
  title: string;
  company: string;
  location: string | null;
  experience_min: number | null;
  experience_max: number | null;
  experience_text: string | null;
  salary_min: number | null;
  salary_max: number | null;
  salary_text: string | null;
  posted_at: string | null;
  shared_at: string | null;
  recruiter_name: string | null;
  is_official: boolean;
  observed_at: string;
}

export interface JobMatch {
  total_score: number;
  skills_score: number;
  role_score: number;
  experience_score: number;
  location_score: number;
  salary_score: number;
  freshness_score: number;
  confidence: "high" | "medium" | "low";
  candidate_experience_years: number | null;
  experience_category: ExperienceCategory;
  experience_diff_text: string | null;
  matching_skills: string[];
  missing_skills: string[];
  location_match_type: string | null;
  salary_match_type: string | null;
  recommendation_reasons: string[];
  warnings: string[];
  explanation: Record<string, unknown>;
}

export interface Job {
  id: string;
  title: string;
  company: string;
  location: string | null;
  is_remote: boolean;
  is_relocation_required: boolean;
  is_excluded_location: boolean;
  description: string | null;
  skills: string[];
  salary_min: number | null;
  salary_max: number | null;
  salary_text: string | null;
  experience_min: number | null;
  experience_max: number | null;
  experience_text: string | null;
  experience_category: ExperienceCategory;
  has_experience_conflict: boolean;
  has_salary_conflict: boolean;
  official_source_present: boolean;
  posted_at: string | null;
  updated_by_employer_at: string | null;
  shared_at: string | null;
  discovered_at: string;
  job_url: string;
  application_url: string | null;
  status: ApplicationStatus;
  match_score: number;
  source: string;
  is_recruiter_post: boolean;
  recruiter_name: string | null;
  job_sources?: JobSource[];
  job_source_observations?: JobSourceObservation[];
  job_matches?: JobMatch[];
  saved_jobs?: { id: string; note: string | null }[];
}

export interface ApplicationRecord {
  id: string;
  job_id: string;
  status: ApplicationStatus;
  resume_used: string | null;
  cover_letter: string | null;
  application_notes: string | null;
  candidate_snapshot: Record<string, unknown>;
  approved_at: string | null;
  applied_at: string | null;
  interview_date: string | null;
  rejection_reason: string | null;
  external_confirmation_ref: string | null;
  created_at: string;
  updated_at: string;
  jobs?: Job;
}

export interface ApplicationHistoryItem {
  id: string;
  application_id: string;
  from_status: string | null;
  to_status: string;
  note: string | null;
  changed_at: string;
}

export interface SourceRun {
  id: string;
  pipeline_run_id: string;
  source_name: string;
  trigger_type: "scheduled" | "manual" | "cli";
  status: "running" | "success" | "partial" | "failed" | "unavailable" | "skipped";
  jobs_fetched: number;
  jobs_normalized: number;
  jobs_valid: number;
  jobs_new: number;
  jobs_updated: number;
  duplicates_merged: number;
  conflicts_detected: number;
  error_message: string | null;
  metadata: Record<string, unknown>;
  scheduled_for: string | null;
  started_at: string;
  finished_at: string | null;
}

export interface CompanyWatchlistItem {
  id: string;
  company_name: string;
  career_url: string;
  ats_type: "greenhouse" | "lever" | "ashby" | "smartrecruiters" | "rss" | "custom_html" | "manual";
  ats_identifier: string | null;
  location_hints: string[];
  active: boolean;
  last_checked_at: string | null;
  last_status: string | null;
  last_error: string | null;
}
