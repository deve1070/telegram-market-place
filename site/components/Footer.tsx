import Link from "next/link";
import type { Dict } from "@/lib/dict";
import { href, type Locale } from "@/lib/i18n";
import WebMark from "./WebMark";

export default function Footer({ lang, t }: { lang: Locale; t: Dict }) {
  return (
    <footer className="foot">
      <div className="wrap foot-in">
        <div>
          <b>
            <WebMark size={20} /> {t.brand} · {t.tagline}
          </b>
          <p>{t.footer.name}</p>
          <p>{t.footer.rights}</p>
          <p>{t.footer.languages}</p>
        </div>
        <nav aria-label={t.footer.sellers}>
          <h2>{t.footer.sellers}</h2>
          <Link href={href(lang, "/features")}>{t.nav.features}</Link>
          <Link href={href(lang, "/pricing")}>{t.nav.pricing}</Link>
          <Link href={href(lang, "/calculator")}>{t.footer.calculator}</Link>
          <Link href={href(lang, "/blog")}>{t.nav.blog}</Link>
          <Link href={href(lang, "/help")}>{t.nav.help}</Link>
        </nav>
        <nav aria-label={t.footer.buyers}>
          <h2>{t.footer.buyers}</h2>
          <Link href={href(lang, "/shops")}>{t.nav.shops}</Link>
          <Link href={href(lang, "/how-it-works")}>{t.nav.how}</Link>
        </nav>
      </div>
    </footer>
  );
}
