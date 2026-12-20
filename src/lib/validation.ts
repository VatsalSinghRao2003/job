import { z } from "zod";

export const httpUrlSchema = z
  .string()
  .url("Must be a valid URL")
  .refine((u) => u.startsWith("http://") || u.startsWith("https://"), {
    message: "Only http:// and https:// URLs are allowed",
  });

export const companyWatchlistSchema = z.object({
  company_name: z.string().trim().min(1).max(120),
  career_url: httpUrlSchema,
  ats_type: z.enum([
    "greenhouse",
    "lever",
    "ashby",
    "smartrecruiters",
    "rss",
    "custom_html",
    "manual",
  ]),
  ats_identifier: z.string().trim().max(120).optional().nullable(),
  location_hints: z.array(z.string().trim().min(1).max(60)).default([]),
  active: z.boolean().default(true),
});

export const jobImportItemSchema = z.object({
  title: z.string().trim().min(2).max(200),
  company: z.string().trim().min(1).max(160),
  location: z.string().trim().max(200).optional().nullable(),
  description: z.string().trim().max(20000).optional().nullable(),
  skills: z.array(z.string().trim().min(1).max(60)).optional().default([]),
  salary_text: z.string().trim().max(120).optional().nullable(),
  experience_text: z.string().trim().max(120).optional().nullable(),
  posted_at: z.string().trim().max(80).optional().nullable(),
  shared_at: z.string().trim().max(80).optional().nullable(),
  job_url: httpUrlSchema,
  application_url: httpUrlSchema.optional().nullable(),
  external_job_id: z.string().trim().max(120).optional().nullable(),
  source_name: z.string().trim().max(80).optional().default("manual_import"),
  is_official: z.boolean().optional().default(false),
  is_recruiter_post: z.boolean().optional().default(false),
  recruiter_name: z.string().trim().max(120).optional().nullable(),
});

export const jobImportBatchSchema = z.object({
  jobs: z.array(jobImportItemSchema).min(1).max(200),
});

export const recruiterPostImportSchema = z.object({
  text: z.string().trim().min(15).max(8000),
  post_url: httpUrlSchema,
  poster_name: z.string().trim().max(120).optional().nullable(),
  company: z.string().trim().max(120).optional().nullable(),
  shared_at: z.string().trim().max(80).optional().nullable(),
});

export const applicationUpdateSchema = z.object({
  job_id: z.string().uuid(),
  status: z.enum([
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
  ]),
  explicit_approval: z.boolean().optional().default(false),
  resume_used: z.string().trim().max(255).optional().nullable(),
  cover_letter: z.string().trim().max(15000).optional().nullable(),
  application_notes: z.string().trim().max(5000).optional().nullable(),
  interview_date: z.string().trim().max(80).optional().nullable(),
  rejection_reason: z.string().trim().max(500).optional().nullable(),
  external_confirmation_ref: z.string().trim().max(200).optional().nullable(),
  note: z.string().trim().max(500).optional().nullable(),
});
