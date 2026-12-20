"use client";

import { useState } from "react";
import {
  Building2,
  Loader2,
  Plus,
  Trash2,
  Upload,
  CheckCircle2,
  ExternalLink,
} from "lucide-react";
import type {
  CandidatePreferences,
  CandidateSkill,
  CompanyWatchlistItem,
  Profile,
} from "@/lib/types";
import { calculateExperience, safeExternalUrl } from "@/lib/utils";
import { createClient } from "@/lib/supabase/client";

const VERIFIED_PRESETS = [
  {
    company_name: "Razorpay",
    career_url: "https://boards.greenhouse.io/razorpaysoftwareprivatelimited",
    ats_type: "greenhouse" as const,
    ats_identifier: "razorpaysoftwareprivatelimited",
    location_hints: ["Bengaluru", "Remote", "India"],
  },
  {
    company_name: "Paytm",
    career_url: "https://jobs.lever.co/paytm",
    ats_type: "lever" as const,
    ats_identifier: "paytm",
    location_hints: ["Noida", "Bengaluru", "Mumbai", "India"],
  },
  {
    company_name: "Stripe",
    career_url: "https://boards.greenhouse.io/stripe",
    ats_type: "greenhouse" as const,
    ats_identifier: "stripe",
    location_hints: ["Bengaluru", "Remote", "India"],
  },
  {
    company_name: "Databricks",
    career_url: "https://boards.greenhouse.io/databricks",
    ats_type: "greenhouse" as const,
    ats_identifier: "databricks",
    location_hints: ["Bengaluru", "Remote", "India"],
  },
  {
    company_name: "Coinbase",
    career_url: "https://boards.greenhouse.io/coinbase",
    ats_type: "greenhouse" as const,
    ats_identifier: "coinbase",
    location_hints: ["Remote", "India"],
  },
];

