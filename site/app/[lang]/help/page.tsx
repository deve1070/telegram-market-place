import { meta, pageLang } from "@/lib/page";
import HelpForm from "./HelpForm";

export async function generateMetadata() {
  const { lang, t } = await pageLang();
  return meta(lang, "/help", t.help.title, t.help.lead);
}

export default async function Help() {
  const { lang, t } = await pageLang();
  const { title, lead, ...form } = t.help;
  return (
    <section className="band">
      <div className="wrap">
        <h1>{title}</h1>
        <p className="lead">{lead}</p>
        <HelpForm lang={lang} t={form} />
      </div>
    </section>
  );
}
