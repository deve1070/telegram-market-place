import Link from "next/link";
import { Suspense } from "react";
import ShopCard from "@/components/ShopCard";
import { getDirectory } from "@/lib/bot";
import type { Dict } from "@/lib/dict";
import { href, type Locale } from "@/lib/i18n";
import { meta, pageLang } from "@/lib/page";

export async function generateMetadata() {
  const { lang, t } = await pageLang();
  return meta(lang, "/shops", t.shops.title, t.shops.lead);
}

type Query = Record<string, string | string[] | undefined>;
const one = (v: string | string[] | undefined) => (typeof v === "string" ? v.slice(0, 60) : "");

export default async function Shops({ searchParams }: PageProps<"/[lang]/shops">) {
  const { lang, t } = await pageLang();
  return (
    <section className="band">
      <div className="wrap">
        <h1>{t.shops.title}</h1>
        <p className="lead">{t.shops.lead}</p>
        <Suspense fallback={<p className="muted">…</p>}>
          <Directory lang={lang} t={t} searchParams={searchParams} />
        </Suspense>
      </div>
    </section>
  );
}

async function Directory({ lang, t, searchParams }: { lang: Locale; t: Dict; searchParams: Promise<Query> }) {
  const q = await searchParams;
  const query = {
    city: one(q.city),
    category: /^\d+$/.test(one(q.category)) ? one(q.category) : "",
    q: one(q.q),
    page: /^\d+$/.test(one(q.page)) ? Math.min(Number(one(q.page)), 1000) : 0,
  };
  const d = await getDirectory(lang, query);
  const next = new URLSearchParams({ ...(query.city && { city: query.city }), ...(query.category && { category: query.category }), ...(query.q && { q: query.q }), page: String(query.page + 1) });
  return (
    <>
      <form className="filters" action={href(lang, "/shops")}>
        <div className="field">
          <label htmlFor="f-q">{t.shops.search}</label>
          <input id="f-q" name="q" defaultValue={query.q} maxLength={60} type="search" />
        </div>
        <div className="field">
          <label htmlFor="f-city">{t.shops.city}</label>
          <select id="f-city" name="city" defaultValue={query.city}>
            <option value="">{t.shops.all}</option>
            {d.cities.map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </select>
        </div>
        <div className="field">
          <label htmlFor="f-cat">{t.shops.category}</label>
          <select id="f-cat" name="category" defaultValue={query.category}>
            <option value="">{t.shops.all}</option>
            {d.categories.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>
        </div>
        <button className="btn">{t.shops.filter}</button>
      </form>
      {d.shops.length ? (
        <div className="grid">
          {d.shops.map((s) => (
            <ShopCard key={s.id} shop={s} lang={lang} t={t} />
          ))}
        </div>
      ) : (
        <p className="card" style={{ marginTop: 24 }}>
          {t.shops.none}
        </p>
      )}
      {d.has_more && (
        <div className="actions">
          <Link className="btn ghost" href={`${href(lang, "/shops")}?${next}`}>
            {t.shops.more}
          </Link>
        </div>
      )}
      <div className="actions">
        <Link href={href(lang, "/help")} className="small">
          {t.shops.listYours}
        </Link>
      </div>
    </>
  );
}
