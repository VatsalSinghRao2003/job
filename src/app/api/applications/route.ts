import { NextRequest, NextResponse } from "next/server";
import { createClient } from "@/lib/supabase/server";
import { isSupabaseConfigured } from "@/lib/utils";
import { applicationUpdateSchema } from "@/lib/validation";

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

  const body = await request.json().catch(() => null);
  const parsed = applicationUpdateSchema.safeParse(body);
  if (!parsed.success) {
    return NextResponse.json(
      { error: parsed.error.issues[0]?.message || "Invalid application payload" },
      { status: 400 }
    );
  }

  const data = parsed.data;

  // CRITICAL: Enforce explicit user approval before Approved / Applied transitions
  const { data: existing } = await supabase
    .from("applications")
    .select("*")
    .eq("owner_id", user.id)
    .eq("job_id", data.job_id)
    .maybeSingle();

  if (data.status === "Approved" && !data.explicit_approval) {
    return NextResponse.json(
      { error: "Explicit user approval is required before approving an application." },
      { status: 403 }
    );
  }

  if (data.status === "Applied") {
    const alreadyApproved = Boolean(existing?.approved_at);
    if (!alreadyApproved && !data.explicit_approval) {
      return NextResponse.json(
        {
          error:
            "Applications cannot be marked Applied without explicit user approval first.",
        },
        { status: 403 }
      );
    }
  }

  const { data: profile } = await supabase
    .from("profiles")
    .select("full_name, email, phone, current_employer, current_designation, employment_start_date, notice_period, education_degree, education_college, cgpa")
    .eq("user_id", user.id)
    .maybeSingle();

  const now = new Date().toISOString();
  const payload: Record<string, unknown> = {
    owner_id: user.id,
    job_id: data.job_id,
    status: data.status,
    resume_used: data.resume_used ?? existing?.resume_used ?? null,
    cover_letter: data.cover_letter ?? existing?.cover_letter ?? null,
    application_notes: data.application_notes ?? existing?.application_notes ?? null,
    interview_date: data.interview_date ?? existing?.interview_date ?? null,
    rejection_reason: data.rejection_reason ?? existing?.rejection_reason ?? null,
    external_confirmation_ref:
      data.external_confirmation_ref ?? existing?.external_confirmation_ref ?? null,
    candidate_snapshot: existing?.candidate_snapshot || profile || {},
  };

  if (data.status === "Approved" || (data.explicit_approval && !existing?.approved_at)) {
    payload.approved_at = now;
    payload.approved_by = user.id;
  }
  if (data.status === "Applied" && !existing?.applied_at) {
    payload.applied_at = now;
  }

  const { data: savedApp, error: appErr } = await supabase
    .from("applications")
    .upsert(payload, { onConflict: "owner_id,job_id" })
    .select("*")
    .single();

  if (appErr || !savedApp) {
    return NextResponse.json(
      { error: appErr?.message || "Failed to save application" },
      { status: 500 }
    );
  }

  // Keep jobs.status synchronized
  await supabase
    .from("jobs")
    .update({ status: data.status })
    .eq("id", data.job_id)
    .eq("owner_id", user.id);

  // Write immutable audit trail row
  await supabase.from("application_history").insert({
    owner_id: user.id,
    application_id: savedApp.id,
    from_status: existing?.status || null,
    to_status: data.status,
    note:
      data.note ||
      (data.explicit_approval
        ? "Explicit user approval recorded."
        : `Status updated to ${data.status}.`),
    changed_by: user.id,
  });

  return NextResponse.json({ ok: true, application: savedApp });
}
