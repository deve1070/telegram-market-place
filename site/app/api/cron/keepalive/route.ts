import { service } from "@/lib/supabase/service";

/**
 * Called once a day by Vercel Cron (vercel.json). A free Supabase project pauses after 7 days without database
 * activity; this query is that activity. Vercel sends CRON_SECRET as a bearer token, so nobody else can call it.
 */
export async function GET(request: Request) {
  if (!process.env.CRON_SECRET || request.headers.get("authorization") !== `Bearer ${process.env.CRON_SECRET}`) {
    return new Response(null, { status: 401 });
  }
  const { error } = await service().from("events").select("day").limit(1);
  return Response.json({ ok: !error }, { status: error ? 502 : 200 });
}
