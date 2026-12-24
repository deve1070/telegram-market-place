import Link from "next/link";
import { notFound } from "next/navigation";
import { Suspense } from "react";
import RequestTime from "@/components/RequestTime";
import { Price } from "@/components/ProductCard";
import { ShopLogo } from "@/components/ShopCard";
import { getProduct } from "@/lib/bot";
import type { Dict } from "@/lib/dict";
import { href, type Locale } from "@/lib/i18n";
import { productPhoto } from "@/lib/images";
import { meta, pageLang } from "@/lib/page";
import { SITE_URL } from "@/lib/site";

export async function generateMetadata({ params }: PageProps<"/[lang]/p/[id]">) {
  const { lang, t } = await pageLang();
  const { id } = await params;
  const d = await getProduct(id);
  if (!d) return {};
  const p = d.product;
  const price = `${p.price} ${t.pricing.currency}`;
  return meta(lang, `/p/${id}`, `${p.title} · ${d.shop.name}`, `${price} · ${p.description || d.shop.name}`.slice(0, 200),
    p.photos.length ? productPhoto(p.photos[0]) : undefined);
}

export default async function ProductPage({ params }: PageProps<"/[lang]/p/[id]">) {
  const { lang, t } = await pageLang();
  return (
    <section className="band">
      <div className="wrap">
        <Suspense fallback={<div className="pp" />}>
          <ProductView lang={lang} t={t} params={params} />
        </Suspense>
        <Suspense fallback={null}>
          <RequestTime />
        </Suspense>
      </div>
    </section>
  );
}

async function ProductView({ lang, t, params }: { lang: Locale; t: Dict; params: Promise<{ id: string }> }) {
  const { id } = await params;
  const d = await getProduct(id);
  if (!d) notFound();
  const { product: p, shop } = d;
  const photos = p.photos.map(productPhoto);
  const details: [string, string][] = [
    ...(p.brand ? [[t.product.brand, p.brand] as [string, string]] : []),
    ...(p.condition ? [[t.product.condition, t.product.conditions[p.condition] ?? p.condition] as [string, string]] : []),
    ...Object.entries(p.attributes ?? {}),
  ];
  const jsonLd = {
    "@context": "https://schema.org",
    "@type": "Product",
    name: p.title,
    description: p.description || undefined,
    image: photos.map((u) => SITE_URL + u),
    brand: p.brand ? { "@type": "Brand", name: p.brand } : undefined,
    offers: {
      "@type": "Offer",
      price: p.price,
      priceCurrency: "ETB",
      availability: p.stock > 0 ? "https://schema.org/InStock" : "https://schema.org/OutOfStock",
      url: SITE_URL + href(lang, `/p/${p.id}`),
      seller: { "@type": "Organization", name: shop.name },
    },
  };
  return (
    <div className="pp">
      <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: JSON.stringify(jsonLd).replace(/</g, "\\u003c") }} />
      <div className="gallery">
        {photos.length ? (
          <>
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src={photos[0]} alt={p.title} />
            {photos.length > 1 && (
              <div className="thumbs">
                {photos.slice(1, 6).map((u) => (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img key={u} src={u} alt="" loading="lazy" />
                ))}
              </div>
            )}
          </>
        ) : (
          <div className="card" style={{ aspectRatio: "1" }} />
        )}
      </div>
      <div>
        <h1 style={{ fontSize: "clamp(26px, 3.6vw, 38px)" }}>{p.title}</h1>
        <Price p={p} t={t} />
        <div className="meta-line" style={{ margin: "8px 0 16px" }}>
          {p.stock <= 0 && <span className="badge">{t.product.soldOut}</span>}
          {p.sold && <span>{t.product.sold(p.sold[0], p.sold[1])}</span>}
          {p.sale_ends && <span className="badge sun">⏰ {t.product.saleEnds(p.sale_ends)}</span>}
        </div>
        <div className="actions" style={{ marginTop: 0 }}>
          <a className="btn sun" href={d.link} data-track="buy">
            🛒 {t.product.buy}
          </a>
        </div>
        <p className="small muted" style={{ marginTop: 10 }}>{t.product.howToBuy}</p>

        {p.options.map((o) => (
          <div key={o.name} style={{ marginTop: 18 }}>
            <h3>{o.name}</h3>
            <div className="chips">
              {o.values.map((v) => {
                const inStock = p.variants.some((x) => x.values[o.name] === v && x.stock > 0);
                return (
                  <span key={v} className={inStock ? "" : "out"}>
                    {v}
                  </span>
                );
              })}
            </div>
          </div>
        ))}

        {p.description && (
          <div style={{ marginTop: 22 }}>
            <h3>{t.product.details}</h3>
            <p style={{ whiteSpace: "pre-line" }}>{p.description}</p>
          </div>
        )}
        {details.length > 0 && (
          <dl className="details" style={{ marginTop: 12 }}>
            {details.map(([k, v]) => (
              <div key={k} style={{ display: "contents" }}>
                <dt>{k}</dt>
                <dd>{v}</dd>
              </div>
            ))}
          </dl>
        )}

        <Link href={href(lang, `/shops/${shop.slug}`)} className="card shop-card" style={{ marginTop: 26 }}>
          <ShopLogo name={shop.name} logo={shop.logo} />
          <div>
            <span className="small muted">{t.product.shop}</span>
            <h3>{shop.name}</h3>
            <span className="small muted">📍 {shop.city}</span>
          </div>
        </Link>
      </div>
    </div>
  );
}
