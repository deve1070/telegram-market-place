import Link from "next/link";
import { Suspense } from "react";
import type { Dict } from "@/lib/dict";
import { href, type Locale } from "@/lib/i18n";
import { botUrl } from "@/lib/site";
import LangSwitch from "./LangSwitch";
import WebMark from "./WebMark";

export default function Header({ lang, t }: { lang: Locale; t: Dict }) {
  const links: [string, string][] = [
    ["/features", t.nav.features],
    ["/pricing", t.nav.pricing],
    ["/how-it-works", t.nav.how],
    ["/shops", t.nav.shops],
    ["/blog", t.nav.blog],
    ["/help", t.nav.help],
  ];
  return (
    <header className="top">
      <div className="wrap top-in">
        <Link href={href(lang, "/")} className="logo">
          <WebMark /> {t.brand}
        </Link>
        <nav className="nav-wide" aria-label={t.nav.menu}>
          {links.map(([path, label]) => (
            <Link key={path} href={href(lang, path)}>
              {label}
            </Link>
          ))}
        </nav>
        <details className="menu">
          <summary>{t.nav.menu}</summary>
          <nav aria-label={t.nav.menu}>
            {links.map(([path, label]) => (
              <Link key={path} href={href(lang, path)}>
                {label}
              </Link>
            ))}
            <a href={botUrl()}>{t.nav.open}</a>
          </nav>
        </details>
        <div className="top-end">
          <Suspense fallback={<div className="lang" />}>
            <LangSwitch lang={lang} label={t.nav.language} />
          </Suspense>
          <a className="btn sun small" href={botUrl()} data-track="open_bot">
            {t.nav.open}
          </a>
        </div>
      </div>
    </header>
  );
}
