import { NextResponse, type NextRequest } from "next/server";
import { refreshSession } from "@/lib/supabase/refresh";

/**
 * Pages live under app/[lang]. Amharic addresses carry /am; English ones carry no prefix, so this rewrites them to
 * /en internally, and sends anyone who types /en/... to the address without it (one address per page for Google).
 * /admin pages instead get the admin's Supabase session refreshed.
 */
export async function proxy(request: NextRequest) {
  const { pathname } = request.nextUrl;
  if (pathname === "/admin" || pathname.startsWith("/admin/")) return refreshSession(request);
  if (pathname === "/en" || pathname.startsWith("/en/")) {
    const url = request.nextUrl.clone();
    url.pathname = pathname.slice(3) || "/";
    return NextResponse.redirect(url, 308);
  }
  if (pathname === "/am" || pathname.startsWith("/am/")) return NextResponse.next();
  const url = request.nextUrl.clone();
  url.pathname = `/en${pathname === "/" ? "" : pathname}`;
  return NextResponse.rewrite(url);
}

export const config = {
  // not: route handlers, picture proxy, Next.js internals, files such as sitemap.xml or favicon.ico
  matcher: ["/((?!api|img|_next|.*\\..*).*)"],
};
