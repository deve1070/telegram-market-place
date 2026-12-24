import "server-only";
import { botImage } from "./bot";

const CACHE = "public, max-age=86400, s-maxage=86400, stale-while-revalidate=604800";

/** Send the bot's picture on, or 404. Only paths built by the /img routes reach here. */
export async function proxyImage(path: string): Promise<Response> {
  const res = await botImage(path);
  if (!res.ok) return new Response(null, { status: 404, headers: { "Cache-Control": "public, s-maxage=300" } });
  return new Response(res.body, {
    headers: { "Content-Type": res.headers.get("Content-Type") ?? "image/jpeg", "Cache-Control": CACHE },
  });
}
