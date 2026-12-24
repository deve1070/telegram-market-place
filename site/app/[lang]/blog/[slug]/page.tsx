import Link from "next/link";
import { notFound } from "next/navigation";
import { Suspense } from "react";
import RequestTime from "@/components/RequestTime";
import EndBand from "@/components/EndBand";
import { getPost } from "@/lib/content";
import type { Dict } from "@/lib/dict";
import { href, type Locale } from "@/lib/i18n";
import { meta, pageLang } from "@/lib/page";

export async function generateMetadata({ params }: PageProps<"/[lang]/blog/[slug]">) {
  const { lang } = await pageLang();
  const post = await getPost(lang, (await params).slug);
  if (!post) return {};
  return { ...meta(lang, `/blog/${post.slug}`, post.title, post.summary || post.title, post.cover ?? undefined), alternates: { canonical: href(lang, `/blog/${post.slug}`) } };
}

export default async function PostPage({ params }: PageProps<"/[lang]/blog/[slug]">) {
  const { lang, t } = await pageLang();
  return (
    <>
      <section className="band">
        <div className="wrap">
          <Suspense fallback={null}>
            <Article lang={lang} t={t} params={params} />
          </Suspense>
        </div>
      </section>
      <EndBand t={t} />
      <Suspense fallback={null}>
        <RequestTime />
      </Suspense>
    </>
  );
}

async function Article({ lang, t, params }: { lang: Locale; t: Dict; params: Promise<{ slug: string }> }) {
  const post = await getPost(lang, (await params).slug);
  if (!post) notFound();
  return (
    <article className="prose">
      <Link href={href(lang, "/blog")} className="small">
        ← {t.blog.back}
      </Link>
      <h1 style={{ marginTop: 12 }}>{post.title}</h1>
      <p className="muted small">{post.published_at.slice(0, 10)}</p>
      {/* eslint-disable-next-line @next/next/no-img-element */}
      {post.cover && <img src={post.cover} alt="" />}
      {/* markdown-it with html: false: the body cannot carry raw HTML */}
      <div dangerouslySetInnerHTML={{ __html: post.html }} />
    </article>
  );
}
