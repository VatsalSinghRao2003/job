"use client";

import { useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import {
  Activity,
  Bookmark,
  Briefcase,
  Building2,
  ClipboardCheck,
  Clock,
  FileText,
  LayoutDashboard,
  Loader2,
  LogOut,
  Menu,
  Play,
  Plus,
  Search,
  Settings,
  Sparkles,
  User,
  Users,
  X,
} from "lucide-react";
import type {
  ApplicationRecord,
  ApplicationStatus,
  CandidatePreferences,
  CandidateSkill,
  CompanyWatchlistItem,
  Job,
  Profile,
  SourceRun,
} from "@/lib/types";
import { APPLICATION_STATUSES } from "@/lib/types";
import { createClient } from "@/lib/supabase/client";
import { calculateExperience, getFreshnessCategory } from "@/lib/utils";
import { JobCard } from "./JobCard";
import { JobDetailModal } from "./JobDetailModal";
import { ApplicationPrepModal } from "./ApplicationPrepModal";
import { AutomationLogsView, SearchSettingsView } from "./SettingsAndLogs";
import { CandidateProfileView, CompanyWatchlistView } from "./ProfileAndWatchlist";

type NavKey =
  | "dashboard"
  | "all_jobs"
  | "just_posted"
  | "best_matches"
  | "recruiter_posts"
  | "saved_jobs"
  | "applications"
  | "watchlist"
  | "profile"
  | "settings"
  | "logs";

const NAV_ITEMS: { key: NavKey; label: string; icon: React.ComponentType<{ className?: string }> }[] = [
  { key: "dashboard", label: "Dashboard", icon: LayoutDashboard },
  { key: "all_jobs", label: "All Jobs", icon: Briefcase },
  { key: "just_posted", label: "Just Posted", icon: Clock },
  { key: "best_matches", label: "Best Matches", icon: Sparkles },
  { key: "recruiter_posts", label: "Recruiter Posts", icon: Users },
  { key: "saved_jobs", label: "Saved Jobs", icon: Bookmark },
  { key: "applications", label: "Applications", icon: ClipboardCheck },
  { key: "watchlist", label: "Company Watchlist", icon: Building2 },
  { key: "profile", label: "Candidate Profile", icon: User },
  { key: "settings", label: "Search Settings", icon: Settings },
  { key: "logs", label: "Automation Logs", icon: Activity },
];

const PAGE_SIZE = 15;

export interface InitialDashboardData {
  userId: string;
  userEmail: string;
  profile: Profile | null;
  skills: CandidateSkill[];
  preferences: CandidatePreferences | null;
  jobs: Job[];
  savedJobIds: string[];
  applications: ApplicationRecord[];
  sourceRuns: SourceRun[];
  companies: CompanyWatchlistItem[];
}

export function DashboardClient({ initial }: { initial: InitialDashboardData }) {
  const router = useRouter();
  const [activeNav, setActiveNav] = useState<NavKey>("dashboard");
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  const [profile, setProfile] = useState<Profile | null>(initial.profile);
  const [skills, setSkills] = useState<CandidateSkill[]>(initial.skills);
  const [preferences, setPreferences] = useState<CandidatePreferences | null>(initial.preferences);
  const [jobs, setJobs] = useState<Job[]>(initial.jobs);
  const [savedIds, setSavedIds] = useState<Set<string>>(new Set(initial.savedJobIds));
  const [applications, setApplications] = useState<ApplicationRecord[]>(initial.applications);
  const [sourceRuns, setSourceRuns] = useState<SourceRun[]>(initial.sourceRuns);
  const [companies, setCompanies] = useState<CompanyWatchlistItem[]>(initial.companies);

  // Modals
  const [viewingJob, setViewingJob] = useState<Job | null>(null);
  const [prepJob, setPrepJob] = useState<Job | null>(null);

  // Manual pipeline trigger
  const [triggering, setTriggering] = useState(false);
  const [triggerMessage, setTriggerMessage] = useState<string | null>(null);

  // Filters & sorting
  const [searchQuery, setSearchQuery] = useState("");
  const [filterLocation, setFilterLocation] = useState("");
  const [filterSource, setFilterSource] = useState("");
  const [filterStatus, setFilterStatus] = useState("");
  const [filterExpCat, setFilterExpCat] = useState("");
  const [filterPosted, setFilterPosted] = useState("");
  const [filterMinScore, setFilterMinScore] = useState(0);
  const [filterSkill, setFilterSkill] = useState("");
  const [sortBy, setSortBy] = useState<"newest" | "match" | "salary" | "company">("match");
  const [freshTab, setFreshTab] = useState<"all" | "last_3h" | "last_24h" | "last_3d" | "last_7d" | "older" | "unknown">("all");
  const [page, setPage] = useState(1);

  // Recruiter post quick-paste form
  const [rpText, setRpText] = useState("");
  const [rpUrl, setRpUrl] = useState("");
  const [rpPoster, setRpPoster] = useState("");
  const [rpCompany, setRpCompany] = useState("");
  const [rpSaving, setRpSaving] = useState(false);
  const [rpMsg, setRpMsg] = useState<string | null>(null);

  const liveExp = calculateExperience(profile?.employment_start_date);

  const appByJobId = useMemo(() => {
    const map = new Map<string, ApplicationRecord>();
    for (const a of applications) map.set(a.job_id, a);
    return map;
  }, [applications]);

  async function refreshAll() {
    const supabase = createClient();
    const [pRes, skRes, prRes, jRes, svRes, apRes, srRes, cwRes] = await Promise.all([
      supabase.from("profiles").select("*").eq("user_id", initial.userId).maybeSingle(),
      supabase.from("candidate_skills").select("*").eq("owner_id", initial.userId).order("category"),
      supabase.from("candidate_preferences").select("*").eq("owner_id", initial.userId).maybeSingle(),
      supabase
        .from("jobs")
        .select("*, job_sources(*), job_source_observations(*), job_matches(*)")
        .eq("owner_id", initial.userId)
        .order("match_score", { ascending: false })
        .limit(500),
      supabase.from("saved_jobs").select("job_id").eq("owner_id", initial.userId),
      supabase.from("applications").select("*, jobs(*)").eq("owner_id", initial.userId).order("updated_at", { ascending: false }),
      supabase.from("source_runs").select("*").eq("owner_id", initial.userId).order("started_at", { ascending: false }).limit(100),
      supabase.from("company_watchlist").select("*").eq("owner_id", initial.userId).order("company_name"),
    ]);
    if (pRes.data) setProfile(pRes.data as Profile);
    if (skRes.data) setSkills(skRes.data as CandidateSkill[]);
    if (prRes.data) setPreferences(prRes.data as CandidatePreferences);
    if (jRes.data) setJobs(jRes.data as Job[]);
    if (svRes.data) setSavedIds(new Set(svRes.data.map((r: { job_id: string }) => r.job_id)));
    if (apRes.data) setApplications(apRes.data as ApplicationRecord[]);
    if (srRes.data) setSourceRuns(srRes.data as SourceRun[]);
    if (cwRes.data) setCompanies(cwRes.data as CompanyWatchlistItem[]);
  }

  async function handleLogout() {
    const supabase = createClient();
    await supabase.auth.signOut();
    router.push("/login");
    router.refresh();
  }

  async function handleTriggerPipeline() {
    setTriggering(true);
    setTriggerMessage(null);
    try {
      const res = await fetch("/api/pipeline/trigger", { method: "POST" });
      const json = await res.json();
      setTriggerMessage(res.ok ? json.message : json.error || "Trigger failed");
    } catch (e) {
      setTriggerMessage(e instanceof Error ? e.message : "Network error");
    } finally {
      setTriggering(false);
    }
  }

  async function handleToggleSave(job: Job) {
    const supabase = createClient();
    const currentlySaved = savedIds.has(job.id);
    if (currentlySaved) {
      await supabase.from("saved_jobs").delete().eq("owner_id", initial.userId).eq("job_id", job.id);
      setSavedIds((prev) => {
        const next = new Set(prev);
        next.delete(job.id);
        return next;
      });
    } else {
      await supabase.from("saved_jobs").upsert(
        { owner_id: initial.userId, job_id: job.id },
        { onConflict: "owner_id,job_id" }
      );
      setSavedIds((prev) => new Set(prev).add(job.id));
    }
  }

  async function handleShortlist(job: Job) {
    const res = await fetch("/api/applications", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ job_id: job.id, status: "Shortlisted", note: "Shortlisted from job card" }),
    });
    if (res.ok) {
      setJobs((prev) => prev.map((j) => (j.id === job.id ? { ...j, status: "Shortlisted" } : j)));
      await refreshAll();
    }
  }

  async function handleSavePreferences(patch: Partial<CandidatePreferences>) {
    if (!preferences?.id) return;
    const supabase = createClient();
    const { error } = await supabase.from("candidate_preferences").update(patch).eq("id", preferences.id);
    if (error) throw error;
    await refreshAll();
  }

  async function handleSaveTelegram(chatId: string, enabled: boolean) {
    const supabase = createClient();
    const { error } = await supabase
      .from("profiles")
      .update({ telegram_chat_id: chatId || null, telegram_enabled: enabled })
      .eq("user_id", initial.userId);
    if (error) throw error;
    await refreshAll();
  }

  async function handleRecruiterPostSubmit(e: React.FormEvent) {
    e.preventDefault();
    setRpSaving(true);
    setRpMsg(null);
    try {
      const res = await fetch("/api/jobs/import", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          mode: "recruiter_post",
          text: rpText,
          post_url: rpUrl,
          poster_name: rpPoster || null,
          company: rpCompany || null,
          shared_at: new Date().toISOString(),
        }),
      });
      const json = await res.json();
      if (!res.ok) {
        setRpMsg(`Error: ${json.error || "Could not parse post"}`);
        return;
      }
      setRpText("");
      setRpUrl("");
      setRpPoster("");
      setRpCompany("");
      setRpMsg(`Saved recruiter post (${json.created} new, ${json.merged} merged).`);
      await refreshAll();
    } finally {
      setRpSaving(false);
    }
  }

  // Derived KPI stats
  const stats = useMemo(() => {
    const todayIso = new Date().toISOString().slice(0, 10);
    const newToday = jobs.filter((j) => j.discovered_at?.slice(0, 10) === todayIso).length;
    const fresh24h = jobs.filter((j) => getFreshnessCategory(j.posted_at, j.shared_at).isFresh).length;
    const highMatch = jobs.filter((j) => j.match_score >= 75).length;
    const applied = applications.filter((a) => a.status === "Applied").length;
    const interviews = applications.filter((a) => a.status === "Interview").length;
    const conflicts = jobs.filter((j) => j.has_experience_conflict).length;
    return {
      total: jobs.length,
      newToday,
      fresh24h,
      highMatch,
      saved: savedIds.size,
      applied,
      interviews,
      conflicts,
    };
  }, [jobs, applications, savedIds]);

  const uniqueSources = useMemo(
    () => Array.from(new Set(jobs.map((j) => j.source))).sort(),
    [jobs]
  );

  // Filtered & sorted jobs list
  const filteredJobs = useMemo(() => {
    let list = jobs;

    if (activeNav === "just_posted") {
      if (freshTab !== "all") {
        list = list.filter((j) => getFreshnessCategory(j.posted_at, j.shared_at).category === freshTab);
      }
    } else if (activeNav === "best_matches") {
      list = list.filter((j) => j.match_score >= 55);
    } else if (activeNav === "recruiter_posts") {
      list = list.filter((j) => j.is_recruiter_post);
    } else if (activeNav === "saved_jobs") {
      list = list.filter((j) => savedIds.has(j.id));
    }

    if (searchQuery.trim()) {
      const q = searchQuery.toLowerCase();
      list = list.filter(
        (j) =>
          j.title.toLowerCase().includes(q) ||
          j.company.toLowerCase().includes(q) ||
          (j.description || "").toLowerCase().includes(q)
      );
    }
    if (filterLocation.trim()) {
      const l = filterLocation.toLowerCase();
      list = list.filter((j) => (j.location || "").toLowerCase().includes(l));
    }
    if (filterSource) list = list.filter((j) => j.source === filterSource);
    if (filterStatus) list = list.filter((j) => j.status === filterStatus);
    if (filterExpCat) list = list.filter((j) => j.experience_category === filterExpCat);
    if (filterPosted) {
      list = list.filter((j) => getFreshnessCategory(j.posted_at, j.shared_at).category === filterPosted);
    }
    if (filterMinScore > 0) list = list.filter((j) => j.match_score >= filterMinScore);
    if (filterSkill.trim()) {
      const sk = filterSkill.toLowerCase();
      list = list.filter((j) => j.skills.some((s) => s.toLowerCase().includes(sk)));
    }

    const sorted = [...list];
    if (activeNav === "just_posted" || sortBy === "newest") {
      sorted.sort((a, b) => {
        const ta = a.posted_at ? new Date(a.posted_at).getTime() : 0;
        const tb = b.posted_at ? new Date(b.posted_at).getTime() : 0;
        return tb - ta;
      });
    } else if (sortBy === "salary") {
      sorted.sort((a, b) => (b.salary_max ?? b.salary_min ?? -1) - (a.salary_max ?? a.salary_min ?? -1));
    } else if (sortBy === "company") {
      sorted.sort((a, b) => a.company.localeCompare(b.company));
    } else {
      sorted.sort((a, b) => b.match_score - a.match_score);
    }
    return sorted;
  }, [
    jobs,
    activeNav,
    freshTab,
    savedIds,
    searchQuery,
    filterLocation,
    filterSource,
    filterStatus,
    filterExpCat,
    filterPosted,
    filterMinScore,
    filterSkill,
    sortBy,
  ]);

  const totalPages = Math.max(1, Math.ceil(filteredJobs.length / PAGE_SIZE));
  const pagedJobs = filteredJobs.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE);

  const isJobListView = ["all_jobs", "just_posted", "best_matches", "recruiter_posts", "saved_jobs"].includes(activeNav);

  return (
    <div className="min-h-screen flex bg-slate-50">
      {/* Mobile Sidebar Backdrop */}
      {mobileMenuOpen && (
        <div
          className="fixed inset-0 z-40 bg-slate-900/40 lg:hidden"
          onClick={() => setMobileMenuOpen(false)}
        />
      )}

      {/* Sidebar */}
      <aside
        className={`fixed inset-y-0 left-0 z-50 w-64 bg-white border-r border-slate-200 flex flex-col transform transition-transform duration-200 lg:static lg:translate-x-0 ${
          mobileMenuOpen ? "translate-x-0" : "-translate-x-full"
        }`}
      >
        <div className="px-5 py-4 border-b border-slate-200 flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-lg bg-slate-900 text-white flex items-center justify-center">
              <Briefcase className="w-4 h-4" />
            </div>
            <div>
              <div className="text-sm font-semibold text-slate-900 leading-tight">JobPilot</div>
              <div className="text-[11px] text-slate-500">Cloud Job Assistant</div>
            </div>
          </div>
          <button
            type="button"
            className="lg:hidden p-1 text-slate-400"
            onClick={() => setMobileMenuOpen(false)}
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <nav className="flex-1 overflow-y-auto px-3 py-3 space-y-0.5">
          {NAV_ITEMS.map(({ key, label, icon: Icon }) => {
            const active = activeNav === key;
            return (
              <button
                key={key}
                type="button"
                onClick={() => {
                  setActiveNav(key);
                  setPage(1);
                  setMobileMenuOpen(false);
                }}
                className={`w-full flex items-center gap-2.5 px-3 py-2 rounded-lg text-xs font-medium transition-colors ${
                  active
                    ? "bg-slate-900 text-white"
                    : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
                }`}
              >
                <Icon className="w-4 h-4 shrink-0" />
                <span className="truncate">{label}</span>
                {key === "saved_jobs" && savedIds.size > 0 && (
                  <span className={`ml-auto text-[10px] px-1.5 py-0.5 rounded-full ${active ? "bg-white/20" : "bg-slate-200 text-slate-700"}`}>
                    {savedIds.size}
                  </span>
                )}
              </button>
            );
          })}
        </nav>

        <div className="p-3 border-t border-slate-200 space-y-2">
          <div className="px-3 py-2 rounded-lg bg-slate-50 border border-slate-200 text-[11px]">
            <div className="font-semibold text-slate-900 truncate">
              {profile?.full_name || "Vatsal Singh Rao"}
            </div>
            <div className="text-slate-500 truncate">
              {profile?.current_employer || "Infosys"} · {liveExp.label}
            </div>
          </div>
          <button
            type="button"
            onClick={handleLogout}
            className="w-full flex items-center justify-center gap-1.5 px-3 py-2 text-xs font-medium rounded-lg border border-slate-200 text-slate-600 hover:bg-slate-50"
          >
            <LogOut className="w-3.5 h-3.5" />
            Sign Out
          </button>
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex-1 flex flex-col min-w-0">
        {/* Top Bar */}
        <header className="sticky top-0 z-30 bg-white/95 backdrop-blur border-b border-slate-200 px-4 sm:px-6 py-3 flex items-center justify-between gap-3">
          <div className="flex items-center gap-3 min-w-0">
            <button
              type="button"
              className="lg:hidden p-1.5 rounded-lg border border-slate-200 text-slate-600"
              onClick={() => setMobileMenuOpen(true)}
            >
              <Menu className="w-5 h-5" />
            </button>
            <h1 className="text-base sm:text-lg font-semibold text-slate-900 truncate">
              {NAV_ITEMS.find((n) => n.key === activeNav)?.label}
            </h1>
          </div>
          <button
            type="button"
            disabled={triggering}
            onClick={handleTriggerPipeline}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 text-xs font-medium rounded-lg bg-brand-600 text-white hover:bg-brand-700 disabled:opacity-60 shrink-0"
          >
            {triggering ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Play className="w-3.5 h-3.5" />}
            <span className="hidden sm:inline">Run Job Search Now</span>
            <span className="sm:hidden">Run</span>
          </button>
        </header>

        {triggerMessage && (
          <div className="mx-4 sm:mx-6 mt-3 flex items-center justify-between gap-2 text-xs bg-slate-900 text-white rounded-lg px-4 py-2.5">
            <span>{triggerMessage}</span>
            <button type="button" onClick={() => setTriggerMessage(null)} className="text-slate-400 hover:text-white">
              <X className="w-4 h-4" />
            </button>
          </div>
        )}

        <main className="flex-1 p-4 sm:p-6 max-w-7xl w-full mx-auto">
          {/* 1. DASHBOARD */}
          {activeNav === "dashboard" && (
            <div className="space-y-6">
              <div className="grid grid-cols-2 md:grid-cols-4 xl:grid-cols-7 gap-3">
                <StatCard label="Total Discovered" value={stats.total} />
                <StatCard label="New Today" value={stats.newToday} accent="text-brand-600" />
                <StatCard label="Fresh (24h)" value={stats.fresh24h} accent="text-emerald-600" />
                <StatCard label="High Match (75%+)" value={stats.highMatch} />
                <StatCard label="Saved Jobs" value={stats.saved} />
                <StatCard label="Applied" value={stats.applied} />
                <StatCard label="Interviews" value={stats.interviews} accent="text-indigo-600" />
              </div>

              {stats.conflicts > 0 && (
                <div className="bg-amber-50 border border-amber-200 rounded-xl px-4 py-3 text-xs text-amber-900">
                  <strong>{stats.conflicts} job(s)</strong> have conflicting experience requirements across sources — none were discarded. Review them in All Jobs or Best Matches.
                </div>
              )}

              {jobs.length === 0 ? (
                <div className="bg-white border border-slate-200 rounded-2xl p-8 text-center">
                  <FileText className="w-8 h-8 text-slate-300 mx-auto mb-3" />
                  <h2 className="text-base font-semibold text-slate-900">No jobs collected yet</h2>
                  <p className="text-xs text-slate-500 mt-1 max-w-md mx-auto">
                    Your database is connected and empty — zero fake jobs are pre-loaded. Add the 5 verified ATS boards in Company Watchlist, import a CSV, or run your GitHub Actions daily pipeline.
                  </p>
                  <div className="mt-5 flex flex-wrap items-center justify-center gap-2">
                    <button
                      type="button"
                      onClick={() => setActiveNav("watchlist")}
                      className="px-4 py-2 text-xs font-medium rounded-lg bg-slate-900 text-white hover:bg-slate-800"
                    >
                      Configure Company Watchlist
                    </button>
                    <button
                      type="button"
                      onClick={() => setActiveNav("settings")}
                      className="px-4 py-2 text-xs font-medium rounded-lg border border-slate-300 bg-white text-slate-700 hover:bg-slate-50"
                    >
                      Import CSV / JSON
                    </button>
                  </div>
                </div>
              ) : (
                <section className="space-y-3">
                  <div className="flex items-center justify-between">
                    <h2 className="text-sm font-semibold text-slate-900">Top Matches</h2>
                    <button
                      type="button"
                      onClick={() => setActiveNav("best_matches")}
                      className="text-xs font-medium text-brand-600 hover:underline"
                    >
                      View all →
                    </button>
                  </div>
                  {jobs.slice(0, 5).map((job) => (
                    <JobCard
                      key={job.id}
                      job={job}
                      isSaved={savedIds.has(job.id)}
                      onView={setViewingJob}
                      onToggleSave={handleToggleSave}
                      onShortlist={handleShortlist}
                      onPrepareApplication={setPrepJob}
                    />
                  ))}
                </section>
              )}
            </div>
          )}

          {/* 2-6. JOB LIST VIEWS */}
          {isJobListView && (
            <div className="space-y-4">
              {activeNav === "just_posted" && (
                <div className="flex flex-wrap gap-2">
                  {[
                    { k: "all", l: "All" },
                    { k: "last_3h", l: "Last 3 hours" },
                    { k: "last_24h", l: "Last 24 hours" },
                    { k: "last_3d", l: "Last 3 days" },
                    { k: "last_7d", l: "Last 7 days" },
                    { k: "older", l: "Older" },
                    { k: "unknown", l: "Date Unavailable" },
                  ].map((tab) => (
                    <button
                      key={tab.k}
                      type="button"
                      onClick={() => { setFreshTab(tab.k as typeof freshTab); setPage(1); }}
                      className={`px-3 py-1.5 rounded-full text-xs font-medium border transition-colors ${
                        freshTab === tab.k
                          ? "bg-slate-900 text-white border-slate-900"
                          : "bg-white text-slate-600 border-slate-200 hover:bg-slate-50"
                      }`}
                    >
                      {tab.l}
                    </button>
                  ))}
                </div>
              )}

              {activeNav === "recruiter_posts" && (
                <form onSubmit={handleRecruiterPostSubmit} className="bg-white border border-slate-200 rounded-xl p-4 space-y-3">
                  <div className="text-xs font-semibold text-slate-900">
                    Add Public LinkedIn / Recruiter Hiring Post (Compliant Quick-Paste)
                  </div>
                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
                    <input
                      required
                      value={rpUrl}
                      onChange={(e) => setRpUrl(e.target.value)}
                      placeholder="https://www.linkedin.com/posts/..."
                      className="px-3 py-2 text-xs border border-slate-300 rounded-lg"
                    />
                    <input
                      value={rpPoster}
                      onChange={(e) => setRpPoster(e.target.value)}
                      placeholder="Recruiter / poster name (optional)"
                      className="px-3 py-2 text-xs border border-slate-300 rounded-lg"
                    />
                    <input
                      value={rpCompany}
                      onChange={(e) => setRpCompany(e.target.value)}
                      placeholder="Company name (optional)"
                      className="px-3 py-2 text-xs border border-slate-300 rounded-lg"
                    />
                  </div>
                  <textarea
                    required
                    rows={3}
                    value={rpText}
                    onChange={(e) => setRpText(e.target.value)}
                    placeholder="Paste public hiring post text here (skills, experience, and apply URL are extracted automatically)..."
                    className="w-full px-3 py-2 text-xs border border-slate-300 rounded-lg"
                  />
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs text-slate-600">{rpMsg || ""}</span>
                    <button
                      type="submit"
                      disabled={rpSaving}
                      className="inline-flex items-center gap-1.5 px-3.5 py-2 text-xs font-medium rounded-lg bg-slate-900 text-white hover:bg-slate-800 disabled:opacity-50"
                    >
                      <Plus className="w-3.5 h-3.5" />
                      {rpSaving ? "Saving..." : "Parse & Save Post"}
                    </button>
                  </div>
                </form>
              )}

              {/* Filters Toolbar */}
              <div className="bg-white border border-slate-200 rounded-xl p-4 space-y-3">
                <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2.5">
                  <div className="relative">
                    <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-2.5" />
                    <input
                      value={searchQuery}
                      onChange={(e) => { setSearchQuery(e.target.value); setPage(1); }}
                      placeholder="Title, company, or keyword..."
                      className="w-full pl-8 pr-3 py-2 text-xs border border-slate-300 rounded-lg"
                    />
                  </div>
                  <input
                    value={filterLocation}
                    onChange={(e) => { setFilterLocation(e.target.value); setPage(1); }}
                    placeholder="Location (e.g. Jaipur, Remote)"
                    className="px-3 py-2 text-xs border border-slate-300 rounded-lg"
                  />
                  <input
                    value={filterSkill}
                    onChange={(e) => { setFilterSkill(e.target.value); setPage(1); }}
                    placeholder="Skill (e.g. Spring Boot)"
                    className="px-3 py-2 text-xs border border-slate-300 rounded-lg"
                  />
                  <select
                    value={sortBy}
                    onChange={(e) => setSortBy(e.target.value as typeof sortBy)}
                    className="px-3 py-2 text-xs border border-slate-300 rounded-lg bg-white"
                  >
                    <option value="match">Sort: Highest Match</option>
                    <option value="newest">Sort: Newest Posted</option>
                    <option value="salary">Sort: Salary (High → Low)</option>
                    <option value="company">Sort: Company (A → Z)</option>
                  </select>
                </div>

                <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5">
                  <select
                    value={filterSource}
                    onChange={(e) => { setFilterSource(e.target.value); setPage(1); }}
                    className="px-2.5 py-1.5 text-xs border border-slate-200 rounded-lg bg-slate-50"
                  >
                    <option value="">All Sources</option>
                    {uniqueSources.map((s) => (
                      <option key={s} value={s}>{s}</option>
                    ))}
                  </select>
                  <select
                    value={filterExpCat}
                    onChange={(e) => { setFilterExpCat(e.target.value); setPage(1); }}
                    className="px-2.5 py-1.5 text-xs border border-slate-200 rounded-lg bg-slate-50"
                  >
                    <option value="">All Experience</option>
                    <option value="exact_match">Exact Match</option>
                    <option value="good_match">Good Match</option>
                    <option value="entry_level_fresher">Fresher Friendly</option>
                    <option value="slightly_higher">Slightly Higher</option>
                    <option value="significantly_higher">Significantly Higher</option>
                    <option value="not_specified">Not Specified</option>
                  </select>
                  <select
                    value={filterStatus}
                    onChange={(e) => { setFilterStatus(e.target.value); setPage(1); }}
                    className="px-2.5 py-1.5 text-xs border border-slate-200 rounded-lg bg-slate-50"
                  >
                    <option value="">All Statuses</option>
                    {APPLICATION_STATUSES.map((st) => (
                      <option key={st} value={st}>{st}</option>
                    ))}
                  </select>
                  <select
                    value={filterMinScore}
                    onChange={(e) => { setFilterMinScore(Number(e.target.value)); setPage(1); }}
                    className="px-2.5 py-1.5 text-xs border border-slate-200 rounded-lg bg-slate-50"
                  >
                    <option value={0}>Any Score</option>
                    <option value={50}>50%+ Match</option>
                    <option value={70}>70%+ Match</option>
                    <option value={80}>80%+ Match</option>
                  </select>
                </div>

                {activeNav !== "just_posted" && (
                  <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-500">
                    <span>Showing {pagedJobs.length} of {filteredJobs.length} matching job(s)</span>
                    <button
                      type="button"
                      onClick={() => {
                        setSearchQuery(""); setFilterLocation(""); setFilterSource("");
                        setFilterStatus(""); setFilterExpCat(""); setFilterPosted("");
                        setFilterMinScore(0); setFilterSkill(""); setPage(1);
                      }}
                      className="text-brand-600 hover:underline"
                    >
                      Clear filters
                    </button>
                  </div>
                )}
              </div>

              {/* Cards */}
              {pagedJobs.length === 0 ? (
                <div className="bg-white border border-slate-200 rounded-xl p-10 text-center text-xs text-slate-500">
                  No jobs match the current view and filters.
                </div>
              ) : (
                <div className="space-y-3">
                  {pagedJobs.map((job) => (
                    <JobCard
                      key={job.id}
                      job={job}
                      isSaved={savedIds.has(job.id)}
                      onView={setViewingJob}
                      onToggleSave={handleToggleSave}
                      onShortlist={handleShortlist}
                      onPrepareApplication={setPrepJob}
                    />
                  ))}
                </div>
              )}

              {/* Pagination */}
              {totalPages > 1 && (
                <div className="flex items-center justify-between pt-2 text-xs">
                  <button
                    type="button"
                    disabled={page <= 1}
                    onClick={() => setPage((p) => p - 1)}
                    className="px-3 py-1.5 rounded-lg border border-slate-300 bg-white disabled:opacity-40"
                  >
                    Previous
                  </button>
                  <span className="text-slate-600">
                    Page {page} of {totalPages}
                  </span>
                  <button
                    type="button"
                    disabled={page >= totalPages}
                    onClick={() => setPage((p) => p + 1)}
                    className="px-3 py-1.5 rounded-lg border border-slate-300 bg-white disabled:opacity-40"
                  >
                    Next
                  </button>
                </div>
              )}
            </div>
          )}

          {/* 7. APPLICATIONS */}
          {activeNav === "applications" && (
            <div className="bg-white border border-slate-200 rounded-xl overflow-hidden">
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="bg-slate-50 border-b border-slate-200 text-slate-600">
                    <tr>
                      <th className="px-4 py-3 font-medium">Role</th>
                      <th className="px-4 py-3 font-medium">Company</th>
                      <th className="px-4 py-3 font-medium">Status</th>
                      <th className="px-4 py-3 font-medium">Approved</th>
                      <th className="px-4 py-3 font-medium">Applied</th>
                      <th className="px-4 py-3 font-medium">Action</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {applications.length === 0 ? (
                      <tr>
                        <td colSpan={6} className="px-4 py-10 text-center text-slate-500">
                          No applications tracked yet. Click &ldquo;Prepare Application&rdquo; on any job card.
                        </td>
                      </tr>
                    ) : (
                      applications.map((app) => {
                        const jobObj = app.jobs || jobs.find((j) => j.id === app.job_id);
                        return (
                          <tr key={app.id} className="hover:bg-slate-50/70">
                            <td className="px-4 py-3 font-medium text-slate-900">
                              {jobObj?.title || "Job"}
                            </td>
                            <td className="px-4 py-3 text-slate-700">{jobObj?.company || "—"}</td>
                            <td className="px-4 py-3">
                              <span className="px-2 py-0.5 rounded-full bg-slate-100 border border-slate-200 text-[11px] font-medium">
                                {app.status}
                              </span>
                            </td>
                            <td className="px-4 py-3 text-slate-500">
                              {app.approved_at ? new Date(app.approved_at).toLocaleDateString("en-IN") : "Pending"}
                            </td>
                            <td className="px-4 py-3 text-slate-500">
                              {app.applied_at ? new Date(app.applied_at).toLocaleDateString("en-IN") : "—"}
                            </td>
                            <td className="px-4 py-3">
                              {jobObj && (
                                <button
                                  type="button"
                                  onClick={() => setPrepJob(jobObj)}
                                  className="text-brand-600 hover:underline font-medium"
                                >
                                  Open Prep
                                </button>
                              )}
                            </td>
                          </tr>
                        );
                      })
                    )}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {/* 8. COMPANY WATCHLIST */}
          {activeNav === "watchlist" && (
            <CompanyWatchlistView
              userId={initial.userId}
              companies={companies}
              onRefresh={refreshAll}
            />
          )}

          {/* 9. CANDIDATE PROFILE */}
          {activeNav === "profile" && (
            <CandidateProfileView
              userId={initial.userId}
              profile={profile}
              skills={skills}
              preferences={preferences}
              onRefresh={refreshAll}
            />
          )}

          {/* 10. SEARCH SETTINGS */}
          {activeNav === "settings" && (
            <SearchSettingsView
              profile={profile}
              preferences={preferences}
              onSavePreferences={handleSavePreferences}
              onSaveTelegram={handleSaveTelegram}
              onJobsImported={refreshAll}
            />
          )}

          {/* 11. AUTOMATION LOGS */}
          {activeNav === "logs" && (
            <AutomationLogsView
              sourceRuns={sourceRuns}
              triggering={triggering}
              onTrigger={handleTriggerPipeline}
              triggerMessage={triggerMessage}
            />
          )}
        </main>
      </div>

      {/* Modals */}
      <JobDetailModal
        job={viewingJob}
        onClose={() => setViewingJob(null)}
        onPrepareApplication={(j) => {
          setViewingJob(null);
          setPrepJob(j);
        }}
      />
      <ApplicationPrepModal
        job={prepJob}
        profile={profile}
        skills={skills}
        existingApp={prepJob ? appByJobId.get(prepJob.id) || null : null}
        onClose={() => setPrepJob(null)}
        onSaved={async () => {
          await refreshAll();
        }}
      />
    </div>
  );
}

function StatCard({
  label,
  value,
  accent = "text-slate-900",
}: {
  label: string;
  value: number;
  accent?: string;
}) {
  return (
    <div className="bg-white border border-slate-200 rounded-xl p-4">
      <div className="text-[11px] text-slate-500 font-medium">{label}</div>
      <div className={`text-2xl font-bold mt-1 tabular-nums ${accent}`}>{value}</div>
    </div>
  );
}
