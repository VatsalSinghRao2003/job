import { NextResponse } from "next/server";
import { createClient } from "@/lib/supabase/server";
import { isSupabaseConfigured } from "@/lib/utils";

export async function POST() {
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

  const token = process.env.TELEGRAM_BOT_TOKEN;
  const { data: profile } = await supabase
    .from("profiles")
    .select("telegram_chat_id")
    .eq("user_id", user.id)
    .maybeSingle();

  const chatId = profile?.telegram_chat_id || process.env.TELEGRAM_CHAT_ID;
  if (!token || !chatId) {
    return NextResponse.json(
      {
        error:
          "Telegram is not configured. Set TELEGRAM_BOT_TOKEN in server env and your Telegram Chat ID in Search Settings.",
      },
      { status: 503 }
    );
  }

  const text =
    "<b>JobPilot Test Notification</b>\nTelegram alerts are connected and ready for daily job summaries.";

  const res = await fetch(`https://api.telegram.org/bot${token}/sendMessage`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ chat_id: chatId, text, parse_mode: "HTML" }),
  });

  const ok = res.ok;
  const errBody = ok ? null : await res.text();

  await supabase.from("notifications").insert({
    owner_id: user.id,
    channel: "telegram",
    notification_type: "test",
    title: "Test Notification",
    body: text,
    status: ok ? "sent" : "failed",
    error_message: errBody ? errBody.slice(0, 300) : null,
    sent_at: ok ? new Date().toISOString() : null,
  });

  if (!ok) {
    return NextResponse.json(
      { error: `Telegram API error: ${(errBody || "").slice(0, 200)}` },
      { status: 502 }
    );
  }
  return NextResponse.json({ ok: true, message: "Test Telegram message sent." });
}
