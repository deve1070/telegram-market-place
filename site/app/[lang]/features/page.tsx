import EndBand from "@/components/EndBand";
import { meta, pageLang } from "@/lib/page";

export async function generateMetadata() {
  const { lang, t } = await pageLang();
  return meta(lang, "/features", t.features.title, t.features.lead);
}

export default async function Features() {
  const { t } = await pageLang();
  return (
    <>
      <section className="band">
        <div className="wrap">
          <h1>{t.features.title}</h1>
          <p className="lead">{t.features.lead}</p>
        </div>
      </section>
      {t.features.groups.map((g, i) => (
        <section key={g.title} className={`band${i % 2 ? "" : " soft"}`}>
          <div className="wrap">
            <h2>{g.title}</h2>
            <div className="grid">
              {g.items.map(([ico, title, text]) => (
                <div key={title} className="feat">
                  <span className="ico" aria-hidden>
                    {ico}
                  </span>
                  <h3>{title}</h3>
                  <p>{text}</p>
                </div>
              ))}
            </div>
          </div>
        </section>
      ))}
      <EndBand t={t} />
    </>
  );
}
