import "server-only";
import { redirect } from "next/navigation";
import { connection } from "next/server";
import { currentAdmin, userClient } from "@/lib/supabase/user";

/**
 * The admin's Supabase client, or a redirect to the sign-in page. Admin pages always render at request time
 * (connection()): they depend on the session, and the Supabase client reads the clock, which Next.js does not allow
 * while it prerenders a page ahead of a click.
 */
export async function requireAdmin() {
  await connection();
  const email = await currentAdmin();
  if (!email) redirect("/admin/login");
  return { email, db: await userClient() };
}
