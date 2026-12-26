import { service } from "@/lib/supabase/service";

/** One page view or button tap from components/Tracker. Stored only as a daily count (public.bump_event). */
export async function POST(request: Request) {
  let body: unknown;
  try {
    body = await request.json();
  } catch {
    return new Response(null, { status: 400 });
  }
  const { path, kind, source } = (body ?? {}) as Record<string, unknown>;
  if (typeof path !== "string" || !/^\/[\w\-/]{0,199}$/.test(path)) return new Response(null, { status: 400 });
  if (typeof kind !== "string" || !/^[a-z_]{1,40}$/.test(kind)) return new Response(null, { status: 400 });
  const src = typeof source === "string" && /^[\w-]{0,40}$/.test(source) ? source : "";
  const { error } = await service().rpc("bump_event", { p_path: path, p_source: src, p_kind: kind });
  if (error) console.error("events: bump_event failed:", error.message);
  return new Response(null, { status: error ? 502 : 204 });
}
