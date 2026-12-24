import Link from "next/link";
import { Suspense } from "react";
import EndBand from "@/components/EndBand";
import ShopCard from "@/components/ShopCard";
import { getDirectory, getStats } from "@/lib/bot";
import { getTestimonials } from "@/lib/content";
import type { Dict } from "@/lib/dict";
import { href, type Locale } from "@/lib/i18n";
import { pageLang } from "@/lib/page";
import { botUrl, money } from "@/lib/site";

export default async function Home() {
  const { lang, t } = await pageLang();
  const featured = t.features.groups.flatMap((g) => g.items).slice(0, 6);
  return (
    <>
      <section className="hero">
        <div className="wrap hero-in">
          <div>
            <h1>{t.home.title}</h1>
            <p className="lead">{t.home.lead}</p>
            <div className="actions">
              <a className="btn sun" href={botUrl()} data-track="start_selling">
                {t.home.cta}
              </a>
              <Link className="btn ghost" href={href(lang, "/shops")}>
                {t.home.browse}
              </Link>
            </div>
            <p className="hint">{t.home.ctaHint}</p>
          </div>
          <Phone lang={lang} />
        </div>
      </section>

      <Suspense fallback={null}>
        <StatsBand t={t} />
      </Suspense>

      <section className="band">
        <div className="wrap">
          <h2>{t.home.problemsTitle}</h2>
          <div className="grid three">
            {t.home.problems.map(([title, text]) => (
              <div key={title} className="card">
                <h3>{title}</h3>
                <p className="muted" style={{ margin: 0 }}>
                  {text}
                </p>
              </div>
            ))}
          </div>
        </div>
      </section>

      <section className="band soft">
        <div className="wrap">
          <h2>{t.home.featuresTitle}</h2>
          <div className="grid">
            {featured.map(([ico, title, text]) => (
              <div key={title} className="feat">
                <span className="ico" aria-hidden>
                  {ico}
                </span>
                <h3>{title}</h3>
                <p>{text}</p>
              </div>
            ))}
          </div>
          <div className="actions">
            <Link className="btn" href={href(lang, "/features")}>
              {t.home.allFeatures}
            </Link>
          </div>
        </div>
      </section>

      <Suspense fallback={null}>
        <Showcase lang={lang} t={t} />
      </Suspense>

      <Suspense fallback={null}>
        <Testimonials lang={lang} t={t} />
      </Suspense>

      <section className="band">
        <div className="wrap faq">
          <h2>{t.home.faqTitle}</h2>
          {t.home.faq.map(([q, a]) => (
            <details key={q}>
              <summary>{q}</summary>
              <p>{a}</p>
            </details>
          ))}
        </div>
      </section>

      <EndBand t={t} />
    </>
  );
}

async function StatsBand({ t }: { t: Dict }) {
  const s = await getStats();
  if (!s || s.shops === 0) return null;
  const items = ([
    [s.shops, t.home.statShops],
    [s.products, t.home.statProducts],
    [s.delivered, t.home.statDelivered],
  ] as [number, string][]).filter(([n]) => n > 0); // a 0 is no proof
  return (
    <section className="band soft" style={{ paddingBlock: 32 }}>
      <div className="wrap">
        <h2 style={{ fontSize: 22 }}>{t.home.statsTitle}</h2>
        <div className="stats">
          {items.map(([n, label]) => (
            <div key={label} className="stat">
              <b>{money(n)}</b>
              <span className="muted">{label}</span>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}

async function Showcase({ lang, t }: { lang: Locale; t: Dict }) {
  let shops;
  try {
    shops = (await getDirectory(lang, {})).shops.slice(0, 6);
  } catch {
    return null;
  }
  if (!shops.length) return null;
  return (
    <section className="band">
      <div className="wrap">
        <h2>{t.home.showcaseTitle}</h2>
        <div className="grid">
          {shops.map((s) => (
            <ShopCard key={s.id} shop={s} lang={lang} t={t} />
          ))}
        </div>
        <div className="actions">
          <Link className="btn ghost" href={href(lang, "/shops")}>
            {t.home.showcaseMore}
          </Link>
        </div>
      </div>
    </section>
  );
}

async function Testimonials({ lang, t }: { lang: Locale; t: Dict }) {
  const items = await getTestimonials(lang);
  if (!items.length) return null;
  return (
    <section className="band soft">
      <div className="wrap">
        <h2>{t.home.testimonialsTitle}</h2>
        <div className="grid">
          {items.map((x) => (
            <figure key={x.id} className="card" style={{ margin: 0 }}>
              <blockquote style={{ margin: "0 0 14px", fontSize: 17 }}>“{x.quote}”</blockquote>
              <figcaption className="shop-card">
                {/* eslint-disable-next-line @next/next/no-img-element */}
                {x.photo ? <img className="logo-img" src={x.photo} alt="" loading="lazy" /> : null}
                <span>
                  <b>{x.person}</b>
                  {x.shop_name && (
                    <span className="small muted" style={{ display: "block" }}>
                      {x.shop_slug ? <Link href={href(lang, `/shops/${x.shop_slug}`)}>{x.shop_name}</Link> : x.shop_name}
                    </span>
                  )}
                </span>
              </figcaption>
            </figure>
          ))}
        </div>
      </div>
    </section>
  );
}

/** A drawn phone with a channel post and its Buy button, then the order the seller receives. */
function Phone({ lang }: { lang: Locale }) {
  const am = lang === "am";
  return (
    <div className="phone" aria-hidden>
      <div className="screen">
        <div className="chan">
          <span className="ava" />
          <div>
            <b>Selam Fashion</b>
            <small>{am ? "12.4ሺ ተከታዮች" : "12.4K subscribers"}</small>
          </div>
        </div>
        <div className="feed">
          <div className="post">
            <div className="shot">👟</div>
            <div className="cap">
              <b>{am ? "የሩጫ ጫማ" : "Running shoes"}</b>
              <br />
              <b>2 400 {am ? "ብር" : "ETB"}</b> <s>3 000</s>
              <div className="meta">{am ? "መጠን 39–44 · 🔥 37 ተሽጧል" : "Sizes 39–44 · 🔥 37 sold"}</div>
            </div>
            <span className="buy">🛒 {am ? "ግዛ" : "Buy"}</span>
          </div>
          <div className="toast">
            🛍 <b>{am ? "አዲስ ትዕዛዝ M-482910" : "New order M-482910"}</b>
            <br />
            {am ? "የሩጫ ጫማ፣ መጠን 42 · ቦሌ · 💵 ሲደርስ ክፍያ" : "Running shoes, size 42 · Bole · 💵 Cash on delivery"}
          </div>
        </div>
      </div>
    </div>
  );
}
