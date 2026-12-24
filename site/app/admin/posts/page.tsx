import Link from "next/link";
import { Suspense } from "react";
import { requireAdmin } from "../guard";

export default function Posts() {
  return (
    <Suspense fallback={<p className="muted">Loading…</p>}>
      <List />
    </Suspense>
  );
}

async function List() {
  const { db } = await requireAdmin();
  const { data } = await db.from("posts").select("id, lang, slug, title, published_at, updated_at").order("updated_at", { ascending: false });
  return (
    <>
      <div className="actions" style={{ marginTop: 0, justifyContent: "space-between" }}>
        <h1 style={{ margin: 0 }}>Guides</h1>
        <Link className="btn" href="/admin/posts/new">New guide</Link>
      </div>
      <table className="table" style={{ marginTop: 16 }}>
        <thead><tr><th>Title</th><th>Language</th><th>Address</th><th>Status</th></tr></thead>
        <tbody>
          {(data ?? []).map((p) => (
            <tr key={p.id} className={p.published_at ? "" : "done"}>
              <td><Link href={`/admin/posts/${p.id}`}>{p.title}</Link></td>
              <td>{p.lang}</td>
              <td>{p.lang === "am" ? "/am" : ""}/blog/{p.slug}</td>
              <td>{p.published_at ? `published ${p.published_at.slice(0, 10)}` : "draft"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  );
}
