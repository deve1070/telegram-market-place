import Link from "next/link";
import { Suspense } from "react";
import { getPosts } from "@/lib/content";
import type { Dict } from "@/lib/dict";
import { href, type Locale } from "@/lib/i18n";
import { meta, pageLang } from "@/lib/page";

export async function generateMetadata() {
  const { lang, t } = await pageLang();
  return meta(lang, "/blog", t.blog.title, t.blog.lead);
}

export default async function Blog() {
  const { lang, t } = await pageLang();
  return (
    <section className="band">
      <div className="wrap">
        <h1>{t.blog.title}</h1>
        <p className="lead">{t.blog.lead}</p>
        <Suspense fallback={null}>
          <PostList lang={lang} t={t} />
        </Suspense>
      </div>
    </section>
  );
}

async function PostList({ lang, t }: { lang: Locale; t: Dict }) {
  const posts = await getPosts(lang);
  if (!posts.length) return <p className="card">{t.blog.none}</p>;
  return (
    <div className="grid">
      {posts.map((p) => (
        <Link key={p.slug} href={href(lang, `/blog/${p.slug}`)} className="pcard">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          {p.cover ? <img className="ph" style={{ aspectRatio: "16/9" }} src={p.cover} alt="" loading="lazy" /> : null}
          <div className="body">
            <h3 style={{ margin: 0 }}>{p.title}</h3>
            {p.summary && <span className="muted small">{p.summary}</span>}
          </div>
        </Link>
      ))}
    </div>
  );
}
