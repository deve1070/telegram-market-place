"use server";

import { redirect } from "next/navigation";
import { updateTag } from "next/cache";
import { CONTENT_TAG } from "@/lib/content";
import { currentAdmin, userClient } from "@/lib/supabase/user";

/** Every change runs as the signed-in admin, so row-level security checks it again in the database. */

export type FormState = { error: string | null };

const text = (form: FormData, name: string, max: number) => String(form.get(name) ?? "").trim().slice(0, max);

async function admin() {
  if (!(await currentAdmin())) redirect("/admin/login");
  return userClient();
}

export async function signIn(_prev: FormState, form: FormData): Promise<FormState> {
  const db = await userClient();
  const { error } = await db.auth.signInWithPassword({ email: text(form, "email", 200), password: String(form.get("password") ?? "") });
  if (error) {
    // the visitor only learns that sign-in failed; the log says why (wrong password, unconfirmed, a wrong key, ...)
    console.error("admin sign-in failed:", error.code ?? "", error.message);
    return { error: "Wrong email or password." };
  }
  if (!(await currentAdmin())) {
    await db.auth.signOut();
    return { error: "This account is not an admin." };
  }
  redirect("/admin");
}

export async function signOut() {
  await (await userClient()).auth.signOut();
  redirect("/admin/login");
}

export async function markContacted(form: FormData) {
  const db = await admin();
  const done = form.get("done") === "1";
  await db.from("leads").update({ contacted_at: done ? new Date().toISOString() : null }).eq("id", Number(form.get("id")));
  redirect("/admin");
}

/** Uploads a picture to the "public" bucket and returns its path, or null when none was chosen. */
async function upload(db: Awaited<ReturnType<typeof userClient>>, file: FormDataEntryValue | null, folder: string) {
  if (!(file instanceof File) || file.size === 0) return null;
  if (!/^image\/(jpeg|png|webp)$/.test(file.type) || file.size > 4_000_000) throw new Error("Pictures must be JPEG, PNG or WebP, at most 4 MB.");
  const ext = file.type.split("/")[1].replace("jpeg", "jpg");
  const path = `${folder}/${crypto.randomUUID()}.${ext}`;
  const { error } = await db.storage.from("public").upload(path, file, { contentType: file.type });
  if (error) throw new Error(error.message);
  return path;
}

export async function saveTestimonial(_prev: FormState, form: FormData): Promise<FormState> {
  const db = await admin();
  const row: Record<string, unknown> = {
    quote_en: text(form, "quote_en", 600),
    quote_am: text(form, "quote_am", 600),
    person: text(form, "person", 80),
    shop_name: text(form, "shop_name", 100),
    shop_slug: text(form, "shop_slug", 30).toLowerCase(),
    published: form.get("published") === "on",
    sort: Number(form.get("sort")) || 0,
  };
  if (!row.person || (!row.quote_en && !row.quote_am)) return { error: "A name and a quote in at least one language are needed." };
  try {
    const photo = await upload(db, form.get("photo"), "testimonials");
    if (photo) row.photo_path = photo;
  } catch (e) {
    return { error: (e as Error).message };
  }
  const id = Number(form.get("id"));
  const { error } = id ? await db.from("testimonials").update(row).eq("id", id) : await db.from("testimonials").insert(row);
  if (error) return { error: error.message };
  updateTag(CONTENT_TAG);
  redirect("/admin/testimonials");
}

export async function deleteTestimonial(form: FormData) {
  const db = await admin();
  await db.from("testimonials").delete().eq("id", Number(form.get("id")));
  updateTag(CONTENT_TAG);
  redirect("/admin/testimonials");
}

export async function savePost(_prev: FormState, form: FormData): Promise<FormState> {
  const db = await admin();
  const row: Record<string, unknown> = {
    lang: form.get("lang") === "am" ? "am" : "en",
    slug: text(form, "slug", 80).toLowerCase(),
    title: text(form, "title", 160),
    summary: text(form, "summary", 300),
    body_md: String(form.get("body_md") ?? "").slice(0, 100_000),
    updated_at: new Date().toISOString(),
  };
  if (!/^[a-z0-9]+(-[a-z0-9]+)*$/.test(row.slug as string)) return { error: "The address may use only a–z, 0–9 and single dashes, e.g. sell-more-on-telegram." };
  if (!row.title) return { error: "A title is needed." };
  const publish = form.get("published") === "on";
  const wasPublished = String(form.get("published_at") ?? "");
  row.published_at = publish ? wasPublished || new Date().toISOString() : null;
  try {
    const cover = await upload(db, form.get("cover"), "posts");
    if (cover) row.cover_path = cover;
  } catch (e) {
    return { error: (e as Error).message };
  }
  const id = Number(form.get("id"));
  const { error } = id ? await db.from("posts").update(row).eq("id", id) : await db.from("posts").insert(row);
  if (error) return { error: error.code === "23505" ? "Another guide in this language already uses this address." : error.message };
  updateTag(CONTENT_TAG);
  redirect("/admin/posts");
}

export async function deletePost(form: FormData) {
  const db = await admin();
  await db.from("posts").delete().eq("id", Number(form.get("id")));
  updateTag(CONTENT_TAG);
  redirect("/admin/posts");
}
