import EndBand from "@/components/EndBand";
import { meta, pageLang } from "@/lib/page";

export async function generateMetadata() {
  const { lang, t } = await pageLang();
  return meta(lang, "/how-it-works", t.how.title, t.how.sellers.map(([a]) => a).join(" · "));
}

function Steps({ items }: { items: [string, string][] }) {
  return (
    <div className="grid three steps">
      {items.map(([title, text], i) => (
        <div key={title} className="step">
          <span className="num">{i + 1}</span>
          <h3>{title}</h3>
          <p className="muted">{text}</p>
        </div>
      ))}
    </div>
  );
}

export default async function How() {
  const { t } = await pageLang();
  return (
    <>
      <section className="band">
        <div className="wrap">
          <h1>{t.how.title}</h1>
          <h2 style={{ marginTop: 24 }}>{t.how.sellersTitle}</h2>
          <Steps items={t.how.sellers} />
        </div>
      </section>
      <section className="band soft">
        <div className="wrap">
          <h2>{t.how.buyersTitle}</h2>
          <Steps items={t.how.buyers} />
        </div>
      </section>
      <EndBand t={t} />
    </>
  );
}