export function CandidateProfileView({
  userId,
  profile,
  skills,
  preferences,
  onRefresh,
}: {
  userId: string;
  profile: Profile | null;
  skills: CandidateSkill[];
  preferences: CandidatePreferences | null;
  onRefresh: () => Promise<void>;
}) {
  const [form, setForm] = useState({
    full_name: profile?.full_name || "Vatsal Singh Rao",
    email: profile?.email || "",
    phone: profile?.phone || "",
    current_employer: profile?.current_employer || "Infosys",
    current_designation: profile?.current_designation || "System Engineer",
    employment_start_date: profile?.employment_start_date || "2025-06-16",
    notice_period: profile?.notice_period || "",
    education_degree: profile?.education_degree || "B.Tech Information Technology",
    education_college: profile?.education_college || "SKIT Jaipur",
    education_university: profile?.education_university || "Rajasthan Technical University",
    graduation_date: profile?.graduation_date || "May 2025",
    cgpa: profile?.cgpa != null ? String(profile.cgpa) : "8.7",
    linkedin_url: profile?.linkedin_url || "",
    github_url: profile?.github_url || "",
    portfolio_url: profile?.portfolio_url || "",
  });

  const [prefForm, setPrefForm] = useState({
    target_designations: (preferences?.target_designations || []).join("\n"),
    priority_locations: (preferences?.priority_locations || []).join(", "),
    secondary_locations: (preferences?.secondary_locations || []).join(", "),
    excluded_locations: (preferences?.excluded_locations || []).join(", "),
    min_salary_lpa: preferences?.min_salary_lpa != null ? String(preferences.min_salary_lpa) : "10",
    target_salary_lpa: preferences?.target_salary_lpa != null ? String(preferences.target_salary_lpa) : "15",
  });

  const [newSkill, setNewSkill] = useState("");
  const [newSkillCat, setNewSkillCat] = useState<"primary" | "secondary" | "other">("primary");
  const [saving, setSaving] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const liveExp = calculateExperience(form.employment_start_date);

  async function saveProfile(e: React.FormEvent) {
    e.preventDefault();
    setSaving(true);
    setMsg(null);
    setErr(null);
    try {
      const supabase = createClient();
      const { error: pErr } = await supabase
        .from("profiles")
        .update({
          full_name: form.full_name.trim(),
          email: form.email.trim() || null,
          phone: form.phone.trim() || null,
          current_employer: form.current_employer.trim() || null,
          current_designation: form.current_designation.trim() || null,
          employment_start_date: form.employment_start_date || null,
          notice_period: form.notice_period.trim() || null,
          education_degree: form.education_degree.trim() || null,
          education_college: form.education_college.trim() || null,
          education_university: form.education_university.trim() || null,
          graduation_date: form.graduation_date.trim() || null,
          cgpa: form.cgpa ? Number(form.cgpa) : null,
          linkedin_url: form.linkedin_url.trim() || null,
          github_url: form.github_url.trim() || null,
          portfolio_url: form.portfolio_url.trim() || null,
        })
        .eq("user_id", userId);
      if (pErr) throw pErr;

      if (preferences?.id) {
        const { error: prefErr } = await supabase
          .from("candidate_preferences")
          .update({
            target_designations: prefForm.target_designations.split("\n").map((s) => s.trim()).filter(Boolean),
            priority_locations: prefForm.priority_locations.split(",").map((s) => s.trim()).filter(Boolean),
            secondary_locations: prefForm.secondary_locations.split(",").map((s) => s.trim()).filter(Boolean),
            excluded_locations: prefForm.excluded_locations.split(",").map((s) => s.trim()).filter(Boolean),
            min_salary_lpa: prefForm.min_salary_lpa ? Number(prefForm.min_salary_lpa) : null,
            target_salary_lpa: prefForm.target_salary_lpa ? Number(prefForm.target_salary_lpa) : null,
          })
          .eq("id", preferences.id);
        if (prefErr) throw prefErr;
      }

      setMsg("Candidate profile and preferences saved.");
      await onRefresh();
    } catch (error) {
      setErr(error instanceof Error ? error.message : "Failed to save profile");
    } finally {
      setSaving(false);
    }
  }

  async function addSkill() {
    if (!newSkill.trim() || !profile?.id) return;
    setErr(null);
    const supabase = createClient();
    const { error } = await supabase.from("candidate_skills").insert({
      owner_id: userId,
      profile_id: profile.id,
      name: newSkill.trim(),
      category: newSkillCat,
    });
    if (error) {
      setErr(error.message);
      return;
    }
    setNewSkill("");
    await onRefresh();
  }

  async function removeSkill(id: string) {
    const supabase = createClient();
    await supabase.from("candidate_skills").delete().eq("id", id);
    await onRefresh();
  }

  async function handleResumeUpload(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploading(true);
    setErr(null);
    setMsg(null);
    try {
      const supabase = createClient();
      const safeName = file.name.replace(/[^a-zA-Z0-9._-]/g, "_");
      const storagePath = `${userId}/${Date.now()}_${safeName}`;
      const { error: upErr } = await supabase.storage
        .from("resumes")
        .upload(storagePath, file, { upsert: true });
      if (upErr) throw upErr;

      const { error: dbErr } = await supabase
        .from("profiles")
        .update({ resume_storage_path: storagePath, resume_filename: file.name })
        .eq("user_id", userId);
      if (dbErr) throw dbErr;

      setMsg(`Resume "${file.name}" uploaded privately to Supabase Storage.`);
      await onRefresh();
    } catch (error) {
      setErr(error instanceof Error ? error.message : "Resume upload failed");
    } finally {
      setUploading(false);
      e.target.value = "";
    }
  }

  return (
    <div className="space-y-6 max-w-4xl">
      {/* Live Dynamic Experience Banner */}
      <div className="bg-slate-900 text-white rounded-xl p-5 flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="text-xs text-slate-400 uppercase tracking-wide font-medium">
            Dynamically Calculated Experience
          </div>
          <div className="text-2xl font-semibold mt-0.5">{liveExp.label}</div>
          <div className="text-xs text-slate-300 mt-1">
            Calculated live from employment start date ({form.employment_start_date}) — never hardcoded.
          </div>
        </div>
        <div className="text-right text-xs text-slate-300">
          <div><strong>{form.current_employer}</strong></div>
          <div>{form.current_designation}</div>
          <div>{form.education_degree} · {form.cgpa} CGPA</div>
        </div>
      </div>

      {/* Skills CRUD */}
      <section className="bg-white border border-slate-200 rounded-xl p-5 space-y-4">
        <h3 className="text-sm font-semibold text-slate-900">Technical Skills</h3>
        <div className="flex flex-wrap gap-2">
          <input
            value={newSkill}
            onChange={(e) => setNewSkill(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && (e.preventDefault(), addSkill())}
            placeholder="Add a skill (e.g. Docker, Kafka, PostgreSQL)"
            className="flex-1 min-w-[200px] px-3 py-2 text-xs border border-slate-300 rounded-lg"
          />
          <select
            value={newSkillCat}
            onChange={(e) => setNewSkillCat(e.target.value as "primary" | "secondary" | "other")}
            className="px-3 py-2 text-xs border border-slate-300 rounded-lg bg-white"
          >
            <option value="primary">Primary</option>
            <option value="secondary">Secondary</option>
            <option value="other">Other</option>
          </select>
          <button
            type="button"
            onClick={addSkill}
            className="inline-flex items-center gap-1 px-3.5 py-2 text-xs font-medium rounded-lg bg-slate-900 text-white hover:bg-slate-800"
          >
            <Plus className="w-3.5 h-3.5" /> Add
          </button>
        </div>
        {(["primary", "secondary", "other"] as const).map((cat) => {
          const items = skills.filter((s) => s.category === cat);
          if (items.length === 0 && cat === "other") return null;
          return (
            <div key={cat}>
              <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-500 mb-1.5">
                {cat} Skills ({items.length})
              </div>
              <div className="flex flex-wrap gap-1.5">
                {items.map((sk) => (
                  <span
                    key={sk.id}
                    className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs border ${
                      cat === "primary"
                        ? "bg-brand-50 text-brand-700 border-brand-200"
                        : "bg-slate-100 text-slate-700 border-slate-200"
                    }`}
                  >
                    {sk.name}
                    <button
                      type="button"
                      onClick={() => removeSkill(sk.id)}
                      className="text-slate-400 hover:text-rose-600"
                      aria-label={`Remove ${sk.name}`}
                    >
                      ×
                    </button>
                  </span>
                ))}
              </div>
            </div>
          );
        })}
      </section>

      {/* Resume Upload */}
      <section className="bg-white border border-slate-200 rounded-xl p-5 flex flex-wrap items-center justify-between gap-4">
        <div>
          <h3 className="text-sm font-semibold text-slate-900">Resume (Private Storage)</h3>
          <p className="text-xs text-slate-500 mt-0.5">
            {profile?.resume_filename
              ? `Current file: ${profile.resume_filename}`
              : "No resume uploaded yet. Stored privately under your user ID."}
          </p>
        </div>
        <label className="inline-flex items-center gap-2 px-4 py-2 text-xs font-medium rounded-lg border border-slate-300 bg-slate-50 hover:bg-slate-100 cursor-pointer">
          {uploading ? <Loader2 className="w-4 h-4 animate-spin" /> : <Upload className="w-4 h-4" />}
          {uploading ? "Uploading..." : "Upload PDF / DOCX"}
          <input type="file" accept=".pdf,.doc,.docx" className="hidden" onChange={handleResumeUpload} />
        </label>
      </section>

      {/* Profile & Preferences Form */}
      <form onSubmit={saveProfile} className="bg-white border border-slate-200 rounded-xl p-5 space-y-4">
        <h3 className="text-sm font-semibold text-slate-900">Personal, Employment & Education</h3>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <Field label="Full Name" value={form.full_name} onChange={(v) => setForm({ ...form, full_name: v })} />
          <Field label="Email" value={form.email} onChange={(v) => setForm({ ...form, email: v })} />
          <Field label="Phone" value={form.phone} onChange={(v) => setForm({ ...form, phone: v })} />
          <Field label="Notice Period" placeholder="e.g. 30 days / Immediate" value={form.notice_period} onChange={(v) => setForm({ ...form, notice_period: v })} />
          <Field label="Current Employer" value={form.current_employer} onChange={(v) => setForm({ ...form, current_employer: v })} />
          <Field label="Current Designation" value={form.current_designation} onChange={(v) => setForm({ ...form, current_designation: v })} />
          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">Employment Start Date</label>
            <input
              type="date"
              value={form.employment_start_date}
              onChange={(e) => setForm({ ...form, employment_start_date: e.target.value })}
              className="w-full px-3 py-2 text-xs border border-slate-300 rounded-lg"
            />
          </div>
          <Field label="CGPA" value={form.cgpa} onChange={(v) => setForm({ ...form, cgpa: v })} />
          <Field label="Education Degree" value={form.education_degree} onChange={(v) => setForm({ ...form, education_degree: v })} />
          <Field label="College" value={form.education_college} onChange={(v) => setForm({ ...form, education_college: v })} />
          <Field label="University" value={form.education_university} onChange={(v) => setForm({ ...form, education_university: v })} />
          <Field label="Graduation" value={form.graduation_date} onChange={(v) => setForm({ ...form, graduation_date: v })} />
          <Field label="LinkedIn URL" value={form.linkedin_url} onChange={(v) => setForm({ ...form, linkedin_url: v })} />
          <Field label="GitHub URL" value={form.github_url} onChange={(v) => setForm({ ...form, github_url: v })} />
        </div>

        <hr className="border-slate-200 my-2" />
        <h3 className="text-sm font-semibold text-slate-900">Target Roles, Locations & Salary Preference</h3>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div className="md:col-span-2">
            <label className="block text-xs font-medium text-slate-700 mb-1">Target Designations (one per line)</label>
            <textarea
              rows={5}
              value={prefForm.target_designations}
              onChange={(e) => setPrefForm({ ...prefForm, target_designations: e.target.value })}
              className="w-full px-3 py-2 text-xs border border-slate-300 rounded-lg"
            />
          </div>
          <Field label="Priority Locations (comma-separated)" value={prefForm.priority_locations} onChange={(v) => setPrefForm({ ...prefForm, priority_locations: v })} />
          <Field label="Secondary Locations (comma-separated)" value={prefForm.secondary_locations} onChange={(v) => setPrefForm({ ...prefForm, secondary_locations: v })} />
          <div className="md:col-span-2">
            <Field label="Excluded Locations (warned, not hidden)" value={prefForm.excluded_locations} onChange={(v) => setPrefForm({ ...prefForm, excluded_locations: v })} />
          </div>
          <Field label="Minimum Salary Preference (LPA)" value={prefForm.min_salary_lpa} onChange={(v) => setPrefForm({ ...prefForm, min_salary_lpa: v })} />
          <Field label="Target Salary Preference (LPA)" value={prefForm.target_salary_lpa} onChange={(v) => setPrefForm({ ...prefForm, target_salary_lpa: v })} />
        </div>

        {msg && <div className="text-xs text-emerald-800 bg-emerald-50 border border-emerald-200 rounded-lg px-3 py-2">{msg}</div>}
        {err && <div className="text-xs text-red-700 bg-red-50 border border-red-200 rounded-lg px-3 py-2">{err}</div>}

        <button
          type="submit"
          disabled={saving}
          className="inline-flex items-center gap-2 px-5 py-2.5 text-sm font-medium rounded-lg bg-slate-900 text-white hover:bg-slate-800 disabled:opacity-60"
        >
          {saving && <Loader2 className="w-4 h-4 animate-spin" />}
          Save Profile & Preferences
        </button>
      </form>
    </div>
  );
}

function Field({
  label,
  value,
  onChange,
  placeholder,
}: {
  label: string;
  value: string;
  onChange: (v: string) => void;
  placeholder?: string;
}) {
  return (
    <div>
      <label className="block text-xs font-medium text-slate-700 mb-1">{label}</label>
      <input
        type="text"
        value={value}
        placeholder={placeholder}
        onChange={(e) => onChange(e.target.value)}
        className="w-full px-3 py-2 text-xs border border-slate-300 rounded-lg"
      />
    </div>
  );
}

export function CompanyWatchlistView({
  userId,
  companies,
  onRefresh,
}: {
  userId: string;
  companies: CompanyWatchlistItem[];
  onRefresh: () => Promise<void>;
}) {
  const [name, setName] = useState("");
  const [url, setUrl] = useState("");
  const [atsType, setAtsType] = useState<CompanyWatchlistItem["ats_type"]>("greenhouse");
  const [atsId, setAtsId] = useState("");
  const [hints, setHints] = useState("Bengaluru, Remote, India");
  const [saving, setSaving] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  async function addCompany(e: React.FormEvent) {
    e.preventDefault();
    setSaving(true);
    setErr(null);
    setMsg(null);
    try {
      const supabase = createClient();
      const { error } = await supabase.from("company_watchlist").upsert(
        {
          owner_id: userId,
          company_name: name.trim(),
          career_url: url.trim(),
          ats_type: atsType,
          ats_identifier: atsId.trim() || null,
          location_hints: hints.split(",").map((s) => s.trim()).filter(Boolean),
          active: true,
        },
        { onConflict: "owner_id,company_name" }
      );
      if (error) throw error;
      setName("");
      setUrl("");
      setAtsId("");
      setMsg("Company added to watchlist.");
      await onRefresh();
    } catch (error) {
      setErr(error instanceof Error ? error.message : "Could not add company");
    } finally {
      setSaving(false);
    }
  }

  async function seedVerifiedPresets() {
    setSaving(true);
    setErr(null);
    setMsg(null);
    try {
      const supabase = createClient();
      const rows = VERIFIED_PRESETS.map((p) => ({ ...p, owner_id: userId, active: true }));
      const { error } = await supabase
        .from("company_watchlist")
        .upsert(rows, { onConflict: "owner_id,company_name" });
      if (error) throw error;
      setMsg("Added 5 verified real public ATS boards (Razorpay, Paytm, Stripe, Databricks, Coinbase).");
      await onRefresh();
    } catch (error) {
      setErr(error instanceof Error ? error.message : "Failed to seed presets");
    } finally {
      setSaving(false);
    }
  }

  async function toggleActive(item: CompanyWatchlistItem) {
    const supabase = createClient();
    await supabase
      .from("company_watchlist")
      .update({ active: !item.active })
      .eq("id", item.id);
    await onRefresh();
  }

  async function removeCompany(id: string) {
    const supabase = createClient();
    await supabase.from("company_watchlist").delete().eq("id", id);
    await onRefresh();
  }

  return (
    <div className="space-y-6 max-w-4xl">
      <div className="bg-white border border-slate-200 rounded-xl p-5 flex flex-wrap items-center justify-between gap-4">
        <div>
          <h3 className="text-sm font-semibold text-slate-900">Company Career Watchlist</h3>
          <p className="text-xs text-slate-500 mt-0.5">
            Track official employer career pages (Greenhouse, Lever, Ashby, SmartRecruiters, RSS, JSON-LD).
            Official listings take priority when reconciling conflicting experience requirements.
          </p>
        </div>
        <button
          type="button"
          disabled={saving}
          onClick={seedVerifiedPresets}
          className="inline-flex items-center gap-1.5 px-3.5 py-2 text-xs font-medium rounded-lg bg-brand-600 text-white hover:bg-brand-700 disabled:opacity-60"
        >
          <CheckCircle2 className="w-3.5 h-3.5" />
          Add 5 Verified ATS Boards
        </button>
      </div>

      <form onSubmit={addCompany} className="bg-white border border-slate-200 rounded-xl p-5 space-y-4">
        <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
          Add Company Manually
        </h4>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <Field label="Company Name" value={name} onChange={setName} placeholder="e.g. Razorpay" />
          <Field label="Career Page URL" value={url} onChange={setUrl} placeholder="https://boards.greenhouse.io/..." />
          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">Feed / ATS Type</label>
            <select
              value={atsType}
              onChange={(e) => setAtsType(e.target.value as CompanyWatchlistItem["ats_type"])}
              className="w-full px-3 py-2 text-xs border border-slate-300 rounded-lg bg-white"
            >
              <option value="greenhouse">Greenhouse (Public API)</option>
              <option value="lever">Lever (Public API)</option>
              <option value="ashby">Ashby (Public API)</option>
              <option value="smartrecruiters">SmartRecruiters (Public API)</option>
              <option value="rss">RSS / Atom Feed</option>
              <option value="custom_html">Career Page (JSON-LD)</option>
              <option value="manual">Manual Reference Only</option>
            </select>
          </div>
          <Field label="ATS Identifier / Slug (optional)" value={atsId} onChange={setAtsId} placeholder="e.g. razorpaysoftwareprivatelimited" />
          <div className="sm:col-span-2">
            <Field label="Location Hints" value={hints} onChange={setHints} />
          </div>
        </div>
        {msg && <div className="text-xs text-emerald-700">{msg}</div>}
        {err && <div className="text-xs text-red-700">{err}</div>}
        <button
          type="submit"
          disabled={saving || !name || !url}
          className="inline-flex items-center gap-1.5 px-4 py-2 text-xs font-medium rounded-lg bg-slate-900 text-white hover:bg-slate-800 disabled:opacity-50"
        >
          <Plus className="w-3.5 h-3.5" /> Add Company
        </button>
      </form>

      <div className="bg-white border border-slate-200 rounded-xl divide-y divide-slate-100">
        {companies.length === 0 ? (
          <div className="p-8 text-center text-xs text-slate-500">
            No companies tracked yet. Click &ldquo;Add 5 Verified ATS Boards&rdquo; above or add your target companies manually.
          </div>
        ) : (
          companies.map((c) => {
            const href = safeExternalUrl(c.career_url);
            return (
              <div key={c.id} className="p-4 flex flex-wrap items-center justify-between gap-3">
                <div className="min-w-0">
                  <div className="flex items-center gap-2">
                    <Building2 className="w-4 h-4 text-slate-400" />
                    <span className="text-sm font-semibold text-slate-900">{c.company_name}</span>
                    <span className="px-2 py-0.5 rounded-full bg-slate-100 text-slate-700 text-[10px] font-medium uppercase">
                      {c.ats_type}
                    </span>
                    {!c.active && (
                      <span className="px-2 py-0.5 rounded-full bg-amber-50 text-amber-700 text-[10px] font-medium">
                        Paused
                      </span>
                    )}
                  </div>
                  <div className="text-xs text-slate-500 mt-0.5 truncate max-w-lg">
                    {href ? (
                      <a href={href} target="_blank" rel="noopener noreferrer" className="hover:underline inline-flex items-center gap-1">
                        {c.career_url} <ExternalLink className="w-3 h-3" />
                      </a>
                    ) : (
                      c.career_url
                    )}
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => toggleActive(c)}
                    className="px-3 py-1.5 text-xs rounded-lg border border-slate-200 hover:bg-slate-50"
                  >
                    {c.active ? "Pause" : "Resume"}
                  </button>
                  <button
                    type="button"
                    onClick={() => removeCompany(c.id)}
                    className="p-1.5 text-slate-400 hover:text-rose-600 rounded-lg hover:bg-rose-50"
                    aria-label="Delete company"
                  >
                    <Trash2 className="w-4 h-4" />
                  </button>
                </div>
              </div>
            );
          })
        )}
      </div>
    </div>
  );
}
