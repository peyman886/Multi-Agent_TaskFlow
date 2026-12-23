import Link from "next/link";
import type { Doc } from "@/lib/docs";

export function DocsNav({ docs, current }: { docs: Doc[]; current?: string }) {
  const groups = [...new Set(docs.map((d) => d.group))];
  return (
    <nav className="docs-nav" aria-label="فهرست مستندات">
      {groups.map((group) => (
        <div key={group} className="docs-nav-group">
          <span className="docs-nav-label">{group}</span>
          {docs
            .filter((d) => d.group === group)
            .map((d) => (
              <Link
                key={d.slug}
                href={`/docs/${d.slug}/`}
                title={d.nav === d.title ? undefined : d.title}
                aria-current={d.slug === current ? "page" : undefined}
              >
                <span className="num muted">{d.order.toLocaleString("fa-IR")}.</span> {d.nav}
              </Link>
            ))}
        </div>
      ))}
    </nav>
  );
}
