import { NextResponse } from "next/server";
import { createClient } from "@/lib/supabase/server";
import { isSupabaseConfigured } from "@/lib/utils";

// Simple in-memory rate limit per user (Vercel serverless best-effort guard)
const lastTriggerMap = new Map<string, number>();
const COOLDOWN_MS = 60_000;

export async function POST() {
  if (!isSupabaseConfigured()) {
    return NextResponse.json(
      { error: "Supabase is not configured yet." },
      { status: 503 }
    );
  }

  const supabase = await createClient();
  const {
    data: { user },
    error: authError,
  } = await supabase.auth.getUser();

  if (authError || !user) {
    return NextResponse.json({ error: "Unauthorized" }, { status: 401 });
  }

  const lastRun = lastTriggerMap.get(user.id) ?? 0;
  if (Date.now() - lastRun < COOLDOWN_MS) {
    return NextResponse.json(
      { error: "Please wait 60 seconds before triggering another manual run." },
      { status: 429 }
    );
  }

  const owner = process.env.GITHUB_OWNER;
  const repo = process.env.GITHUB_REPO;
  const workflowFile =
    process.env.GITHUB_WORKFLOW_FILE || "daily-job-pipeline.yml";
  const ref = process.env.GITHUB_WORKFLOW_REF || "main";
  const token = process.env.GITHUB_ACTIONS_TOKEN;

  if (!owner || !repo || !token) {
    return NextResponse.json(
      {
        error:
          "Manual GitHub Actions trigger is not configured. Set GITHUB_OWNER, GITHUB_REPO, and GITHUB_ACTIONS_TOKEN (with actions:write permission) in Vercel environment variables.",
      },
      { status: 503 }
    );
  }

  try {
    const ghRes = await fetch(
      `https://api.github.com/repos/${encodeURIComponent(owner)}/${encodeURIComponent(repo)}/actions/workflows/${encodeURIComponent(workflowFile)}/dispatches`,
      {
        method: "POST",
        headers: {
          Authorization: `Bearer ${token}`,
          Accept: "application/vnd.github+json",
          "X-GitHub-Api-Version": "2022-11-28",
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          ref,
          inputs: { trigger_type: "manual", send_telegram: "true" },
        }),
      }
    );

    if (ghRes.status !== 204 && !ghRes.ok) {
      const body = await ghRes.text();
      return NextResponse.json(
        { error: `GitHub API returned ${ghRes.status}: ${body.slice(0, 200)}` },
        { status: 502 }
      );
    }

    lastTriggerMap.set(user.id, Date.now());
    return NextResponse.json({
      ok: true,
      message:
        "Pipeline workflow dispatched on GitHub Actions. Check Automation Logs in ~1-2 minutes for updated status.",
      triggeredAt: new Date().toISOString(),
    });
  } catch (err) {
    return NextResponse.json(
      { error: err instanceof Error ? err.message : "Failed to trigger pipeline" },
      { status: 500 }
    );
  }
}
