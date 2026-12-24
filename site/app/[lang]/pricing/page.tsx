import { Suspense } from "react";
import { getPlans } from "@/lib/bot";
import type { Dict } from "@/lib/dict";
import { meta, pageLang } from "@/lib/page";
import { botUrl, money } from "@/lib/site";
import type { Plan } from "@/lib/types";

export async function generateMetadata() {
  const { lang, t } = await pageLang();
  return meta(lang, "/pricing", t.nav.pricing, t.pricing.lead);
}

export default async function Pricing() {
  const { t } = await pageLang();
  return (
    <section className="band">
      <div className="wrap">
        <h1>{t.pricing.title}</h1>
        <p className="lead">{t.pricing.lead}</p>
        <Suspense fallback={null}>
          <PlanTable t={t} />
        </Suspense>
        <div className="note">🎁 {t.pricing.referral}</div>
      </div>
    </section>
  );
}

function rows(p: Plan, t: Dict): [string, boolean][] {
  return [
    [t.pricing.products(p.products), true],
    [t.pricing.posts(p.posts_per_day), true],
    [t.pricing.basics, true],
    [t.pricing.promotions, p.promotions],
    [t.pricing.insights, p.insights],
    [t.pricing.offers(p.offers_per_week), p.offers_per_week > 0],
    [t.pricing.helpers(p.helpers), p.helpers > 0],
    [t.pricing.featured, p.featured],
  ];
}

async function PlanTable({ t }: { t: Dict }) {
  const data = await getPlans();
  if (!data) return <p className="note">{t.pricing.unavailable}</p>;
  return (
    <>
      <div className="plans">
        {data.plans.map((p) => (
          <div key={p.key} className={`card plan${p.featured ? " pro" : ""}`}>
            <h3>{p.name}</h3>
            <div className="price">
              {money(p.price)} {t.pricing.currency} <small>{t.pricing.perMonth}</small>
            </div>
            <ul>
              {rows(p, t).map(([text, ok]) => (
                <li key={text} className={ok ? "" : "no"}>
                  {text}
                </li>
              ))}
            </ul>
            <a className={`btn${p.featured ? "" : " ghost"}`} href={botUrl()} data-track={`plan_${p.key}`}>
              {t.pricing.choose}
            </a>
          </div>
        ))}
      </div>
      {data.boost && <div className="note">⭐ {t.pricing.boost(data.boost.price, data.boost.days)}</div>}
    </>
  );
}
