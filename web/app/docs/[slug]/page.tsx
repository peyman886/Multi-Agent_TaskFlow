import type { Metadata } from "next";
import Link from "next/link";
import { DocsNav } from "@/components/DocsNav";
import { docs, renderDoc } from "@/lib/docs";

export function generateStaticParams() {
  return docs().map((d) => ({ slug: d.slug }));
}

export async function generateMetadata({ params }: { params: Promise<{ slug: string }> }): Promise<Metadata> {
  const { slug } = await params;
  return { title: docs().find((d) => d.slug === slug)?.title ?? "مستندات" };
}

export default async function DocPage({ params }: { params: Promise<{ slug: string }> }) {
  const { slug } = await params;
  const all = docs();
  const page = renderDoc(slug);
  if (!page) return <p>این صفحه پیدا نشد.</p>;
  const i = all.findIndex((d) => d.slug === slug);
  const prev = all[i - 1];
  const next = all[i + 1];
  return (
    <div dir="rtl" className="rtl docs-layout">
      <DocsNav docs={all} current={slug} />
      <div>
        <article className="prose" dangerouslySetInnerHTML={{ __html: page.html }} />
        <nav className="docs-pager" aria-label="صفحهٔ قبلی و بعدی">
          {prev ? <Link className="btn" href={`/docs/${prev.slug}/`}>→ {prev.title}</Link> : <span />}
          {next ? <Link className="btn" href={`/docs/${next.slug}/`}>{next.title} ←</Link> : <span />}
        </nav>
      </div>
    </div>
  );
}
