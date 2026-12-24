import "server-only";
import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { lang as rootLang } from "next/root-params";
import { getDict, type Dict } from "./dict";
import { href, isLocale, type Locale } from "./i18n";

/**
 * The page's language (the [lang] root segment), or the 404 page for an unknown one. Read through next/root-params,
 * so a page with a further unknown segment (a shop's slug) does not wait for that segment to learn its language.
 */
export async function pageLang(): Promise<{ lang: Locale; t: Dict }> {
  const value = await rootLang();
  if (!value || !isLocale(value)) notFound();
  return { lang: value, t: getDict(value) };
}

/** Title, description and the page's address in both languages (for Google and link previews). */
export function meta(lang: Locale, path: string, title: string, description: string, image?: string): Metadata {
  return {
    title,
    description,
    alternates: { canonical: href(lang, path), languages: { en: href("en", path), am: href("am", path) } },
    openGraph: { title, description, url: href(lang, path), ...(image ? { images: [image] } : {}) },
  };
}
