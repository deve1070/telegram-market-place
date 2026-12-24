import en from "@/lib/dict/en";
import am from "@/lib/dict/am";

/** The 404 text in both languages: a 404 page does not know which language the visitor came from. */
export default function NotFoundBody() {
  return (
    <section className="band center">
      <div className="wrap">
        <h1>
          {en.notFound.title} · <span lang="am">{am.notFound.title}</span>
        </h1>
        <p className="lead">{en.notFound.text}</p>
        <p className="lead" lang="am">
          {am.notFound.text}
        </p>
        {/* plain links: these pages may sit outside the [lang] root layout, so a client-side switch is not possible */}
        <div className="actions" style={{ justifyContent: "center" }}>
          {/* eslint-disable-next-line @next/next/no-html-link-for-pages */}
          <a className="btn" href="/">
            {en.notFound.home}
          </a>
          {/* eslint-disable-next-line @next/next/no-html-link-for-pages */}
          <a className="btn ghost" href="/am" lang="am">
            {am.notFound.home}
          </a>
        </div>
      </div>
    </section>
  );
}
