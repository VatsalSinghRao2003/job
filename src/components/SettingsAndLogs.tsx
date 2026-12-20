"use client";

import { useState } from "react";
import {
  CheckCircle2,
  Loader2,
  Play,
  Send,
  Upload,
  AlertCircle,
  Clock,
} from "lucide-react";
import type { CandidatePreferences, Profile, ScoreWeights, SourceRun } from "@/lib/types";
import { formatDateTimeIST } from "@/lib/utils";

interface SearchSettingsProps {
  profile: Profile | null;
  preferences: CandidatePreferences | null;
  onSavePreferences: (patch: Partial<CandidatePreferences>) => Promise<void>;
  onSaveTelegram: (chatId: string, enabled: boolean) => Promise<void>;
  onJobsImported: () => Promise<void>;
}

const DEFAULT_WEIGHTS: ScoreWeights = {
  skills: 35,
  role: 20,
  experience: 15,
  location: 10,
  salary: 10,
  freshness: 10,
};

export function SearchSettingsView({
  profile,
  preferences,
  onSavePreferences,
  onSaveTelegram,
  onJobsImported,
}: SearchSettingsProps) {
  const [weights, setWeights] = useState<ScoreWeights>(
    preferences?.score_weights || DEFAULT_WEIGHTS
  );
  const [relaxedMode, setRelaxedMode] = useState<boolean>(
    preferences?.relaxed_eligibility_mode ?? true
  );
  const [keywords, setKeywords] = useState(
    (preferences?.search_keywords || []).join(", ")
  );
  const [phrases, setPhrases] = useState(
    (preferences?.recruiter_search_phrases || []).join("\n")
  );
  const [telegramChatId, setTelegramChatId] = useState(
    profile?.telegram_chat_id || ""
  );
  const [telegramEnabled, setTelegramEnabled] = useState(
    Boolean(profile?.telegram_enabled)
  );
  const [saving, setSaving] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  // CSV / JSON import state
  const [importing, setImporting] = useState(false);
  const [importMsg, setImportMsg] = useState<string | null>(null);

  const weightTotal = Object.values(weights).reduce((a, b) => a + Number(b || 0), 0);

  async function saveAll() {
    setSaving(true);
    setMsg(null);
    setErr(null);
    try {
      await onSavePreferences({
        relaxed_eligibility_mode: relaxedMode,
        score_weights: weights,
        search_keywords: keywords.split(",").map((s) => s.trim()).filter(Boolean),
        recruiter_search_phrases: phrases.split("\n").map((s) => s.trim()).filter(Boolean),
      });
      await onSaveTelegram(telegramChatId.trim(), telegramEnabled);
      setMsg("Settings saved.");
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Failed to save settings");
    } finally {
      setSaving(false);
    }
  }

  async function testTelegram() {
    setMsg(null);
    setErr(null);
    const res = await fetch("/api/notifications/test", { method: "POST" });
    const json = await res.json();
    if (!res.ok) setErr(json.error || "Telegram test failed");
    else setMsg(json.message || "Test sent!");
  }

  async function handleFileUpload(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    setImporting(true);
    setImportMsg(null);
    setErr(null);
    try {
      const text = await file.text();
      let jobs: Record<string, unknown>[] = [];
      if (file.name.toLowerCase().endsWith(".json")) {
        const parsed = JSON.parse(text);
        jobs = Array.isArray(parsed) ? parsed : parsed.jobs || [];
      } else {
        // Basic RFC-compliant CSV line parser
        const lines = text.split(/\r?\n/).filter((l) => l.trim());
        if (lines.length < 2) throw new Error("CSV must include a header row and at least 1 data row.");
        const parseLine = (line: string) => {
          const cols: string[] = [];
          let cur = "";
          let inQ = false;
          for (let i = 0; i < line.length; i++) {
            const ch = line[i];
            if (ch === '"') {
              if (inQ && line[i + 1] === '"') { cur += '"'; i++; }
              else inQ = !inQ;
            } else if (ch === "," && !inQ) {
              cols.push(cur.trim()); cur = "";
            } else cur += ch;
          }
          cols.push(cur.trim());
          return cols;
        };
        const headers = parseLine(lines[0]).map((h) => h.toLowerCase());
        jobs = lines.slice(1).map((line) => {
          const vals = parseLine(line);
          const obj: Record<string, unknown> = {};
          headers.forEach((h, i) => { obj[h] = vals[i] || ""; });
          return {
            title: obj.title || obj.job_title || obj.role || "",
            company: obj.company || obj.company_name || "",
            location: obj.location || obj.city || null,
            experience_text: obj.experience || obj.experience_text || null,
            salary_text: obj.salary || obj.salary_text || null,
            description: obj.description || obj.jd || null,
            job_url: obj.job_url || obj.url || obj.link || "",
            application_url: obj.application_url || obj.naukri_url || obj.apply_url || null,
            source_name: obj.source || obj.source_name || "csv_import",
            posted_at: obj.posted_at || obj.posted_date || null,
            skills: String(obj.skills || "").split(/[;,]/).map((s) => s.trim()).filter(Boolean),
          };
        });
      }

      const res = await fetch("/api/jobs/import", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ jobs }),
      });
      const json = await res.json();
      if (!res.ok) throw new Error(json.error || "Import failed");
      setImportMsg(
        `Imported ${json.created} new job(s), merged ${json.merged} duplicate(s)${json.errors ? `, ${json.errors} skipped` : ""}.`
      );
      await onJobsImported();
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Could not import file");
    } finally {
      setImporting(false);
      e.target.value = "";
    }
  }

  return (
    <div className="space-y-6 max-w-4xl">
      {/* Connector setup status */}
      <section className="bg-white border border-slate-200 rounded-xl p-5">
        <h3 className="text-sm font-semibold text-slate-900 mb-1">
          Source Connector Architecture & Setup Status
        </h3>
        <p className="text-xs text-slate-500 mb-4">
          Each connector is isolated and compliant. No logins, CAPTCHAs, or anti-bot protections are bypassed.
        </p>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
          <ConnectorCard
            name="Company Career Pages (ATS APIs)"
            status="Active (Public APIs)"
            ok
            detail="Supports official public feeds for Greenhouse, Lever, Ashby, SmartRecruiters, RSS, and JSON-LD. Manage companies in Company Watchlist."
          />
          <ConnectorCard
            name="Naukri.com (Job Alert Email IMAP)"
            status="Requires Email App Password"
            detail="Forward official Naukri job alerts to Gmail and add ALERT_IMAP_USER / ALERT_IMAP_PASSWORD in GitHub Secrets. Never store your Naukri password."
          />
          <ConnectorCard
            name="AmbitionBox"
            status="Bot-Protected (CSV Fallback Ready)"
            detail="Automated HTTP access is blocked by bot protection. Export listings as CSV/JSON below — exact Naukri links are preserved automatically."
          />
          <ConnectorCard
            name="LinkedIn Public Hiring Posts"
            status="RSS / Quick-Paste Mode"
            detail="Logged-in scraping is disabled for compliance. Add LINKEDIN_PUBLIC_RSS_FEEDS in GitHub Secrets or use the Recruiter Posts quick-paste tool."
          />
          <ConnectorCard
            name="Indeed"
            status="Feed / CSV Required"
            detail="Direct search scraping is blocked. Add permitted INDEED_PUBLIC_RSS_FEEDS in GitHub Secrets or import CSV exports."
          />
          <ConnectorCard
            name="CSV / JSON Manual Import"
            status="Active"
            ok
            detail="Upload exported listings from any job board directly below."
          />
        </div>
      </section>

      {/* CSV/JSON import */}
      <section className="bg-white border border-slate-200 rounded-xl p-5">
        <h3 className="text-sm font-semibold text-slate-900 mb-1">Import Jobs (CSV or JSON)</h3>
        <p className="text-xs text-slate-500 mb-3">
          Columns: <code>title, company, location, experience, salary, skills, job_url, application_url, source, posted_at</code>.
          Duplicates and conflicting source requirements are detected automatically.
        </p>
        <label className="inline-flex items-center gap-2 px-4 py-2 text-xs font-medium rounded-lg border border-slate-300 bg-slate-50 hover:bg-slate-100 cursor-pointer">
          {importing ? <Loader2 className="w-4 h-4 animate-spin" /> : <Upload className="w-4 h-4" />}
          {importing ? "Importing..." : "Upload CSV / JSON File"}
          <input type="file" accept=".csv,.json" className="hidden" onChange={handleFileUpload} />
        </label>
        {importMsg && (
          <p className="mt-2 text-xs text-emerald-700 font-medium">{importMsg}</p>
        )}
      </section>

      {/* Matching Weights & Relaxed Eligibility */}
      <section className="bg-white border border-slate-200 rounded-xl p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="text-sm font-semibold text-slate-900">Matching & Scoring Weights</h3>
            <p className="text-xs text-slate-500">
              Weights are normalized automatically by the pipeline (current sum: {weightTotal}).
            </p>
          </div>
          <label className="inline-flex items-center gap-2 text-xs font-medium text-slate-800 cursor-pointer">
            <input
              type="checkbox"
              checked={relaxedMode}
              onChange={(e) => setRelaxedMode(e.target.checked)}
              className="rounded border-slate-300 text-brand-600"
            />
            RELAXED_ELIGIBILITY_MODE = {relaxedMode ? "TRUE" : "FALSE"}
          </label>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 gap-4">
          {(Object.keys(DEFAULT_WEIGHTS) as (keyof ScoreWeights)[]).map((key) => (
            <div key={key} className="space-y-1">
              <div className="flex justify-between text-xs">
                <span className="capitalize text-slate-700">{key}</span>
                <span className="font-semibold tabular-nums">{weights[key]}</span>
              </div>
              <input
                type="range"
                min={0}
                max={60}
                value={weights[key]}
                onChange={(e) =>
                  setWeights((prev) => ({ ...prev, [key]: Number(e.target.value) }))
                }
                className="w-full accent-brand-600"
              />
            </div>
          ))}
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4 pt-2">
          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">
              Search Keywords (comma-separated)
            </label>
            <input
              value={keywords}
              onChange={(e) => setKeywords(e.target.value)}
              className="w-full px-3 py-2 text-xs border border-slate-300 rounded-lg"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">
              Recruiter Post Search Phrases (one per line)
            </label>
            <textarea
              rows={4}
              value={phrases}
              onChange={(e) => setPhrases(e.target.value)}
              className="w-full px-3 py-2 text-xs border border-slate-300 rounded-lg"
            />
          </div>
        </div>
      </section>

      {/* Telegram Notifications */}
      <section className="bg-white border border-slate-200 rounded-xl p-5 space-y-4">
        <h3 className="text-sm font-semibold text-slate-900">
          Telegram Bot Notifications (Optional, Free)
        </h3>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">
              Telegram Chat ID
            </label>
            <input
              value={telegramChatId}
              onChange={(e) => setTelegramChatId(e.target.value)}
              placeholder="e.g. 123456789"
              className="w-full px-3 py-2 text-xs border border-slate-300 rounded-lg"
            />
          </div>
          <div className="flex items-end gap-3">
            <label className="inline-flex items-center gap-2 text-xs text-slate-800 pb-2 cursor-pointer">
              <input
                type="checkbox"
                checked={telegramEnabled}
                onChange={(e) => setTelegramEnabled(e.target.checked)}
                className="rounded border-slate-300 text-brand-600"
              />
              Enable Daily Summary Alerts
            </label>
            <button
              type="button"
              onClick={testTelegram}
              className="inline-flex items-center gap-1.5 px-3 py-2 text-xs font-medium rounded-lg border border-slate-300 hover:bg-slate-50"
            >
              <Send className="w-3.5 h-3.5" />
              Send Test
            </button>
          </div>
        </div>
      </section>

      {msg && (
        <div className="text-xs text-emerald-800 bg-emerald-50 border border-emerald-200 rounded-lg px-3 py-2">
          {msg}
        </div>
      )}
      {err && (
        <div className="text-xs text-red-700 bg-red-50 border border-red-200 rounded-lg px-3 py-2">
          {err}
        </div>
      )}

      <button
        type="button"
        disabled={saving}
        onClick={saveAll}
        className="inline-flex items-center gap-2 px-5 py-2.5 text-sm font-medium rounded-lg bg-slate-900 text-white hover:bg-slate-800 disabled:opacity-60"
      >
        {saving && <Loader2 className="w-4 h-4 animate-spin" />}
        Save Search & Notification Settings
      </button>
    </div>
  );
}

