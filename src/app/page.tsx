import { redirect } from "next/navigation";
import { createClient } from "@/lib/supabase/server";
import { isSupabaseConfigured } from "@/lib/utils";
import { SetupRequired } from "@/components/SetupRequired";
import { DashboardClient } from "@/components/DashboardClient";
import type {
  ApplicationRecord,
  CandidatePreferences,
  CandidateSkill,
  CompanyWatchlistItem,
  Job,
  Profile,
  SourceRun,
} from "@/lib/types";

export const dynamic = "force-dynamic";

export default async function HomePage() {
  if (!isSupabaseConfigured()) {
    return <SetupRequired />;
  }

  const supabase = await createClient();
  const {
    data: { user },
  } = await supabase.auth.getUser();

  if (!user) {
    redirect("/login");
  }

  const [pRes, skRes, prRes, jRes, svRes, apRes, srRes, cwRes] = await Promise.all([
    supabase.from("profiles").select("*").eq("user_id", user.id).maybeSingle(),
    supabase.from("candidate_skills").select("*").eq("owner_id", user.id).order("category"),
    supabase.from("candidate_preferences").select("*").eq("owner_id", user.id).maybeSingle(),
    supabase
      .from("jobs")
      .select("*, job_sources(*), job_source_observations(*), job_matches(*)")
      .eq("owner_id", user.id)
      .order("match_score", { ascending: false })
      .limit(500),
    supabase.from("saved_jobs").select("job_id").eq("owner_id", user.id),
    supabase
      .from("applications")
      .select("*, jobs(*)")
      .eq("owner_id", user.id)
      .order("updated_at", { ascending: false }),
    supabase
      .from("source_runs")
      .select("*")
      .eq("owner_id", user.id)
      .order("started_at", { ascending: false })
      .limit(100),
    supabase
      .from("company_watchlist")
      .select("*")
      .eq("owner_id", user.id)
      .order("company_name"),
  ]);

  return (
    <DashboardClient
      initial={{
        userId: user.id,
        userEmail: user.email || "",
        profile: (pRes.data as Profile | null) ?? null,
        skills: (skRes.data as CandidateSkill[] | null) ?? [],
        preferences: (prRes.data as CandidatePreferences | null) ?? null,
        jobs: (jRes.data as Job[] | null) ?? [],
        savedJobIds: (svRes.data || []).map((r: { job_id: string }) => r.job_id),
        applications: (apRes.data as ApplicationRecord[] | null) ?? [],
        sourceRuns: (srRes.data as SourceRun[] | null) ?? [],
        companies: (cwRes.data as CompanyWatchlistItem[] | null) ?? [],
      }}
    />
  );
}
