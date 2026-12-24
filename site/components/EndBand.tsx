import type { Dict } from "@/lib/dict";
import { botUrl } from "@/lib/site";

export default function EndBand({ t }: { t: Dict }) {
  return (
    <section className="band blue center">
      <div className="wrap">
        <h2>{t.home.endTitle}</h2>
        <p className="lead">{t.home.endText}</p>
        <div className="actions" style={{ justifyContent: "center" }}>
          <a className="btn sun" href={botUrl()} data-track="start_selling">
            {t.home.cta}
          </a>
        </div>
      </div>
    </section>
  );
}
