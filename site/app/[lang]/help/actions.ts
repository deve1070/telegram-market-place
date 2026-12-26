"use server";

import { createHash } from "node:crypto";
import { cookies, headers } from "next/headers";
import { notifyAdmins } from "@/lib/bot";
import { isLocale } from "@/lib/i18n";
import { service } from "@/lib/supabase/service";

export type HelpState = { status: "idle" | "sent" | "invalid" | "failed" | "tooMany" };

const PER_HOUR = 3; // help requests one visitor may send in an hour

const clean = (v: FormDataEntryValue | null, max: number) => String(v ?? "").split(/\s+/).join(" ").trim().slice(0, max);

/** A trader asks for help: stored in Supabase (the admin page lists it) and sent to the admins' Telegram. */
export async function sendHelp(_prev: HelpState, form: FormData): Promise<HelpState> {
  if (clean(form.get("website"), 200)) return { status: "sent" }; // the hidden field only spam programs fill in
  const lead = {
    name: clean(form.get("name"), 80),
    contact: clean(form.get("contact"), 80),
    sells: clean(form.get("sells"), 200),
    city: clean(form.get("city"), 60),
  };
  if (!lead.name || lead.contact.length < 3) return { status: "invalid" };
  const lang = String(form.get("lang"));

  const h = await headers();
  const ip = (h.get("x-forwarded-for") ?? "").split(",")[0].trim() || "unknown";
  const ipHash = createHash("sha256").update(`${process.env.SITE_API_KEY ?? ""}:${ip}`).digest("hex");
  const db = service();
  const since = new Date(Date.now() - 3600_000).toISOString();
  const { count, error: countError } = await db
    .from("leads")
    .select("id", { count: "exact", head: true })
    .eq("ip_hash", ipHash)
    .gte("created_at", since);
  if (countError) {
    console.error("help: reading leads failed:", countError.message);
    return { status: "failed" };
  }
  if ((count ?? 0) >= PER_HOUR) return { status: "tooMany" };

  const source = clean((await cookies()).get("src")?.value ?? "", 40);
  const { data, error } = await db
    .from("leads")
    .insert({ ...lead, lang: isLocale(lang) ? lang : "en", source, ip_hash: ipHash })
    .select("id")
    .single();
  if (error) {
    console.error("help: saving the lead failed:", error.message);
    return { status: "failed" };
  }
  if (await notifyAdmins(lead)) await db.from("leads").update({ notified: true }).eq("id", data.id);
  return { status: "sent" };
}
