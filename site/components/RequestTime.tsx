import { connection } from "next/server";

/**
 * Marks a page as rendered on each request. Shop, product and guide pages use it: listing them at build time would
 * make every build depend on the bot and Supabase being reachable, and Next.js refuses a build with an empty list.
 * Their data is still cached (lib/bot, lib/content), so the bot and the database see no extra load. Render it
 * inside <Suspense>.
 */
export default async function RequestTime() {
  await connection();
  return null;
}
