"use client";

import {
  AlertTriangle,
  Bookmark,
  BookmarkCheck,
  Building2,
  Clock,
  ExternalLink,
  FileCheck2,
  MapPin,
  Sparkles,
  Star,
  Wallet,
} from "lucide-react";
import type { Job } from "@/lib/types";
import {
  experienceCategoryMeta,
  formatRelativeDate,
  formatSalary,
  getFreshnessCategory,
  safeExternalUrl,
} from "@/lib/utils";

interface JobCardProps {
  job: Job;
  isSaved: boolean;
  onView: (job: Job) => void;
  onToggleSave: (job: Job) => void;
  onShortlist: (job: Job) => void;
  onPrepareApplication: (job: Job) => void;
}

export function JobCard({
  job,
  isSaved,
  onView,
  onToggleSave,
  onShortlist,
  onPrepareApplication,
}: JobCardProps) {
  const freshness = getFreshnessCategory(job.posted_at, job.shared_at);
  const expMeta = experienceCategoryMeta(job.experience_category);
  const applyHref = safeExternalUrl(job.application_url || job.job_url);
  const sourceHref = safeExternalUrl(job.job_url);
  const sourcesList =
    job.job_sources && job.job_sources.length > 0
      ? Array.from(new Set(job.job_sources.map((s) => s.source_name)))
      : [job.source];

  const scoreTone =
    job.match_score >= 80
      ? "bg-emerald-50 text-emerald-800 border-emerald-200"
      : job.match_score >= 60
        ? "bg-brand-50 text-brand-700 border-brand-200"
        : "bg-slate-100 text-slate-700 border-slate-200";

  return (
    <article className="bg-white border border-slate-200 rounded-xl p-4 sm:p-5 hover:border-slate-300 transition-colors shadow-[0_1px_2px_rgba(15,23,42,0.03)]">
      <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-3">
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2 mb-1.5">
            {freshness.isFresh && (
              <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-medium bg-emerald-600 text-white">
                <Sparkles className="w-3 h-3" />
                {freshness.label}
              </span>
            )}
            {job.is_recruiter_post && (
              <span className="px-2 py-0.5 rounded-full text-[11px] font-medium bg-indigo-50 text-indigo-700 border border-indigo-200">
                Recruiter Post
              </span>
            )}
            {job.official_source_present && (
              <span className="px-2 py-0.5 rounded-full text-[11px] font-medium bg-slate-900 text-white">
                Official Employer
              </span>
            )}
            {job.status !== "New" && (
              <span className="px-2 py-0.5 rounded-full text-[11px] font-medium bg-slate-100 text-slate-700 border border-slate-200">
                {job.status}
              </span>
            )}
          </div>

          <button
            type="button"
            onClick={() => onView(job)}
            className="text-left text-base font-semibold text-slate-900 hover:text-brand-600 transition-colors line-clamp-2"
          >
            {job.title}
          </button>

          <div className="mt-1 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-slate-600">
            <span className="inline-flex items-center gap-1 font-medium text-slate-800">
              <Building2 className="w-3.5 h-3.5 text-slate-400" />
              {job.company}
            </span>
            <span className="inline-flex items-center gap-1">
              <MapPin className="w-3.5 h-3.5 text-slate-400" />
              {job.location || "Location unknown"}
              {job.is_relocation_required && !job.is_excluded_location && (
                <span className="ml-1 text-[10px] px-1.5 py-0.5 rounded bg-slate-100 text-slate-600">
                  Relocation
                </span>
              )}
              {job.is_excluded_location && (
                <span className="ml-1 text-[10px] px-1.5 py-0.5 rounded bg-rose-50 text-rose-700 border border-rose-200">
                  Excluded city
                </span>
              )}
            </span>
            <span className="inline-flex items-center gap-1">
              <Wallet className="w-3.5 h-3.5 text-slate-400" />
              {formatSalary(job)}
            </span>
          </div>
        </div>

        <div className="flex sm:flex-col items-center sm:items-end justify-between gap-1.5 shrink-0">
          <div
            className={`px-3 py-1.5 rounded-lg border text-sm font-semibold tabular-nums ${scoreTone}`}
            title="Advisory match score (not an eligibility gate)"
          >
            {Math.round(job.match_score)}% match
          </div>
          <span
            className={`text-[11px] px-2 py-0.5 rounded-full border font-medium ${expMeta.classes}`}
          >
            {expMeta.label}
          </span>
        </div>
      </div>

      {/* Experience conflict warning */}
      {job.has_experience_conflict && (
        <div className="mt-3 flex items-start gap-2 rounded-lg bg-amber-50 border border-amber-200 px-3 py-2 text-xs text-amber-900">
          <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5 text-amber-600" />
          <span>
            <strong>Experience conflict across sources.</strong> Different platforms list
            different requirements. Open job details to compare all observations.
          </span>
        </div>
      )}

      {/* Meta row */}
      <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1.5 text-[11px] text-slate-500">
        <span>
          <strong className="text-slate-700">Exp:</strong>{" "}
          {job.experience_text || "Not specified"}
        </span>
        <span className="inline-flex items-center gap-1">
          <Clock className="w-3 h-3" />
          Posted: {job.posted_at ? formatRelativeDate(job.posted_at) : "Unavailable"}
        </span>
        <span>Discovered: {formatRelativeDate(job.discovered_at)}</span>
        <span className="flex flex-wrap items-center gap-1">
          Sources:
          {sourcesList.map((src) => (
            <span
              key={src}
              className="px-1.5 py-0.5 rounded bg-slate-100 text-slate-600 border border-slate-200"
            >
              {src}
            </span>
          ))}
        </span>
      </div>

      {/* Skills */}
      {job.skills && job.skills.length > 0 && (
        <div className="mt-3 flex flex-wrap gap-1.5">
          {job.skills.slice(0, 8).map((skill) => (
            <span
              key={skill}
              className="px-2 py-0.5 rounded-md bg-slate-50 text-slate-700 border border-slate-200 text-[11px]"
            >
              {skill}
            </span>
          ))}
          {job.skills.length > 8 && (
            <span className="px-2 py-0.5 text-[11px] text-slate-400">
              +{job.skills.length - 8} more
            </span>
          )}
        </div>
      )}

      {/* Actions */}
      <div className="mt-4 pt-3 border-t border-slate-100 flex flex-wrap items-center gap-2">
        <button
          type="button"
          onClick={() => onView(job)}
          className="px-3 py-1.5 text-xs font-medium rounded-lg border border-slate-200 text-slate-700 hover:bg-slate-50 transition-colors"
        >
          View Job
        </button>
        {sourceHref && (
          <a
            href={sourceHref}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center gap-1 px-3 py-1.5 text-xs font-medium rounded-lg border border-slate-200 text-slate-700 hover:bg-slate-50 transition-colors"
          >
            Original Source
            <ExternalLink className="w-3 h-3" />
          </a>
        )}
        {applyHref && (
          <a
            href={applyHref}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center gap-1 px-3 py-1.5 text-xs font-medium rounded-lg bg-slate-900 text-white hover:bg-slate-800 transition-colors"
          >
            Open Apply Link
            <ExternalLink className="w-3 h-3" />
          </a>
        )}
        <button
          type="button"
          onClick={() => onToggleSave(job)}
          className={`inline-flex items-center gap-1 px-3 py-1.5 text-xs font-medium rounded-lg border transition-colors ${
            isSaved
              ? "border-brand-200 bg-brand-50 text-brand-700"
              : "border-slate-200 text-slate-700 hover:bg-slate-50"
          }`}
        >
          {isSaved ? <BookmarkCheck className="w-3.5 h-3.5" /> : <Bookmark className="w-3.5 h-3.5" />}
          {isSaved ? "Saved" : "Save"}
        </button>
        <button
          type="button"
          onClick={() => onShortlist(job)}
          className="inline-flex items-center gap-1 px-3 py-1.5 text-xs font-medium rounded-lg border border-slate-200 text-slate-700 hover:bg-slate-50 transition-colors"
        >
          <Star className="w-3.5 h-3.5" />
          Shortlist
        </button>
        <button
          type="button"
          onClick={() => onPrepareApplication(job)}
          className="inline-flex items-center gap-1 px-3 py-1.5 text-xs font-medium rounded-lg bg-brand-600 text-white hover:bg-brand-700 transition-colors sm:ml-auto"
        >
          <FileCheck2 className="w-3.5 h-3.5" />
          Prepare Application
        </button>
      </div>
    </article>
  );
}
