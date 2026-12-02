import Link from "next/link";
import type { Doc } from "@/lib/docs";

export function DocsNav({ docs, current }: { docs: Doc[]; current?: string }) {
  return (
    <nav className="docs-nav" aria-label="فهرست مستندات">
      {docs.map((d) => (
        <Link key={d.slug} href={`/docs/${d.slug}/`} aria-current={d.slug === current ? "page" : undefined}>
          <span className="num muted">{d.order.toLocaleString("fa-IR")}.</span> {d.title}
        </Link>
      ))}
    </nav>
  );
}
