import { NextResponse } from "next/server";
import { isSupabaseConfigured } from "@/lib/utils";

export async function GET() {
  return NextResponse.json({
    status: "ok",
    timestamp: new Date().toISOString(),
    supabaseConfigured: isSupabaseConfigured(),
    githubTriggerConfigured: Boolean(
      process.env.GITHUB_OWNER &&
        process.env.GITHUB_REPO &&
        process.env.GITHUB_ACTIONS_TOKEN
    ),
    telegramConfigured: Boolean(
      process.env.TELEGRAM_BOT_TOKEN && process.env.TELEGRAM_CHAT_ID
    ),
  });
}
