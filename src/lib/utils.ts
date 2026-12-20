import type { ExperienceCategory, FreshnessCategory, Profile, Job } from "./types";

export function isSupabaseConfigured(): boolean {
  const url = process.env.NEXT_PUBLIC_SUPABASE_URL;
  const key = process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY;
  return Boolean(url && key && !url.includes("your-project-ref"));
}

/** Dynamically calculate experience from employment_start_date (never hardcoded!). */
export function calculateExperience(startDate: string | null | undefined): {
  years: number;
  label: string;
} {
  if (!startDate) return { years: 0, label: "Not set" };
  const start = new Date(`${startDate.slice(0, 10)}T00:00:00Z`);
  if (Number.isNaN(start.getTime())) return { years: 0, label: "Invalid date" };
  const now = new Date();
  if (now <= start) return { years: 0, label: "0 months (upcoming)" };

  const days = (now.getTime() - start.getTime()) / (1000 * 60 * 60 * 24);
  const years = Math.round((days / 365.25) * 100) / 100;

  let totalMonths =
    (now.getUTCFullYear() - start.getUTCFullYear()) * 12 +
    (now.getUTCMonth() - start.getUTCMonth());
  if (now.getUTCDate() < start.getUTCDate()) totalMonths -= 1;
  totalMonths = Math.max(totalMonths, 0);

  const y = Math.floor(totalMonths / 12);
  const m = totalMonths % 12;
  if (y === 0) return { years, label: `${m} mo` };
  if (m === 0) return { years, label: `${y} yr${y !== 1 ? "s" : ""}` };
  return { years, label: `${y} yr${y !== 1 ? "s" : ""} ${m} mo` };
}

/** Strictly distinguish original posting date from discovery date. */
export function getFreshnessCategory(
  postedAt: string | null | undefined,
  sharedAt?: string | null | undefined
): { category: FreshnessCategory; label: string; isFresh: boolean } {
  const raw = postedAt || sharedAt;
  if (!raw) {
    return { category: "unknown", label: "Posting date unavailable", isFresh: false };
  }
  const dt = new Date(raw);
  if (Number.isNaN(dt.getTime())) {
    return { category: "unknown", label: "Posting date unavailable", isFresh: false };
  }
  const ageHours = Math.max((Date.now() - dt.getTime()) / (1000 * 60 * 60), 0);
  const ageDays = ageHours / 24;

  if (ageHours <= 3) return { category: "last_3h", label: "Last 3 hours", isFresh: true };
  if (ageHours <= 24) return { category: "last_24h", label: "Last 24 hours", isFresh: true };
  if (ageDays <= 3) return { category: "last_3d", label: "Last 3 days", isFresh: false };
  if (ageDays <= 7) return { category: "last_7d", label: "Last 7 days", isFresh: false };
  return { category: "older", label: `${Math.floor(ageDays)}d ago`, isFresh: false };
}

export function formatRelativeDate(iso: string | null | undefined): string {
  if (!iso) return "Unavailable";
  const dt = new Date(iso);
  if (Number.isNaN(dt.getTime())) return "Unavailable";
  return dt.toLocaleDateString("en-IN", {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
}

export function formatDateTimeIST(iso: string | null | undefined): string {
  if (!iso) return "—";
  const dt = new Date(iso);
  if (Number.isNaN(dt.getTime())) return "—";
  return dt.toLocaleString("en-IN", {
    timeZone: "Asia/Kolkata",
    day: "numeric",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function safeExternalUrl(url: string | null | undefined): string | null {
  if (!url) return null;
  try {
    const parsed = new URL(url.trim());
    if (parsed.protocol === "http:" || parsed.protocol === "https:") {
      return parsed.toString();
    }
    return null;
  } catch {
    return null;
  }
}

export function formatSalary(job: Pick<Job, "salary_min" | "salary_max" | "salary_text">): string {
  if (job.salary_min != null && job.salary_max != null) {
    if (job.salary_min === job.salary_max) return `₹${job.salary_min} LPA`;
    return `₹${job.salary_min}–${job.salary_max} LPA`;
  }
  if (job.salary_min != null) return `₹${job.salary_min}+ LPA`;
  if (job.salary_max != null) return `Up to ₹${job.salary_max} LPA`;
  if (job.salary_text && job.salary_text.toLowerCase() !== "not disclosed") {
    return job.salary_text;
  }
  return "Not disclosed";
}

export function experienceCategoryMeta(category: ExperienceCategory): {
  label: string;
  classes: string;
} {
  switch (category) {
    case "exact_match":
      return { label: "Exact Match", classes: "bg-emerald-50 text-emerald-700 border-emerald-200" };
    case "good_match":
      return { label: "Good Match", classes: "bg-emerald-50 text-emerald-700 border-emerald-200" };
    case "entry_level_fresher":
      return { label: "Fresher Friendly", classes: "bg-sky-50 text-sky-700 border-sky-200" };
    case "slightly_higher":
      return { label: "Slightly Higher Exp", classes: "bg-amber-50 text-amber-800 border-amber-200" };
    case "significantly_higher":
      return { label: "Higher Exp Warning", classes: "bg-orange-50 text-orange-800 border-orange-200" };
    default:
      return { label: "Exp Not Specified", classes: "bg-slate-100 text-slate-700 border-slate-200" };
  }
}

/** Generate a grounded cover letter draft using ONLY real candidate profile facts. */
export function generateCoverLetterDraft(
  profile: Profile | null,
  skills: string[],
  job: Job
): string {
  const name = profile?.full_name || "Vatsal Singh Rao";
  const employer = profile?.current_employer || "Infosys";
  const role = profile?.current_designation || "System Engineer";
  const exp = calculateExperience(profile?.employment_start_date).label;
  const degree = profile?.education_degree || "B.Tech Information Technology";
  const college = profile?.education_college || "SKIT Jaipur";
  const cgpa = profile?.cgpa != null ? `${profile.cgpa} CGPA` : "";
  const matched =
    job.job_matches?.[0]?.matching_skills?.slice(0, 6) ||
    skills.filter((s) => job.skills.map((js) => js.toLowerCase()).includes(s.toLowerCase())).slice(0, 6);
  const highlightSkills =
    matched.length > 0 ? matched.join(", ") : skills.slice(0, 6).join(", ") || "Java, Spring Boot, REST APIs, Microservices, MySQL";

  const noticeLine = profile?.notice_period
    ? `My current notice period is ${profile.notice_period}.`
    : "I am happy to discuss my notice period and joining timeline.";

  return [
    `Dear Hiring Team at ${job.company},`,
    "",
    `I am writing to express my interest in the ${job.title} position at ${job.company}${job.location ? ` (${job.location})` : ""}.`,
    "",
    `I am currently working as a ${role} at ${employer} (${exp} of experience since ${profile?.employment_start_date || "16 June 2025"}), and I hold a ${degree} from ${college}${cgpa ? ` (${cgpa})` : ""}.`,
    "",
    `My core technical strengths include ${highlightSkills}. I am particularly drawn to this opportunity because of its alignment with my backend and software engineering experience.`,
    "",
    noticeLine,
    "",
    `I would welcome the opportunity to discuss how my background can contribute to ${job.company}. Thank you for your time and consideration.`,
    "",
    "Best regards,",
    name,
    profile?.email || "",
    profile?.phone || "",
  ]
    .filter((line, idx, arr) => !(line === "" && arr[idx - 1] === ""))
    .join("\n")
    .trim();
}
