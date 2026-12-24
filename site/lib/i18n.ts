/** The site's two languages. English lives at /…, Amharic at /am/… (proxy.ts maps English paths onto app/[lang]). */
export const LOCALES = ["en", "am"] as const;
export type Locale = (typeof LOCALES)[number];

export const isLocale = (v: string): v is Locale => (LOCALES as readonly string[]).includes(v);

/** The public address of a page in a language: href("am", "/pricing") is "/am/pricing", href("en", "/") is "/". */
export function href(lang: Locale, path: string): string {
  if (lang === "en") return path;
  return path === "/" ? "/am" : `/am${path}`;
}

/** The same page in the other language, from a public path. */
export function switchPath(pathname: string, to: Locale): string {
  // the browser shows /am/... or /...; during a server render the rewritten /en/... can appear too
  const m = pathname.match(/^\/(am|en)(\/.*)?$/);
  const bare = m ? m[2] || "/" : pathname;
  return href(to, bare);
}
