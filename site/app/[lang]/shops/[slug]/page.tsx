import type { CSSProperties } from "react";
import Link from "next/link";
import { notFound } from "next/navigation";
import { Suspense } from "react";
import RequestTime from "@/components/RequestTime";
import ProductCard from "@/components/ProductCard";
import { ShopLogo, Stars } from "@/components/ShopCard";
import { getShop, getShopProducts } from "@/lib/bot";
import type { Dict } from "@/lib/dict";
import { href, type Locale } from "@/lib/i18n";
import { shopImage } from "@/lib/images";
import { meta, pageLang } from "@/lib/page";
import { money, SITE_URL } from "@/lib/site";

export async function generateMetadata({ params }: PageProps<"/[lang]/shops/[slug]">) {
  const { lang } = await pageLang();
  const { slug } = await params;
  const d = await getShop(lang, slug);
  if (!d) return {};
  return meta(lang, `/shops/${slug}`, `${d.shop.name} · ${d.shop.city}`, d.shop.description || d.shop.name,
    shopImage(d.profile.cover ?? d.shop.logo) ?? undefined);
}

export default async function ShopPage({ params, searchParams }: PageProps<"/[lang]/shops/[slug]">) {
  const { lang, t } = await pageLang();
  return (
    <>
      <Suspense fallback={<div className="cover" />}>
        <ShopView lang={lang} t={t} params={params} searchParams={searchParams} />
      </Suspense>
      <Suspense fallback={null}>
        <RequestTime />
      </Suspense>
    </>
  );
}

type Props = {
  lang: Locale;
  t: Dict;
  params: Promise<{ slug: string }>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
};

async function ShopView({ lang, t, params, searchParams }: Props) {
  const { slug } = await params;
  const q = await searchParams;
  const category = typeof q.category === "string" && /^\d+$/.test(q.category) ? q.category : "";
  const page = typeof q.page === "string" && /^\d+$/.test(q.page) ? Math.min(Number(q.page), 1000) : 0;
  const [d, list] = await Promise.all([getShop(lang, slug), getShopProducts(slug, category, page)]);
  if (!d || !list) notFound();
  const { shop, profile } = d;
  const cover = shopImage(profile.cover);
  const base = href(lang, `/shops/${slug}`);
  const pageHref = (cat: string, p = 0) => {
    const s = new URLSearchParams({ ...(cat && { category: cat }), ...(p && { page: String(p) }) }).toString();
    return s ? `${base}?${s}` : base;
  };
  const jsonLd = {
    "@context": "https://schema.org",
    "@type": "Store",
    name: shop.name,
    description: shop.description || undefined,
    address: { "@type": "PostalAddress", addressLocality: shop.city, addressCountry: "ET" },
    url: SITE_URL + base,
    image: cover ? SITE_URL + cover : undefined,
    ...(shop.rating_count && {
      aggregateRating: { "@type": "AggregateRating", ratingValue: shop.rating, reviewCount: shop.rating_count },
    }),
  };
  return (
    <>
      <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: JSON.stringify(jsonLd).replace(/</g, "\\u003c") }} />
      <div className="cover" style={cover ? ({ "--cover": `url(${cover})` } as CSSProperties) : undefined} />
      <section className="band" style={{ paddingTop: 0 }}>
        <div className="wrap">
          <div className="shop-head">
            <ShopLogo name={shop.name} logo={shop.logo} big />
            <div className="grow">
              <h1 style={{ marginBottom: 4 }}>
                {shop.name} {shop.verified && <span title={t.shops.verified}>✔️</span>}
              </h1>
              <div className="meta-line">
                <span>📍 {shop.city}</span>
                <Stars rating={shop.rating} count={shop.rating_count} />
                {profile.delivered > 0 && <span>{t.shops.delivered(profile.delivered)}</span>}
                {shop.verified && <span className="badge ok">{t.shops.verified}</span>}
              </div>
            </div>
            <a className="btn sun" href={d.link} data-track="open_shop">
              {t.shops.open}
            </a>
          </div>
          {shop.description && <p className="lead" style={{ marginTop: 18 }}>{shop.description}</p>}
          <div className="chips" style={{ marginTop: 12 }}>
            {d.deals.map((x) => (
              <span key={x.min_qty}>📦 {t.shops.deal(x.min_qty, x.percent)}</span>
            ))}
            {d.free_delivery_over !== null && <span>🚚 {t.shops.freeOver(money(d.free_delivery_over))}</span>}
            {d.cash_on_delivery && <span>💵 {t.shops.cod}</span>}
          </div>

          {d.categories.length > 1 && (
            <nav className="tabs" aria-label={t.shops.category}>
              <Link href={pageHref("")} aria-current={!category ? "page" : undefined}>
                {t.shops.allProducts}
              </Link>
              {d.categories.map((c) => (
                <Link key={c.id} href={pageHref(String(c.id))} aria-current={category === String(c.id) ? "page" : undefined}>
                  {c.name}
                </Link>
              ))}
            </nav>
          )}
          {list.items.length ? (
            <div className="products">
              {list.items.map((p) => (
                <ProductCard key={p.id} p={p} lang={lang} t={t} />
              ))}
            </div>
          ) : (
            <p className="muted">{t.shops.noProducts}</p>
          )}
          {list.has_more && (
            <div className="actions">
              <Link className="btn ghost" href={pageHref(category, page + 1)}>
                {t.shops.moreProducts}
              </Link>
            </div>
          )}

          {(profile.hours || profile.address || profile.policy) && (
            <div className="grid three" style={{ marginTop: 40 }}>
              {profile.hours && (
                <div className="card">
                  <h3>{t.shops.hours}</h3>
                  <p className="muted" style={{ margin: 0 }}>{profile.hours}</p>
                </div>
              )}
              {profile.address && (
                <div className="card">
                  <h3>{t.shops.address}</h3>
                  <p className="muted" style={{ margin: 0 }}>{profile.address}</p>
                </div>
              )}
              {profile.policy && (
                <div className="card">
                  <h3>{t.shops.policy}</h3>
                  <p className="muted" style={{ margin: 0, whiteSpace: "pre-line" }}>{profile.policy}</p>
                </div>
              )}
            </div>
          )}
        </div>
      </section>
    </>
  );
}
