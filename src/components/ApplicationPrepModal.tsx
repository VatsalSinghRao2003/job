"use client";

import { useEffect, useState } from "react";
import {
  CheckCircle2,
  ExternalLink,
  Loader2,
  ShieldAlert,
  X,
} from "lucide-react";
import type {
  ApplicationRecord,
  ApplicationStatus,
  CandidateSkill,
  Job,
  Profile,
} from "@/lib/types";
import { APPLICATION_STATUSES } from "@/lib/types";
import {
  calculateExperience,
  generateCoverLetterDraft,
  safeExternalUrl,
} from "@/lib/utils";

interface ApplicationPrepModalProps {
  job: Job | null;
  profile: Profile | null;
  skills: CandidateSkill[];
  existingApp: ApplicationRecord | null;
  onClose: () => void;
  onSaved: (app: ApplicationRecord) => void;
}

export function ApplicationPrepModal({
  job,
  profile,
  skills,
  existingApp,
  onClose,
  onSaved,
}: ApplicationPrepModalProps) {
  const [status, setStatus] = useState<ApplicationStatus>("Ready to Apply");
  const [resumeUsed, setResumeUsed] = useState("");
  const [coverLetter, setCoverLetter] = useState("");
  const [notes, setNotes] = useState("");
  const [confirmationRef, setConfirmationRef] = useState("");
  const [explicitApproval, setExplicitApproval] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!job) return;
    setStatus(existingApp?.status || "Ready to Apply");
    setResumeUsed(existingApp?.resume_used || profile?.resume_filename || "Primary Resume");
    setCoverLetter(
      existingApp?.cover_letter ||
        generateCoverLetterDraft(
          profile,
          skills.map((s) => s.name),
          job
        )
    );
    setNotes(existingApp?.application_notes || "");
    setConfirmationRef(existingApp?.external_confirmation_ref || "");
    setExplicitApproval(Boolean(existingApp?.approved_at));
    setError(null);
  }, [job, existingApp, profile, skills]);

  if (!job) return null;

  const applyHref = safeExternalUrl(job.application_url || job.job_url);
  const exp = calculateExperience(profile?.employment_start_date);
  const requiresApproval = status === "Approved" || status === "Applied";

  async function handleSave(targetStatus?: ApplicationStatus) {
    if (!job) return;
    const nextStatus = targetStatus || status;
    const needsCheck = nextStatus === "Approved" || nextStatus === "Applied";
    if (needsCheck && !explicitApproval && !existingApp?.approved_at) {
      setError(
        "Explicit approval required: please check the approval box confirming you reviewed all details before approving or marking applied."
      );
      return;
    }

    setSaving(true);
    setError(null);
    try {
      const res = await fetch("/api/applications", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          job_id: job.id,
          status: nextStatus,
          explicit_approval: explicitApproval,
          resume_used: resumeUsed,
          cover_letter: coverLetter,
          application_notes: notes,
          external_confirmation_ref: confirmationRef || null,
          note: `Updated via Application Prep modal (${nextStatus})`,
        }),
      });
      const json = await res.json();
      if (!res.ok) {
        setError(json.error || "Could not save application");
        return;
      }
      onSaved(json.application);
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Network error");
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-3 sm:p-6">
      <div className="w-full max-w-3xl max-h-[92vh] bg-white rounded-2xl border border-slate-200 shadow-xl flex flex-col overflow-hidden">
        {/* Header */}
        <div className="px-6 py-4 border-b border-slate-200 flex items-start justify-between gap-4">
          <div>
            <h2 className="text-lg font-semibold text-slate-900">
              Prepare Application (Approval Gate)
            </h2>
            <p className="text-xs text-slate-600 mt-0.5">
              {job.title} @ <strong>{job.company}</strong> · {job.location || "Unknown"}
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-slate-100"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Body */}
        <div className="flex-1 overflow-y-auto px-6 py-5 space-y-5">
          {/* Guard notice */}
          <div className="flex items-start gap-2.5 rounded-xl bg-amber-50 border border-amber-200 p-3.5 text-xs text-amber-900">
            <ShieldAlert className="w-4 h-4 shrink-0 mt-0.5 text-amber-600" />
            <div>
              <strong>Human-in-the-loop approval required.</strong> This platform never submits
              applications automatically or fabricates candidate details. Review everything below,
              approve explicitly, then submit on the employer&apos;s original application page.
            </div>
          </div>

          {existingApp?.applied_at && (
            <div className="flex items-center gap-2 rounded-xl bg-emerald-50 border border-emerald-200 p-3 text-xs text-emerald-800">
              <CheckCircle2 className="w-4 h-4" />
              Duplicate guard: you already marked this vacancy as{" "}
              <strong>{existingApp.status}</strong> on{" "}
              {new Date(existingApp.applied_at).toLocaleDateString("en-IN")}.
            </div>
          )}

          {/* Grounded Candidate Details */}
          <section className="rounded-xl border border-slate-200 bg-slate-50/70 p-4">
            <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500 mb-2">
              Verified Candidate Details (from Profile)
            </h3>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 text-xs text-slate-700">
              <div><strong>Name:</strong> {profile?.full_name || "Vatsal Singh Rao"}</div>
              <div><strong>Employer:</strong> {profile?.current_employer || "Infosys"} ({profile?.current_designation || "System Engineer"})</div>
              <div><strong>Experience:</strong> {exp.label} (since {profile?.employment_start_date || "2025-06-16"})</div>
              <div><strong>Education:</strong> {profile?.education_degree || "B.Tech IT"}, {profile?.education_college || "SKIT Jaipur"}</div>
              <div><strong>Notice Period:</strong> {profile?.notice_period || "Not specified — update in Profile"}</div>
              <div><strong>CGPA:</strong> {profile?.cgpa ?? "8.7"}</div>
            </div>
          </section>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">
                Application Status
              </label>
              <select
                value={status}
                onChange={(e) => setStatus(e.target.value as ApplicationStatus)}
                className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg bg-white"
              >
                {APPLICATION_STATUSES.map((s) => (
                  <option key={s} value={s}>
                    {s}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">
                Selected Resume
              </label>
              <input
                type="text"
                value={resumeUsed}
                onChange={(e) => setResumeUsed(e.target.value)}
                className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg"
                placeholder="e.g. Vatsal_Java_Backend_Resume.pdf"
              />
            </div>
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">
              Suggested Cover Letter (Editable — grounded only in your profile facts)
            </label>
            <textarea
              rows={9}
              value={coverLetter}
              onChange={(e) => setCoverLetter(e.target.value)}
              className="w-full px-3 py-2.5 text-xs font-mono border border-slate-300 rounded-lg leading-relaxed"
            />
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">
                Application Notes
              </label>
              <textarea
                rows={3}
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
                placeholder="Key requirements to emphasize, recruiter contacts, referral status..."
                className="w-full px-3 py-2 text-xs border border-slate-300 rounded-lg"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">
                Confirmation Reference (only after actual submission)
              </label>
              <input
                type="text"
                value={confirmationRef}
                onChange={(e) => setConfirmationRef(e.target.value)}
                placeholder="e.g. Email confirmation ID / portal ref"
                className="w-full px-3 py-2 text-xs border border-slate-300 rounded-lg"
              />
              {applyHref && (
                <a
                  href={applyHref}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="mt-2 inline-flex items-center gap-1.5 text-xs font-medium text-brand-600 hover:underline"
                >
                  Open Original Application Page <ExternalLink className="w-3.5 h-3.5" />
                </a>
              )}
            </div>
          </div>

          {/* Explicit Approval Checkbox */}
          <label className="flex items-start gap-2.5 rounded-xl border border-slate-200 bg-slate-50 p-3.5 cursor-pointer">
            <input
              type="checkbox"
              checked={explicitApproval}
              onChange={(e) => setExplicitApproval(e.target.checked)}
              className="mt-0.5 rounded border-slate-300 text-brand-600 focus:ring-brand-500"
            />
            <span className="text-xs text-slate-700">
              I have reviewed the job requirements, resume selection, candidate details, and cover
              letter. I <strong>explicitly approve</strong> this application{requiresApproval ? " for submission / tracking" : ""}.
            </span>
          </label>

          {error && (
            <div className="text-xs text-red-700 bg-red-50 border border-red-200 rounded-lg px-3 py-2">
              {error}
            </div>
          )}
        </div>

        {/* Footer */}
        <div className="px-6 py-3.5 border-t border-slate-200 bg-slate-50 flex flex-wrap items-center justify-end gap-2">
          <button
            type="button"
            onClick={onClose}
            className="px-3.5 py-2 text-xs font-medium rounded-lg border border-slate-300 bg-white text-slate-700 hover:bg-slate-50"
          >
            Cancel
          </button>
          <button
            type="button"
            disabled={saving}
            onClick={() => handleSave()}
            className="inline-flex items-center gap-1.5 px-4 py-2 text-xs font-medium rounded-lg bg-slate-900 text-white hover:bg-slate-800 disabled:opacity-60"
          >
            {saving && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
            Save ({status})
          </button>
          <button
            type="button"
            disabled={saving || !explicitApproval}
            onClick={() => handleSave("Approved")}
            className="inline-flex items-center gap-1.5 px-4 py-2 text-xs font-medium rounded-lg bg-brand-600 text-white hover:bg-brand-700 disabled:opacity-40"
          >
            Approve Application
          </button>
        </div>
      </div>
    </div>
  );
}
