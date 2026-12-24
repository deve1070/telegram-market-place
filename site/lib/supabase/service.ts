import "server-only";
import { createClient, type SupabaseClient } from "@supabase/supabase-js";

/**
 * The site's server talking to its Supabase database with the service role key (bypasses row-level security). Used
 * for writes the public makes through the site (help requests, page events) and for public reads. Never sent to a
 * browser: this module can only be imported by server code.
 */
let client: SupabaseClient | null = null;

export function service(): SupabaseClient {
  if (!client) {
    const url = process.env.NEXT_PUBLIC_SUPABASE_URL;
    const key = process.env.SUPABASE_SERVICE_ROLE_KEY;
    if (!url || !key) throw new Error("NEXT_PUBLIC_SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY must be set");
    client = createClient(url, key, { auth: { persistSession: false, autoRefreshToken: false } });
  }
  return client;
}
