import { Suspense } from "react";
import { publicFile } from "@/lib/content";
import { deleteTestimonial, saveTestimonial } from "../actions";
import { requireAdmin } from "../guard";
import SubmitForm from "../SubmitForm";

type Row = { id: number; quote_en: string; quote_am: string; person: string; shop_name: string; shop_slug: string; photo_path: string | null; published: boolean; sort: number };

export default function Testimonials(props: PageProps<"/admin/testimonials">) {
  return (
    <Suspense fallback={<p className="muted">Loading…</p>}>
      <List searchParams={props.searchParams} />
    </Suspense>
  );
}

function Fields({ r }: { r?: Row }) {
  return (
    <>
      {r && <input type="hidden" name="id" value={r.id} />}
      <div className="field"><label>Quote in English</label><textarea name="quote_en" rows={3} maxLength={600} defaultValue={r?.quote_en} /></div>
      <div className="field"><label>Quote in Amharic</label><textarea name="quote_am" rows={3} maxLength={600} defaultValue={r?.quote_am} /></div>
      <div className="field"><label>Seller&apos;s name</label><input name="person" required maxLength={80} defaultValue={r?.person} /></div>
      <div className="field"><label>Shop name</label><input name="shop_name" maxLength={100} defaultValue={r?.shop_name} /></div>
      <div className="field"><label>Shop address in the bot (slug, links to its page when listed)</label><input name="shop_slug" maxLength={30} defaultValue={r?.shop_slug} /></div>
      <div className="field"><label>Photo (JPEG, PNG or WebP, up to 4 MB)</label><input name="photo" type="file" accept="image/jpeg,image/png,image/webp" /></div>
      <div className="field"><label>Order (smaller first)</label><input name="sort" type="number" defaultValue={r?.sort ?? 0} /></div>
      <label><input name="published" type="checkbox" defaultChecked={r?.published} /> Show on the website (only with the seller&apos;s permission)</label>
    </>
  );
}

async function List({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  const { db } = await requireAdmin();
  const edit = Number((await searchParams).edit) || 0;
  const { data } = await db.from("testimonials").select("*").order("sort").order("id");
  const rows = (data ?? []) as Row[];
  const editing = rows.find((r) => r.id === edit);
  return (
    <>
      <h1>Testimonials</h1>
      <table className="table">
        <tbody>
          {rows.map((r) => (
            <tr key={r.id} className={r.published ? "" : "done"}>
              <td style={{ width: 56 }}>
                {/* eslint-disable-next-line @next/next/no-img-element */}
                {r.photo_path && <img className="logo-img" style={{ width: 44, height: 44 }} src={publicFile(r.photo_path)!} alt="" />}
              </td>
              <td><b>{r.person}</b> {r.shop_name && `· ${r.shop_name}`}<br /><span className="small">{r.quote_en || r.quote_am}</span></td>
              <td>{r.published ? "shown" : "hidden"}</td>
              <td style={{ whiteSpace: "nowrap" }}>
                <a className="btn ghost small" href={`/admin/testimonials?edit=${r.id}`}>Edit</a>{" "}
                <form action={deleteTestimonial} className="inline">
                  <input type="hidden" name="id" value={r.id} />
                  <button className="btn ghost small">Delete</button>
                </form>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <h2 style={{ marginTop: 32 }}>{editing ? `Edit: ${editing.person}` : "Add a testimonial"}</h2>
      <SubmitForm key={editing?.id ?? "new"} action={saveTestimonial} button={editing ? "Save" : "Add"}>
        <Fields r={editing} />
      </SubmitForm>
    </>
  );
}
