import "server-only";
import { botImage } from "./bot";
import { WEB_NODES, WEB_THREADS } from "./webmark";

const CACHE = "public, max-age=86400, s-maxage=86400, stale-while-revalidate=604800";
/** Pale web on the card colour; shown in place of a picture the bot does not have. */
const PLACEHOLDER = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 96 96"><rect width="96" height="96" fill="#eef6fc"/><g transform="translate(28 28) scale(1.25)"><path d="${WEB_THREADS}" fill="none" stroke="#bcdcf1" stroke-width="1.2" stroke-linejoin="round"/><g fill="#bcdcf1">${WEB_NODES.map(([x, y]) => `<circle cx="${x}" cy="${y}" r="1.8"/>`).join("")}</g></g></svg>`;

/**
 * Send the bot's picture on. When the bot has none (or cannot be reached): the placeholder if asked for, else 404.
 * A missing picture is cached for 5 minutes only, so a newly added one appears soon. Only paths built by the /img
 * routes reach here.
 */
export async function proxyImage(path: string, { placeholder }: { placeholder: boolean }): Promise<Response> {
  const res = await botImage(path);
  if (!res.ok) {
    const headers = { "Cache-Control": "public, s-maxage=300" };
    if (!placeholder) return new Response(null, { status: 404, headers });
    return new Response(PLACEHOLDER, { headers: { ...headers, "Content-Type": "image/svg+xml" } });
  }
  return new Response(res.body, {
    headers: { "Content-Type": res.headers.get("Content-Type") ?? "image/jpeg", "Cache-Control": CACHE },
  });
}
