import { createHash } from "crypto";

const SKILL_LEXICON = [
  "Java",
  "Core Java",
  "Spring Boot",
  "Spring Cloud",
  "Spring Security",
  "Spring AI",
  "Hibernate",
  "JPA",
  "Microservices",
  "REST APIs",
  "MySQL",
  "PostgreSQL",
  "SQL",
  "Redis",
  "Kafka",
  "Docker",
  "Kubernetes",
  "AWS",
  "Azure",
  "Git",
  "React",
  "TypeScript",
  "JavaScript",
  "Node.js",
  "Python",
  "Maven",
  "Gradle",
  "JUnit",
  "System Design",
];

export function normalizeText(value: string): string {
  return value.toLowerCase().replace(/[^a-z0-9+# ]+/g, " ").replace(/\s+/g, " ").trim();
}

export function normalizeCompany(company: string): string {
  return company
    .toLowerCase()
    .replace(
      /\b(pvt\.?\s*ltd\.?|private limited|limited|ltd\.?|inc\.?|llc|llp|corp\.?|corporation|technologies|solutions|india|software)\b/g,
      ""
    )
    .replace(/[^a-z0-9]+/g, " ")
    .replace(/\s+/g, " ")
    .trim();
}

export function makeContentHash(
  companyNorm: string,
  titleNorm: string,
  locationNorm: string,
  externalId?: string | null
): string {
  return createHash("sha256")
    .update(`${companyNorm}|${titleNorm}|${locationNorm}|${externalId || ""}`)
    .digest("hex")
    .slice(0, 32);
}

export function makeObservationHash(
  sourceName: string,
  sourceUrl: string,
  expText: string | null,
  salaryText: string | null,
  title: string
): string {
  return createHash("sha256")
    .update(`${sourceName.toLowerCase()}|${sourceUrl.split("?")[0]}|${expText || ""}|${salaryText || ""}|${title}`)
    .digest("hex")
    .slice(0, 32);
}

export function extractSkillsFromText(text: string, explicit: string[] = []): string[] {
  const found = new Map<string, string>();
  for (const s of explicit) {
    if (s.trim()) found.set(s.toLowerCase().trim(), s.trim());
  }
  const low = text.toLowerCase();
  for (const skill of SKILL_LEXICON) {
    const sk = skill.toLowerCase();
    if (sk === "java") {
      if (/\bjava\b(?!\s*script)/.test(low)) found.set("java", "Java");
      continue;
    }
    const escaped = sk.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    if (new RegExp(`(?<![a-z0-9])${escaped}(?![a-z0-9])`).test(low)) {
      found.set(sk, skill);
    }
  }
  return Array.from(found.values()).sort((a, b) => a.localeCompare(b));
}

export function parseExperienceRange(text: string | null | undefined): {
  min: number | null;
  max: number | null;
  label: string | null;
} {
  if (!text || !text.trim()) return { min: null, max: null, label: null };
  const raw = text.trim();
  const low = raw.toLowerCase();
  if (/not specified|not mentioned|undisclosed|n\/a/.test(low)) {
    return { min: null, max: null, label: "Not specified" };
  }
  if (/fresher|entry[\s-]*level|new grad/.test(low)) {
    return { min: 0, max: 1, label: raw };
  }
  const range = low.match(/(\d+(?:\.\d+)?)\s*(?:-|to|–|—)\s*(\d+(?:\.\d+)?)\s*(?:yrs?|years?)/);
  if (range) {
    return { min: Number(range[1]), max: Number(range[2]), label: `${range[1]}-${range[2]} years` };
  }
  const plus = low.match(/(\d+(?:\.\d+)?)\s*\+?\s*(?:yrs?|years?)/);
  if (plus) {
    return { min: Number(plus[1]), max: raw.includes("+") ? null : Number(plus[1]), label: raw };
  }
  return { min: null, max: null, label: raw };
}

export function parseSalaryRangeLpa(text: string | null | undefined): {
  min: number | null;
  max: number | null;
  label: string | null;
} {
  if (!text || !text.trim()) return { min: null, max: null, label: null };
  const raw = text.trim();
  const low = raw.toLowerCase().replace(/,/g, "");
  if (/not disclosed|undisclosed|confidential|n\/a/.test(low)) {
    return { min: null, max: null, label: "Not disclosed" };
  }
  const range = low.match(/(\d+(?:\.\d+)?)\s*(?:l|lac|lacs|lakh|lakhs|lpa)?\s*(?:-|to|–|—)\s*(\d+(?:\.\d+)?)\s*(?:l|lac|lacs|lakh|lakhs|lpa)/);
  if (range) {
    return { min: Number(range[1]), max: Number(range[2]), label: raw };
  }
  const single = low.match(/(\d+(?:\.\d+)?)\s*(?:lpa|lakhs?)/);
  if (single) {
    return { min: Number(single[1]), max: Number(single[1]), label: raw };
  }
  return { min: null, max: null, label: raw };
}

export function analyzeLocationFlags(
  location: string | null | undefined,
  priority: string[],
  excluded: string[]
) {
  const norm = (location || "").toLowerCase();
  const isRemote = /\b(remote|wfh|work from home|anywhere)\b/.test(norm);
  const isExcluded =
    !isRemote &&
    excluded.some((loc) => loc.trim() && norm.includes(loc.toLowerCase().trim()));
  const matchesPriority =
    isRemote || priority.some((loc) => loc.trim() && norm.includes(loc.toLowerCase().trim()));
  const isRelocation = Boolean(norm) && !matchesPriority && norm !== "india";
  return { isRemote, isExcluded, isRelocation };
}

export function computeQuickScore(params: {
  title: string;
  jobSkills: string[];
  primarySkills: string[];
  secondarySkills: string[];
  isRemote: boolean;
  isExcluded: boolean;
  location: string | null;
  priorityLocations: string[];
  secondaryLocations: string[];
  expMin: number | null;
  expMax: number | null;
  candidateYears: number;
  salaryMax: number | null;
  minSalary: number;
  targetSalary: number;
  postedAt: string | null;
  relaxedMode: boolean;
}) {
  const pSet = new Set(params.primarySkills.map((s) => s.toLowerCase()));
  const sSet = new Set(params.secondarySkills.map((s) => s.toLowerCase()));
  let matched = 0;
  let primaryMatched = 0;
  for (const sk of params.jobSkills) {
    const low = sk.toLowerCase();
    if (pSet.has(low)) {
      matched++;
      primaryMatched++;
    } else if (sSet.has(low)) {
      matched++;
    }
  }
  const skillRatio =
    params.jobSkills.length === 0
      ? 0.55
      : Math.min(0.55 * (matched / params.jobSkills.length) + 0.45 * Math.min(primaryMatched * 0.25, 1), 1);

  const tLow = params.title.toLowerCase();
  const roleRatio =
    /java|spring|backend|sde\s*1|software engineer|microservices/.test(tLow)
      ? 0.92
      : /developer|engineer|programmer|full stack/.test(tLow)
        ? 0.75
        : 0.4;

  let expCategory = "not_specified";
  let expRatio = 0.7;
  if (params.expMin !== null || params.expMax !== null) {
    const emin = params.expMin ?? 0;
    const emax = params.expMax;
    if (emin === 0 && emax !== null && emax <= 1) {
      expCategory = "entry_level_fresher";
      expRatio = 0.95;
    } else if (params.candidateYears >= emin && (emax === null || params.candidateYears <= emax + 0.5)) {
      expCategory = "exact_match";
      expRatio = 1;
    } else if (emax !== null && params.candidateYears > emax + 0.5) {
      expCategory = "good_match";
      expRatio = 0.9;
    } else if (emin - params.candidateYears <= 1) {
      expCategory = "slightly_higher";
      expRatio = params.relaxedMode ? 0.78 : 0.6;
    } else {
      expCategory = "significantly_higher";
      expRatio = params.relaxedMode ? 0.45 : 0.25;
    }
  }

  const locLow = (params.location || "").toLowerCase();
  let locRatio = 0.55;
  if (params.isRemote || params.priorityLocations.some((l) => locLow.includes(l.toLowerCase()))) {
    locRatio = 1;
  } else if (params.isExcluded) {
    locRatio = 0.15;
  } else if (params.secondaryLocations.some((l) => locLow.includes(l.toLowerCase()))) {
    locRatio = 0.72;
  }

  let salRatio = 0.65;
  if (params.salaryMax !== null) {
    if (params.salaryMax >= params.targetSalary) salRatio = 1;
    else if (params.salaryMax >= params.minSalary) salRatio = 0.85;
    else salRatio = 0.45;
  }

  let freshRatio = 0.5;
  if (params.postedAt) {
    const ageHours = (Date.now() - new Date(params.postedAt).getTime()) / (1000 * 60 * 60);
    if (ageHours <= 3) freshRatio = 1;
    else if (ageHours <= 24) freshRatio = 0.92;
    else if (ageHours <= 72) freshRatio = 0.78;
    else if (ageHours <= 168) freshRatio = 0.62;
    else freshRatio = 0.35;
  }

  const total = Math.round(
    (skillRatio * 35 + roleRatio * 20 + expRatio * 15 + locRatio * 10 + salRatio * 10 + freshRatio * 10) * 10
  ) / 10;

  return { total, expCategory };
}
