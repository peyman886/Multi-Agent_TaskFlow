import type { Metadata } from "next";
import { DocsNav } from "@/components/DocsNav";
import { docs, renderDoc } from "@/lib/docs";

export const metadata: Metadata = { title: "مستندات" };

export default function DocsIndex() {
  const all = docs();
  const first = all[0] ? renderDoc(all[0].slug) : null;
  return (
    <div dir="rtl" className="rtl docs-layout">
      <DocsNav docs={all} current={all[0]?.slug} />
      <article className="prose" dangerouslySetInnerHTML={{ __html: first?.html ?? "<p>هنوز مستندی نوشته نشده است.</p>" }} />
    </div>
  );
}