function ConnectorCard({
  name,
  status,
  detail,
  ok = false,
}: {
  name: string;
  status: string;
  detail: string;
  ok?: boolean;
}) {
  return (
    <div className="p-3.5 rounded-lg border border-slate-200 bg-slate-50/60">
      <div className="flex items-center justify-between gap-2 mb-1">
        <span className="font-semibold text-slate-900">{name}</span>
        <span
          className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-medium border ${
            ok
              ? "bg-emerald-50 text-emerald-700 border-emerald-200"
              : "bg-amber-50 text-amber-800 border-amber-200"
          }`}
        >
          {ok ? <CheckCircle2 className="w-3 h-3" /> : <AlertCircle className="w-3 h-3" />}
          {status}
        </span>
      </div>
      <p className="text-[11px] text-slate-600 leading-relaxed">{detail}</p>
    </div>
  );
}

export function AutomationLogsView({
  sourceRuns,
  triggering,
  onTrigger,
  triggerMessage,
}: {
  sourceRuns: SourceRun[];
  triggering: boolean;
  onTrigger: () => void;
  triggerMessage: string | null;
}) {
  const lastSuccess = sourceRuns.find((r) => r.status === "success" || r.status === "partial");

  return (
    <div className="space-y-5">
      <div className="bg-white border border-slate-200 rounded-xl p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h3 className="text-sm font-semibold text-slate-900">
            Daily Cloud Automation Pipeline (GitHub Actions)
          </h3>
          <p className="text-xs text-slate-600 mt-1">
            Schedule: Daily at <strong>08:00 Asia/Kolkata</strong> (<code>30 2 * * *</code> UTC).
            GitHub Actions cron may start slightly after the scheduled minute — actual execution
            timestamps are recorded below.
          </p>
          <p className="text-xs text-slate-500 mt-1 inline-flex items-center gap-1">
            <Clock className="w-3.5 h-3.5" />
            Last successful run:{" "}
            {lastSuccess ? formatDateTimeIST(lastSuccess.finished_at || lastSuccess.started_at) : "None yet"}
          </p>
        </div>
        <button
          type="button"
          disabled={triggering}
          onClick={onTrigger}
          className="inline-flex items-center justify-center gap-2 px-4 py-2.5 text-xs font-medium rounded-lg bg-brand-600 text-white hover:bg-brand-700 disabled:opacity-60 shrink-0"
        >
          {triggering ? <Loader2 className="w-4 h-4 animate-spin" /> : <Play className="w-4 h-4" />}
          Run Job Search Now
        </button>
      </div>

      {triggerMessage && (
        <div className="text-xs bg-slate-900 text-white rounded-xl px-4 py-3">
          {triggerMessage}
        </div>
      )}

      <div className="bg-white border border-slate-200 rounded-xl overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50 border-b border-slate-200 text-slate-600">
              <tr>
                <th className="px-4 py-3 font-medium">Started (IST)</th>
                <th className="px-4 py-3 font-medium">Source</th>
                <th className="px-4 py-3 font-medium">Trigger</th>
                <th className="px-4 py-3 font-medium">Status</th>
                <th className="px-4 py-3 font-medium text-right">Fetched</th>
                <th className="px-4 py-3 font-medium text-right">New</th>
                <th className="px-4 py-3 font-medium text-right">Merged</th>
                <th className="px-4 py-3 font-medium text-right">Conflicts</th>
                <th className="px-4 py-3 font-medium">Notes / Error</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {sourceRuns.length === 0 ? (
                <tr>
                  <td colSpan={9} className="px-4 py-10 text-center text-slate-500">
                    No pipeline runs recorded yet. Configure GitHub Actions Secrets and run the daily workflow to see live execution logs.
                  </td>
                </tr>
              ) : (
                sourceRuns.map((run) => {
                  const statusTone =
                    run.status === "success"
                      ? "bg-emerald-50 text-emerald-700 border-emerald-200"
                      : run.status === "partial"
                        ? "bg-amber-50 text-amber-800 border-amber-200"
                        : run.status === "unavailable"
                          ? "bg-slate-100 text-slate-700 border-slate-200"
                          : "bg-rose-50 text-rose-700 border-rose-200";
                  return (
                    <tr key={run.id} className="hover:bg-slate-50/70">
                      <td className="px-4 py-2.5 whitespace-nowrap text-slate-700">
                        {formatDateTimeIST(run.started_at)}
                      </td>
                      <td className="px-4 py-2.5 font-medium text-slate-900">
                        {run.source_name}
                      </td>
                      <td className="px-4 py-2.5 capitalize text-slate-600">
                        {run.trigger_type}
                      </td>
                      <td className="px-4 py-2.5">
                        <span className={`px-2 py-0.5 rounded-full border text-[11px] font-medium ${statusTone}`}>
                          {run.status}
                        </span>
                      </td>
                      <td className="px-4 py-2.5 text-right tabular-nums">{run.jobs_fetched}</td>
                      <td className="px-4 py-2.5 text-right tabular-nums font-medium text-emerald-700">{run.jobs_new}</td>
                      <td className="px-4 py-2.5 text-right tabular-nums">{run.duplicates_merged}</td>
                      <td className="px-4 py-2.5 text-right tabular-nums">{run.conflicts_detected}</td>
                      <td className="px-4 py-2.5 text-slate-500 max-w-xs truncate" title={run.error_message || ""}>
                        {run.error_message || "—"}
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
