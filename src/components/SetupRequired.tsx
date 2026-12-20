import { CheckCircle2, Database, Github, ShieldCheck, Terminal } from "lucide-react";

export function SetupRequired() {
  return (
    <div className="min-h-screen bg-slate-50 flex items-center justify-center p-4 sm:p-8">
      <div className="max-w-2xl w-full bg-white border border-slate-200 rounded-2xl shadow-sm p-6 sm:p-10">
        <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-amber-50 border border-amber-200 text-amber-800 text-xs font-medium mb-4">
          <Terminal className="w-3.5 h-3.5" />
          Environment Configuration Required
        </div>
        <h1 className="text-2xl font-semibold text-slate-900 tracking-tight">
          JobPilot — Personal AI Job Search Assistant
        </h1>
        <p className="mt-2 text-sm text-slate-600 leading-relaxed">
          This application never displays fake or demo job listings when disconnected. Connect
          your free Supabase PostgreSQL project to enable authentication, persistent job storage,
          and daily GitHub Actions automation.
        </p>

        <div className="mt-6 space-y-3">
          <Step
            icon={<Database className="w-4 h-4 text-brand-600" />}
            title="1. Create a Free Supabase Project & Run Migration"
            detail="Run supabase/migrations/0001_initial_schema.sql in the Supabase SQL Editor to create all 14 normalized tables, RLS policies, and the private resumes storage bucket."
          />
          <Step
            icon={<ShieldCheck className="w-4 h-4 text-brand-600" />}
            title="2. Add Environment Variables"
            detail="Copy .env.example to .env.local (or Vercel Environment Variables) and set NEXT_PUBLIC_SUPABASE_URL and NEXT_PUBLIC_SUPABASE_ANON_KEY. Never expose SUPABASE_SERVICE_ROLE_KEY in the browser."
          />
          <Step
            icon={<Github className="w-4 h-4 text-brand-600" />}
            title="3. Configure GitHub Actions Secrets"
            detail="Add SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY, PIPELINE_OWNER_USER_ID (and optional Telegram/IMAP secrets) to run the daily 08:00 IST cloud pipeline automatically."
          />
        </div>

        <div className="mt-6 rounded-xl bg-slate-900 text-slate-100 p-4 text-xs font-mono overflow-x-auto">
          <div className="text-slate-400 mb-1"># .env.local</div>
          <div>NEXT_PUBLIC_SUPABASE_URL=https://&lt;project-ref&gt;.supabase.co</div>
          <div>NEXT_PUBLIC_SUPABASE_ANON_KEY=&lt;your-anon-key&gt;</div>
        </div>

        <div className="mt-6 flex flex-wrap items-center gap-4 text-xs text-slate-500">
          <span className="inline-flex items-center gap-1.5">
            <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600" />
            100% Free-Tier Stack
          </span>
          <span className="inline-flex items-center gap-1.5">
            <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600" />
            Row Level Security Enabled
          </span>
          <span className="inline-flex items-center gap-1.5">
            <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600" />
            Zero Fake Data
          </span>
        </div>
      </div>
    </div>
  );
}

function Step({
  icon,
  title,
  detail,
}: {
  icon: React.ReactNode;
  title: string;
  detail: string;
}) {
  return (
    <div className="flex gap-3 p-3.5 rounded-xl border border-slate-200 bg-slate-50/70">
      <div className="mt-0.5 shrink-0">{icon}</div>
      <div>
        <div className="text-sm font-medium text-slate-900">{title}</div>
        <p className="text-xs text-slate-600 mt-0.5 leading-relaxed">{detail}</p>
      </div>
    </div>
  );
}
