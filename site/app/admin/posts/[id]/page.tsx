import { notFound } from "next/navigation";
import { Suspense } from "react";
import { deletePost, savePost } from "../../actions";
import { requireAdmin } from "../../guard";
import SubmitForm from "../../SubmitForm";

type Post = { id: number; lang: string; slug: string; title: string; summary: string; body_md: string; published_at: string | null };

export default function EditPost(props: PageProps<"/admin/posts/[id]">) {
  return (
    <Suspense fallback={<p className="muted">Loading…</p>}>
      <Editor params={props.params} />
    </Suspense>
  );
}

/** /admin/posts/new writes a new guide; /admin/posts/<id> edits one. */
async function Editor({ params }: { params: Promise<{ id: string }> }) {
  const { db } = await requireAdmin();
  const { id } = await params;
  let p: Post | null = null;
  if (id !== "new") {
    const { data } = await db.from("posts").select("*").eq("id", Number(id)).maybeSingle();
    if (!data) notFound();
    p = data as Post;
  }
  return (
    <>
      <h1>{p ? `Edit: ${p.title}` : "New guide"}</h1>
      <SubmitForm action={savePost} button="Save">
        {p && <input type="hidden" name="id" value={p.id} />}
        {p?.published_at && <input type="hidden" name="published_at" value={p.published_at} />}
        <div className="field">
          <label>Language</label>
          <select name="lang" defaultValue={p?.lang ?? "en"}><option value="en">English</option><option value="am">Amharic</option></select>
        </div>
        <div className="field"><label>Title</label><input name="title" required maxLength={160} defaultValue={p?.title} /></div>
        <div className="field"><label>Address (e.g. sell-more-on-telegram)</label><input name="slug" required maxLength={80} pattern="[a-z0-9]+(-[a-z0-9]+)*" defaultValue={p?.slug} /></div>
        <div className="field"><label>Summary (shown in the list and link previews)</label><textarea name="summary" rows={2} maxLength={300} defaultValue={p?.summary} /></div>
        <div className="field">
          <label>Text, in Markdown: ## heading, **bold**, - list item, [link](https://…), ![picture](https://…)</label>
          <textarea name="body_md" rows={22} defaultValue={p?.body_md} style={{ fontFamily: "ui-monospace, monospace" }} />
        </div>
        <div className="field"><label>Cover picture (JPEG, PNG or WebP, up to 4 MB)</label><input name="cover" type="file" accept="image/jpeg,image/png,image/webp" /></div>
        <label><input name="published" type="checkbox" defaultChecked={!!p?.published_at} /> Published</label>
      </SubmitForm>
      {p && (
        <form action={deletePost} style={{ marginTop: 24 }}>
          <input type="hidden" name="id" value={p.id} />
          <button className="btn ghost small">Delete this guide</button>
        </form>
      )}
    </>
  );
}
