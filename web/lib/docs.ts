// Persian docs: web/content/docs/NN-slug.md, rendered to HTML at build time with marked.
import fs from "node:fs";
import path from "node:path";
import { marked } from "marked";

const DIR = path.join(process.cwd(), "content", "docs");

export type Doc = { slug: string; title: string; order: number; file: string };

export function docs(): Doc[] {
  if (!fs.existsSync(DIR)) return [];
  return fs
    .readdirSync(DIR)
    .filter((f) => /^\d+-.+\.md$/.test(f))
    .sort()
    .map((f) => {
      const text = fs.readFileSync(path.join(DIR, f), "utf-8");
      const [, num, slug] = f.match(/^(\d+)-(.+)\.md$/)!;
      return { slug, order: Number(num), title: text.match(/^#\s+(.+)$/m)?.[1] ?? slug, file: f };
    });
}

export function renderDoc(slug: string): { doc: Doc; html: string } | null {
  const doc = docs().find((d) => d.slug === slug);
  if (!doc) return null;
  const md = fs.readFileSync(path.join(DIR, doc.file), "utf-8");
  // Code and file paths stay left-to-right inside the right-to-left page.
  const html = (marked.parse(md, { async: false }) as string)
    .replaceAll("<pre>", '<pre dir="ltr">')
    .replaceAll("<code>", '<code dir="ltr">');
  return { doc, html };
}
