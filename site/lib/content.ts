import "server-only";
import MarkdownIt from "markdown-it";
import { cacheLife, cacheTag } from "next/cache";
import type { Locale } from "./i18n";
import { service } from "./supabase/service";

/**
 * Testimonials and guides written in the admin page (Supabase). Cached like the bot's data; the admin's changes
 * refresh them at once through the "content" cache tag.
 */

export const CONTENT_TAG = "content";
const LIFE = { stale: 60, revalidate: 3600, expire: 86_400 };

export type Testimonial = { id: number; quote: string; person: string; shop_name: string; shop_slug: string; photo: string | null };
export type PostSummary = { slug: string; title: string; summary: string; cover: string | null; published_at: string };
export type Post = PostSummary & { html: string; updated_at: string };

const md = new MarkdownIt({ html: false, linkify: true, typographer: true }); // html: false escapes raw HTML

/** A file in the "public" storage bucket as an address. */
export function publicFile(path: string | null): string | null {
  if (!path) return null;
  return `${process.env.NEXT_PUBLIC_SUPABASE_URL}/storage/v1/object/public/public/${path.split("/").map(encodeURIComponent).join("/")}`;
}

export async function getTestimonials(lang: Locale): Promise<Testimonial[]> {
  "use cache";
  cacheLife(LIFE);
  cacheTag(CONTENT_TAG);
  try {
    const { data, error } = await service()
      .from("testimonials")
      .select("id, quote_en, quote_am, person, shop_name, shop_slug, photo_path")
      .eq("published", true)
      .order("sort")
      .order("id");
    if (error) throw error;
    return data
      .map((r) => ({
        id: r.id,
        quote: (lang === "am" ? r.quote_am || r.quote_en : r.quote_en || r.quote_am) as string,
        person: r.person,
        shop_name: r.shop_name,
        shop_slug: r.shop_slug,
        photo: publicFile(r.photo_path),
      }))
      .filter((r) => r.quote);
  } catch {
    return []; // the section is left out
  }
}

export async function getPosts(lang: Locale): Promise<PostSummary[]> {
  "use cache";
  cacheLife(LIFE);
  cacheTag(CONTENT_TAG);
  try {
    const { data, error } = await service()
      .from("posts")
      .select("slug, title, summary, cover_path, published_at")
      .eq("lang", lang)
      .not("published_at", "is", null)
      .lte("published_at", new Date().toISOString())
      .order("published_at", { ascending: false })
      .limit(100);
    if (error) throw error;
    return data.map((r) => ({ ...r, cover: publicFile(r.cover_path) }));
  } catch {
    return [];
  }
}

export async function getPost(lang: Locale, slug: string): Promise<Post | null> {
  "use cache";
  cacheLife(LIFE);
  cacheTag(CONTENT_TAG);
  if (!/^[a-z0-9-]{1,80}$/.test(slug)) return null;
  const { data, error } = await service()
    .from("posts")
    .select("slug, title, summary, cover_path, published_at, updated_at, body_md")
    .eq("lang", lang)
    .eq("slug", slug)
    .not("published_at", "is", null)
    .lte("published_at", new Date().toISOString())
    .maybeSingle();
  if (error) throw error;
  if (!data) return null;
  return { ...data, cover: publicFile(data.cover_path), html: md.render(data.body_md) };
}

export async function getPublishedSlugs(): Promise<{ lang: Locale; slug: string }[]> {
  "use cache";
  cacheLife(LIFE);
  cacheTag(CONTENT_TAG);
  try {
    const { data, error } = await service().from("posts").select("lang, slug").not("published_at", "is", null);
    if (error) throw error;
    return data as { lang: Locale; slug: string }[];
  } catch {
    return [];
  }
}
