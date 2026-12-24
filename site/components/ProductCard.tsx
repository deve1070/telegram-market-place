import Link from "next/link";
import type { Dict } from "@/lib/dict";
import { href, type Locale } from "@/lib/i18n";
import { productPhoto } from "@/lib/images";
import { money } from "@/lib/site";
import type { Product } from "@/lib/types";

export function Price({ p, t }: { p: Product; t: Dict }) {
  return (
    <span className="amount">
      {p.price_varies && <small className="muted">{t.product.from} </small>}
      {money(p.price)} {t.pricing.currency}
      {p.compare_at && <s>{money(p.compare_at)}</s>}
    </span>
  );
}

export default function ProductCard({ p, lang, t }: { p: Product; lang: Locale; t: Dict }) {
  return (
    <Link href={href(lang, `/p/${p.id}`)} className="pcard">
      {p.photos.length ? (
        // eslint-disable-next-line @next/next/no-img-element
        <img className="ph" src={productPhoto(p.photos[0])} alt="" loading="lazy" />
      ) : (
        <div className="ph" />
      )}
      <div className="body">
        <span className="title">{p.title}</span>
        <Price p={p} t={t} />
        <span className="small muted">
          {p.stock <= 0 ? t.product.soldOut : p.sold ? t.product.sold(p.sold[0], p.sold[1]) : ""}
        </span>
      </div>
    </Link>
  );
}
