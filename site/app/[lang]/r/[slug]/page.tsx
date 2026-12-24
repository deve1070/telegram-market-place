import { notFound } from "next/navigation";
import { Suspense } from "react";
import { getReferrer } from "@/lib/bot";
import type { Dict } from "@/lib/dict";
import { pageLang } from "@/lib/page";

export const metadata = { robots: { index: false } }; // invitation pages are for people, not search results

export default async function Referral({ params }: PageProps<"/[lang]/r/[slug]">) {
  const { t } = await pageLang();
  return (
    <section className="hero">
      <div className="wrap">
        <Suspense fallback={null}>
          <Invite t={t} params={params} />
        </Suspense>
      </div>
    </section>
  );
}

async function Invite({ t, params }: { t: Dict; params: Promise<{ slug: string }> }) {
  const ref = await getReferrer((await params).slug);
  if (!ref) notFound();
  return (
    <div style={{ maxWidth: 680 }}>
      <h1>{t.referral.title(ref.name)}</h1>
      <p className="lead">{t.referral.lead}</p>
      <div className="actions">
        <a className="btn sun" href={ref.link} data-track="referral_open">
          {t.referral.cta}
        </a>
      </div>
      <p className="hint">{t.home.ctaHint}</p>
    </div>
  );
}
