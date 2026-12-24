import "server-only";
import { createServerClient } from "@supabase/ssr";
import { cookies } from "next/headers";

/**
 * Supabase as the signed-in admin (session in cookies). Row-level security decides what this client may read and
 * change: only users listed in public.admins get anything beyond published content.
 */
export async function userClient() {
  const store = await cookies();
  return createServerClient(process.env.NEXT_PUBLIC_SUPABASE_URL!, process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY!, {
    cookies: {
      getAll: () => store.getAll(),
      setAll: (list) => {
        try {
          list.forEach(({ name, value, options }) => store.set(name, value, options));
        } catch {
          // a Server Component cannot set cookies; proxy.ts refreshes the session before the page renders
        }
      },
    },
  });
}

/** The signed-in admin's email, or null when nobody is signed in or the user is not an admin. */
export async function currentAdmin(): Promise<string | null> {
  const db = await userClient();
  const { data } = await db.auth.getClaims();
  const email = (data?.claims?.email as string | undefined) ?? null;
  if (!email) return null;
  const { data: ok } = await db.rpc("is_admin");
  return ok === true ? email : null;
}
