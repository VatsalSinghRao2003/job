import { NextRequest, NextResponse } from "next/server";
import { createClient } from "@/lib/supabase/server";
import {
  analyzeLocationFlags,
  computeQuickScore,
  extractSkillsFromText,
  makeContentHash,
  makeObservationHash,
  normalizeCompany,
  normalizeText,
  parseExperienceRange,
  parseSalaryRangeLpa,
} from "@/lib/job-ingest";
import { calculateExperience, isSupabaseConfigured } from "@/lib/utils";
import { jobImportBatchSchema, recruiterPostImportSchema } from "@/lib/validation";

export async function POST(request: NextRequest) {
  if (!isSupabaseConfigured()) {
    return NextResponse.json({ error: "Supabase not configured" }, { status: 503 });
  }

  const supabase = await createClient();
  const {
    data: { user },
  } = await supabase.auth.getUser();
  if (!user) {
    return NextResponse.json({ error: "Unauthorized" }, { status: 401 });
  }

  const rawBody = await request.json().catch(() => null);
  if (!rawBody) {
    return NextResponse.json({ error: "Invalid JSON payload" }, { status: 400 });
  }

  // Load profile & preferences
  const { data: profile } = await supabase
    .from("profiles")
    .select("*")
    .eq("user_id", user.id)
    .maybeSingle();

  const { data: skillRows } = await supabase
    .from("candidate_skills")
    .select("name, category")
    .eq("owner_id", user.id);

  const { data: prefs } = await supabase
    .from("candidate_preferences")
    .select("*")
    .eq("owner_id", user.id)
    .maybeSingle();

  const primarySkills = (skillRows || []).filter((s) => s.category === "primary").map((s) => s.name);
  const secondarySkills = (skillRows || []).filter((s) => s.category === "secondary").map((s) => s.name);
  const priorityLocs: string[] = prefs?.priority_locations || ["Jaipur", "Ahmedabad", "Remote"];
  const secondaryLocs: string[] = prefs?.secondary_locations || ["Bengaluru", "Pune", "Hyderabad", "Gurgaon", "Noida", "Mumbai"];
  const excludedLocs: string[] = prefs?.excluded_locations || ["Chennai", "Coimbatore", "Thiruvananthapuram", "Trivandrum", "Kerala", "Tamil Nadu", "Kolkata"];
  const candidateYears = calculateExperience(profile?.employment_start_date).years;
  const relaxedMode = prefs?.relaxed_eligibility_mode ?? true;

  let items: Array<{
    title: string;
    company: string;
    location?: string | null;
    description?: string | null;
    skills?: string[];
    salary_text?: string | null;
    experience_text?: string | null;
    posted_at?: string | null;
    shared_at?: string | null;
    job_url: string;
    application_url?: string | null;
    external_job_id?: string | null;
    source_name: string;
    is_official?: boolean;
    is_recruiter_post?: boolean;
    recruiter_name?: string | null;
  }> = [];

  // Mode 1: Recruiter post quick-paste parser
  if (rawBody.mode === "recruiter_post") {
    const parsed = recruiterPostImportSchema.safeParse(rawBody);
    if (!parsed.success) {
      return NextResponse.json(
        { error: parsed.error.issues[0]?.message || "Invalid recruiter post" },
        { status: 400 }
      );
    }
    const { text, post_url, poster_name, company, shared_at } = parsed.data;
    const urlMatches = text.match(/https?:\/\/[^\s<>"')]+/g) || [];
    const applyUrl = urlMatches.find((u) => !u.toLowerCase().includes("linkedin.com")) || post_url;
    const titleMatch = text.match(
      /(?:hiring(?:\s+for)?|looking\s+for|opening\s+for|role\s*[:\-])\s+(?:a\s+|an\s+)?([A-Za-z0-9+\-()/ ]{4,60}?)(?:\s+(?:at|in|with|for|\||-|,|who)|\n|$)/i
    );
    const expMatch = text.match(/(\d+(?:\.\d+)?\s*(?:-|to|–)\s*\d+(?:\.\d+)?\s*(?:yrs?|years?)|\d+\+?\s*(?:yrs?|years?)|fresher(?:s)?)/i);
    const locMatch = text.match(/\b(Jaipur|Ahmedabad|Bengaluru|Bangalore|Pune|Hyderabad|Gurgaon|Gurugram|Noida|Mumbai|Remote|Hybrid)\b/i);

    items = [
      {
        title: titleMatch?.[1]?.trim() || "Software Engineer (Recruiter Post)",
        company: company?.trim() || "See LinkedIn Post",
        location: locMatch?.[1] || null,
        description: text,
        experience_text: expMatch?.[1] || null,
        posted_at: shared_at || null,
        shared_at: shared_at || null,
        job_url: post_url,
        application_url: applyUrl,
        source_name: "linkedin_public",
        is_official: false,
        is_recruiter_post: true,
        recruiter_name: poster_name || null,
      },
    ];
  } else {
    // Mode 2: Batch CSV/JSON import
    const parsed = jobImportBatchSchema.safeParse(rawBody);
    if (!parsed.success) {
      return NextResponse.json(
        { error: parsed.error.issues[0]?.message || "Invalid import batch" },
        { status: 400 }
      );
    }
    items = parsed.data.jobs;
  }

  let created = 0;
  let merged = 0;
  let errors = 0;

  for (const item of items) {
    try {
      const titleNorm = normalizeText(item.title);
      const companyNorm = normalizeCompany(item.company);
      const locNorm = normalizeText(item.location || "");
      const contentHash = makeContentHash(companyNorm, titleNorm, locNorm, item.external_job_id);
      const skills = extractSkillsFromText(`${item.title} ${item.description || ""}`, item.skills || []);
      const exp = parseExperienceRange(item.experience_text);
      const sal = parseSalaryRangeLpa(item.salary_text);
      const locFlags = analyzeLocationFlags(item.location, priorityLocs, excludedLocs);
      const postedIso = item.posted_at ? (Number.isNaN(Date.parse(item.posted_at)) ? null : new Date(item.posted_at).toISOString()) : null;
      const sharedIso = item.shared_at ? (Number.isNaN(Date.parse(item.shared_at)) ? null : new Date(item.shared_at).toISOString()) : null;

      const { total, expCategory } = computeQuickScore({
        title: item.title,
        jobSkills: skills,
        primarySkills,
        secondarySkills,
        isRemote: locFlags.isRemote,
        isExcluded: locFlags.isExcluded,
        location: item.location || null,
        priorityLocations: priorityLocs,
        secondaryLocations: secondaryLocs,
        expMin: exp.min,
        expMax: exp.max,
        candidateYears,
        salaryMax: sal.max,
        minSalary: prefs?.min_salary_lpa ?? 10,
        targetSalary: prefs?.target_salary_lpa ?? 15,
        postedAt: postedIso || sharedIso,
        relaxedMode,
      });

      // Check existing by content hash
      const { data: existing } = await supabase
        .from("jobs")
        .select("id, experience_min, experience_max, experience_text, has_experience_conflict")
        .eq("owner_id", user.id)
        .eq("content_hash", contentHash)
        .maybeSingle();

      let jobId: string;
      if (existing) {
        jobId = existing.id;
        merged++;
        // Check if this source has a conflicting experience requirement
        const hasNewExp = exp.min !== null || exp.max !== null;
        const hasOldExp = existing.experience_min !== null || existing.experience_max !== null;
        const conflict =
          existing.has_experience_conflict ||
          (hasNewExp &&
            hasOldExp &&
            (Number(existing.experience_min) !== Number(exp.min) ||
              Number(existing.experience_max) !== Number(exp.max)));
        if (conflict) {
          await supabase
            .from("jobs")
            .update({ has_experience_conflict: true })
            .eq("id", jobId)
            .eq("owner_id", user.id);
        }
      } else {
        const { data: inserted, error: insErr } = await supabase
          .from("jobs")
          .insert({
            owner_id: user.id,
            title: item.title,
            title_normalized: titleNorm,
            company: item.company,
            company_normalized: companyNorm,
            location: item.location || null,
            location_normalized: locNorm || null,
            is_remote: locFlags.isRemote,
            is_relocation_required: locFlags.isRelocation,
            is_excluded_location: locFlags.isExcluded,
            description: item.description || null,
            skills,
            salary_min: sal.min,
            salary_max: sal.max,
            salary_text: sal.label,
            experience_min: exp.min,
            experience_max: exp.max,
            experience_text: exp.label,
            experience_category: expCategory,
            official_source_present: Boolean(item.is_official),
            posted_at: postedIso,
            shared_at: sharedIso,
            job_url: item.job_url,
            application_url: item.application_url || item.job_url,
            canonical_external_id: item.external_job_id || null,
            status: "New",
            match_score: total,
            source: item.source_name || "manual_import",
            is_recruiter_post: Boolean(item.is_recruiter_post),
            recruiter_name: item.recruiter_name || null,
            content_hash: contentHash,
          })
          .select("id")
          .single();

        if (insErr || !inserted) {
          errors++;
          continue;
        }
        jobId = inserted.id;
        created++;
      }

      // Preserve source link
      await supabase.from("job_sources").upsert(
        {
          owner_id: user.id,
          job_id: jobId,
          source_name: item.source_name || "manual_import",
          source_url: item.job_url,
          application_url: item.application_url || item.job_url,
          external_job_id: item.external_job_id || null,
          is_official: Boolean(item.is_official),
          last_seen_at: new Date().toISOString(),
        },
        { onConflict: "owner_id,job_id,source_name,source_url" }
      );

      // Preserve source observation faithfully
      await supabase.from("job_source_observations").upsert(
        {
          owner_id: user.id,
          job_id: jobId,
          source_name: item.source_name || "manual_import",
          source_url: item.job_url,
          application_url: item.application_url || item.job_url,
          title: item.title,
          company: item.company,
          location: item.location || null,
          experience_min: exp.min,
          experience_max: exp.max,
          experience_text: exp.label,
          salary_min: sal.min,
          salary_max: sal.max,
          salary_text: sal.label,
          description: item.description || null,
          skills,
          posted_at: postedIso,
          shared_at: sharedIso,
          recruiter_name: item.recruiter_name || null,
          is_official: Boolean(item.is_official),
          content_hash: makeObservationHash(
            item.source_name || "manual_import",
            item.job_url,
            exp.label,
            sal.label,
            item.title
          ),
        },
        { onConflict: "owner_id,job_id,source_name,content_hash" }
      );
    } catch {
      errors++;
    }
  }

  return NextResponse.json({ ok: true, created, merged, errors });
}
