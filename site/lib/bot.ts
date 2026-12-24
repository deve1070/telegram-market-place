import "server-only";
import { cacheLife } from "next/cache";
import type { Locale } from "./i18n";
import type { Directory, Plans, ProductList, ProductPage, Referrer, ShopPage, Sitemap, Stats } from "./types";

/**
 * The bot's /api/site/* endpoints (app/webapp/site_api.py), called only from server code: the shared key never
 * reaches a browser. Every read is cached by Next.js ("use cache"), so the bot sees at most one request per address
 * per cache period, however many people visit.
 */

const STATS = { stale: 300, revalidate: 600, expire: 86_400 }; // seconds
const LISTING = { stale: 60, revalidate: 300, expire: 86_400 };

export class BotError extends Error {}

function base(): string {
  const url = process.env.BOT_API_URL;
  if (!url) throw new BotError("BOT_API_URL is not set");
  return url.replace(/\/$/, "");
}

/** null when the bot answers 404 (a shop that is not listed, a hidden product). */
async function get<T>(path: string): Promise<T | null> {
  const res = await fetch(base() + path, { headers: { "X-Site-Key": process.env.SITE_API_KEY ?? "" } });
  if (res.status === 404) return null;
  if (!res.ok) throw new BotError(`bot answered ${res.status} for ${path}`);
  return (await res.json()) as T;
}

/** Numbers for the home page; null when the bot cannot be reached (the section is then left out). */
export async function getStats(): Promise<Stats | null> {
  "use cache";
  cacheLife(STATS);
  try {
    return await get<Stats>("/api/site/stats");
  } catch {
    return null;
  }
}

/** The plan table; null when the bot cannot be reached (pricing then points to the bot). */
export async function getPlans(): Promise<Plans | null> {
  "use cache";
  cacheLife(STATS);
  try {
    return await get<Plans>("/api/site/plans");
  } catch {
    return null;
  }
}

export type DirectoryQuery = { city?: string; category?: string; q?: string; page?: number };

export async function getDirectory(lang: Locale, query: DirectoryQuery): Promise<Directory> {
  "use cache";
  cacheLife(LISTING);
  const p = new URLSearchParams({ lang });
  if (query.city) p.set("city", query.city);
  if (query.category) p.set("category", query.category);
  if (query.q) p.set("q", query.q);
  if (query.page) p.set("page", String(query.page));
  return (await get<Directory>(`/api/site/shops?${p}`))!;
}

export async function getShop(lang: Locale, slug: string): Promise<ShopPage | null> {
  "use cache";
  cacheLife(LISTING);
  return get<ShopPage>(`/api/site/shops/${encodeURIComponent(slug)}?lang=${lang}`);
}

export async function getShopProducts(slug: string, category: string, page: number): Promise<ProductList | null> {
  "use cache";
  cacheLife(LISTING);
  const p = new URLSearchParams({ page: String(page) });
  if (category) p.set("category", category);
  return get<ProductList>(`/api/site/shops/${encodeURIComponent(slug)}/products?${p}`);
}

export async function getProduct(id: string): Promise<ProductPage | null> {
  "use cache";
  cacheLife(LISTING);
  if (!/^\d{1,9}$/.test(id)) return null;
  return get<ProductPage>(`/api/site/products/${id}`);
}

export async function getSitemap(): Promise<Sitemap> {
  "use cache";
  cacheLife(STATS);
  return (await get<Sitemap>("/api/site/sitemap"))!;
}

export async function getReferrer(slug: string): Promise<Referrer | null> {
  "use cache";
  cacheLife(STATS);
  return get<Referrer>(`/api/site/referrer/${encodeURIComponent(slug)}`);
}

/** A help request from the form, sent on to the admins' Telegram. Not cached. */
export async function notifyAdmins(lead: { name: string; contact: string; sells: string; city: string }): Promise<boolean> {
  try {
    const res = await fetch(base() + "/api/site/notify", {
      method: "POST",
      headers: { "X-Site-Key": process.env.SITE_API_KEY ?? "", "Content-Type": "application/json" },
      body: JSON.stringify(lead),
    });
    return res.ok;
  } catch {
    return false;
  }
}

/** Fetch a picture from the bot for the /img routes. */
export async function botImage(path: string): Promise<Response> {
  return fetch(base() + path);
}
