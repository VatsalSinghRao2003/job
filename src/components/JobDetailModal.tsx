"use client";

import {
  AlertTriangle,
  Building2,
  CheckCircle2,
  ExternalLink,
  FileCheck2,
  MapPin,
  X,
} from "lucide-react";
import type { Job } from "@/lib/types";
import {
  experienceCategoryMeta,
  formatDateTimeIST,
  formatSalary,
  safeExternalUrl,
} from "@/lib/utils";

interface JobDetailModalProps {
  job: Job | null;
  onClose: () => void;
  onPrepareApplication: (job: Job) => void;
}

export function JobDetailModal({
  job,
  onClose,
  onPrepareApplication,
}: JobDetailModalProps) {
  if (!job) return null;

  const match = job.job_matches?.[0];
  const observations = job.job_source_observations || [];
  const sources = job.job_sources || [];
  const expMeta = experienceCategoryMeta(job.experience_category);
  const applyHref = safeExternalUrl(job.application_url || job.job_url);

  const breakdown = match
    ? [
        { label: "Technical Skills", score: match.skills_score, max: 35 },
        { label: "Role & Designation", score: match.role_score, max: 20 },
        { label: "Experience Compatibility", score: match.experience_score, max: 15 },
        { label: "Location Compatibility", score: match.location_score, max: 10 },
        { label: "Salary Compatibility", score: match.salary_score, max: 10 },
        { label: "Job Freshness", score: match.freshness_score, max: 10 },
      ]
    : [];

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-3 sm:p-6">
      <div className="w-full max-w-3xl max-h-[90vh] bg-white rounded-2xl shadow-xl border border-slate-200 flex flex-col overflow-hidden">
        {/* Header */}
        <div className="px-6 py-4 border-b border-slate-200 flex items-start justify-between gap-4">
          <div>
            <h2 className="text-lg font-semibold text-slate-900">{job.title}</h2>
            <div className="mt-1 flex flex-wrap items-center gap-3 text-xs text-slate-600">
              <span className="inline-flex items-center gap-1 font-medium text-slate-800">
                <Building2 className="w-3.5 h-3.5" />
                {job.company}
              </span>
              <span className="inline-flex items-center gap-1">
                <MapPin className="w-3.5 h-3.5" />
                {job.location || "Unknown"}
              </span>
              <span>Salary: {formatSalary(job)}</span>
              <span className={`px-2 py-0.5 rounded-full border font-medium ${expMeta.classes}`}>
                {expMeta.label}
              </span>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-slate-100"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Scrollable Body */}
        <div className="flex-1 overflow-y-auto px-6 py-5 space-y-6">
          {/* Advisory Score Breakdown */}
          <section className="rounded-xl border border-slate-200 bg-slate-50/70 p-4">
            <div className="flex items-center justify-between mb-3">
              <div>
                <h3 className="text-sm font-semibold text-slate-900">
                  Explainable Match Breakdown
                </h3>
                <p className="text-xs text-slate-500">
                  Advisory ranking only — experience never hard-filters a job.
                  {match?.confidence ? ` Confidence: ${match.confidence}.` : ""}
                </p>
              </div>
              <div className="text-2xl font-bold text-slate-900 tabular-nums">
                {Math.round(job.match_score)}%
              </div>
            </div>

            {breakdown.length > 0 ? (
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                {breakdown.map((b) => {
                  const pct = Math.min(Math.round((b.score / b.max) * 100), 100);
                  return (
                    <div key={b.label}>
                      <div className="flex justify-between text-xs mb-1">
                        <span className="text-slate-700">{b.label}</span>
                        <span className="font-medium text-slate-900 tabular-nums">
                          {Number(b.score).toFixed(1)} / {b.max}
                        </span>
                      </div>
                      <div className="h-2 rounded-full bg-slate-200 overflow-hidden">
                        <div
                          className="h-full bg-brand-600 rounded-full"
                          style={{ width: `${pct}%` }}
                        />
                      </div>
                    </div>
                  );
                })}
              </div>
            ) : (
              <p className="text-xs text-slate-600">
                Quick score computed on import. Full multi-factor breakdown updates on the next
                Python pipeline run.
              </p>
            )}

            {match?.experience_diff_text && (
              <p className="mt-3 text-xs text-slate-700">
                <strong>Experience note:</strong> {match.experience_diff_text}
              </p>
            )}

            {match?.recommendation_reasons && match.recommendation_reasons.length > 0 && (
              <div className="mt-3 space-y-1">
                {match.recommendation_reasons.map((r, i) => (
                  <div key={i} className="flex items-start gap-1.5 text-xs text-emerald-800">
                    <CheckCircle2 className="w-3.5 h-3.5 mt-0.5 shrink-0" />
                    <span>{r}</span>
                  </div>
                ))}
              </div>
            )}

            {match?.warnings && match.warnings.length > 0 && (
              <div className="mt-3 space-y-1">
                {match.warnings.map((w, i) => (
                  <div key={i} className="flex items-start gap-1.5 text-xs text-amber-800">
                    <AlertTriangle className="w-3.5 h-3.5 mt-0.5 shrink-0" />
                    <span>{w}</span>
                  </div>
                ))}
              </div>
            )}
          </section>

          {/* Skills Comparison */}
          {(match?.matching_skills?.length || match?.missing_skills?.length || job.skills.length) ? (
            <section className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500 mb-2">
                  Matching Skills
                </h3>
                <div className="flex flex-wrap gap-1.5">
                  {(match?.matching_skills || job.skills).map((sk) => (
                    <span
                      key={sk}
                      className="px-2 py-1 rounded-md bg-emerald-50 text-emerald-800 border border-emerald-200 text-xs"
                    >
                      {sk}
                    </span>
                  ))}
                </div>
              </div>
              {match?.missing_skills && match.missing_skills.length > 0 && (
                <div>
                  <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500 mb-2">
                    Missing / Preferred Skills
                  </h3>
                  <div className="flex flex-wrap gap-1.5">
                    {match.missing_skills.map((sk) => (
                      <span
                        key={sk}
                        className="px-2 py-1 rounded-md bg-slate-100 text-slate-700 border border-slate-200 text-xs"
                      >
                        {sk}
                      </span>
                    ))}
                  </div>
                </div>
              )}
            </section>
          ) : null}

          {/* Multi-Source Observations (Preserves Conflicts!) */}
          <section>
            <h3 className="text-sm font-semibold text-slate-900 mb-2">
              Source Observations ({observations.length || sources.length || 1})
            </h3>
            {observations.length > 0 ? (
              <div className="overflow-x-auto border border-slate-200 rounded-xl">
                <table className="w-full text-left text-xs">
                  <thead className="bg-slate-50 border-b border-slate-200 text-slate-600">
                    <tr>
                      <th className="px-3 py-2 font-medium">Source</th>
                      <th className="px-3 py-2 font-medium">Experience</th>
                      <th className="px-3 py-2 font-medium">Salary</th>
                      <th className="px-3 py-2 font-medium">Posted</th>
                      <th className="px-3 py-2 font-medium">Link</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {observations.map((obs) => {
                      const obsHref = safeExternalUrl(obs.application_url || obs.source_url);
                      return (
                        <tr key={obs.id}>
                          <td className="px-3 py-2 font-medium text-slate-800">
                            {obs.source_name}
                            {obs.is_official && (
                              <span className="ml-1.5 text-[10px] px-1.5 py-0.5 rounded bg-slate-900 text-white">
                                Official
                              </span>
                            )}
                          </td>
                          <td className="px-3 py-2 text-slate-700">
                            {obs.experience_text || "Not specified"}
                          </td>
                          <td className="px-3 py-2 text-slate-700">
                            {obs.salary_text || "Not disclosed"}
                          </td>
                          <td className="px-3 py-2 text-slate-500">
                            {obs.posted_at ? formatDateTimeIST(obs.posted_at) : "Unavailable"}
                          </td>
                          <td className="px-3 py-2">
                            {obsHref && (
                              <a
                                href={obsHref}
                                target="_blank"
                                rel="noopener noreferrer"
                                className="inline-flex items-center gap-1 text-brand-600 hover:underline"
                              >
                                Open <ExternalLink className="w-3 h-3" />
                              </a>
                            )}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            ) : (
              <p className="text-xs text-slate-600">
                Primary source: <strong>{job.source}</strong> · Discovered{" "}
                {formatDateTimeIST(job.discovered_at)}
              </p>
            )}
          </section>

          {/* Description */}
          <section>
            <h3 className="text-sm font-semibold text-slate-900 mb-2">Job Description</h3>
            <div className="rounded-xl border border-slate-200 bg-white p-4 text-xs text-slate-700 leading-relaxed whitespace-pre-wrap max-h-72 overflow-y-auto">
              {job.description || "No description provided by the source listing."}
            </div>
          </section>
        </div>

        {/* Footer */}
        <div className="px-6 py-3.5 border-t border-slate-200 bg-slate-50 flex flex-wrap items-center justify-between gap-2">
          <div className="text-[11px] text-slate-500">
            Posted: {job.posted_at ? formatDateTimeIST(job.posted_at) : "Unavailable"} ·
            Discovered: {formatDateTimeIST(job.discovered_at)}
          </div>
          <div className="flex items-center gap-2">
            {applyHref && (
              <a
                href={applyHref}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1.5 px-3.5 py-2 text-xs font-medium rounded-lg border border-slate-300 bg-white text-slate-800 hover:bg-slate-50"
              >
                Open Application Link <ExternalLink className="w-3.5 h-3.5" />
              </a>
            )}
            <button
              type="button"
              onClick={() => onPrepareApplication(job)}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 text-xs font-medium rounded-lg bg-brand-600 text-white hover:bg-brand-700"
            >
              <FileCheck2 className="w-3.5 h-3.5" />
              Prepare Application
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
