import Link from "next/link";
import type { Dict } from "@/lib/dict";
import { href, type Locale } from "@/lib/i18n";
import { shopImage } from "@/lib/images";
import type { ListedShop } from "@/lib/types";

export function ShopLogo({ name, logo, big }: { name: string; logo: string | null; big?: boolean }) {
  const src = shopImage(logo);
  const cls = big ? "logo-img big" : "logo-img";
  // eslint-disable-next-line @next/next/no-img-element
  return src ? <img className={cls} src={src} alt="" loading="lazy" /> : <span className={cls} aria-hidden>{name.slice(0, 1)}</span>;
}

export function Stars({ rating, count }: { rating: number; count: number }) {
  return count ? <span>⭐ {rating.toFixed(1)} ({count})</span> : null;
}

export default function ShopCard({ shop, lang, t }: { shop: ListedShop; lang: Locale; t: Dict }) {
  return (
    <Link href={href(lang, `/shops/${shop.slug}`)} className="card shop-card">
      <ShopLogo name={shop.name} logo={shop.logo} />
      <div>
        <h3>
          {shop.name} {shop.verified && <span title={t.shops.verified}>✔️</span>}
        </h3>
        <div className="meta-line">
          <span>📍 {shop.city}</span>
          <span>{t.shops.products(shop.products)}</span>
          <Stars rating={shop.rating} count={shop.rating_count} />
          {shop.featured && <span className="badge sun">{t.shops.featured}</span>}
        </div>
      </div>
    </Link>
  );
}
