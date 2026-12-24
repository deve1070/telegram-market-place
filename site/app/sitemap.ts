import type { MetadataRoute } from "next";
import { getSitemap } from "@/lib/bot";
import { href, LOCALES } from "@/lib/i18n";
import { SITE_URL } from "@/lib/site";

const PAGES = ["/", "/features", "/pricing", "/how-it-works", "/shops", "/help", "/calculator", "/blog"];

/** Every page in both languages, with each address naming its other-language twin. */
export default async function sitemap(): Promise<MetadataRoute.Sitemap> {
  let listed = { shops: [] as string[], products: [] as number[] };
  try {
    listed = await getSitemap();
  } catch {
    // the bot is unreachable: list the fixed pages now, the shops at the next rebuild of this file
  }
  const paths = [
    ...PAGES,
    ...listed.shops.map((s) => `/shops/${s}`),
    ...listed.products.map((id) => `/p/${id}`),
  ];
  return paths.flatMap((path) =>
    LOCALES.map((lang) => ({
      url: SITE_URL + href(lang, path),
      alternates: { languages: { en: SITE_URL + href("en", path), am: SITE_URL + href("am", path) } },
    })),
  );
}
