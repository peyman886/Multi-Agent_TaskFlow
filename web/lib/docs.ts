// Persian docs, rendered to HTML at build time with marked. Two groups of pages:
//   content/guide/NN-slug.md  the learning path, read in order from zero
//   content/docs/NN-slug.md   the reference pages
// A paragraph that is only `{{figure:name}}` is replaced by content/figures/name.svg, inlined so the
// diagram uses the page's fonts and stays sharp at any zoom.
import fs from "node:fs";
import path from "node:path";
import { marked } from "marked";

const ROOT = path.join(process.cwd(), "content");
const GROUPS = [
  { dir: "guide", label: "مسیر یادگیری (از صفر)" },
  { dir: "docs", label: "مرجع" },
];

// `nav` is the short label in the side list: the title up to its first colon.
export type Doc = { slug: string; title: string; nav: string; order: number; file: string; group: string };

export function docs(): Doc[] {
  return GROUPS.flatMap(({ dir, label }) => {
    const base = path.join(ROOT, dir);
    if (!fs.existsSync(base)) return [];
    return fs
      .readdirSync(base)
      .filter((f) => /^\d+-.+\.md$/.test(f))
      .sort()
      .map((f) => {
        const text = fs.readFileSync(path.join(base, f), "utf-8");
        const [, num, slug] = f.match(/^(\d+)-(.+)\.md$/)!;
        const title = text.match(/^#\s+(.+)$/m)?.[1] ?? slug;
        const nav = title.split(":")[0].trim();
        return { slug, order: Number(num), title, nav, file: path.join(dir, f), group: label };
      });
  });
}

function figure(name: string): string {
  const file = path.join(ROOT, "figures", `${name}.svg`);
  if (!fs.existsSync(file)) return `<p><strong>missing figure: ${name}</strong></p>`;
  return `<figure class="diagram" dir="ltr">${fs.readFileSync(file, "utf-8")}</figure>`;
}

// A Persian comment in a code block (`x = 1  # یک عدد`) is laid out as its own right-to-left run, so the
// left-to-right code line does not reorder its words.
const PERSIAN = /[\u0600-\u06FF]/;
function isolateComments(block: string): string {
  return block.replace(/(#\s)([^\n<]*)/g, (all, hash: string, text: string) =>
    PERSIAN.test(text) ? `${hash}<span class="code-fa" dir="rtl">${text.trimEnd()}</span>` : all,
  );
}

export function renderDoc(slug: string): { doc: Doc; html: string } | null {
  const doc = docs().find((d) => d.slug === slug);
  if (!doc) return null;
  const md = fs.readFileSync(path.join(ROOT, doc.file), "utf-8");
  // Code and file paths stay left-to-right inside the right-to-left page.
  const html = (marked.parse(md, { async: false }) as string)
    .replace(/<pre><code([^>]*)>([\s\S]*?)<\/code><\/pre>/g, (_, attrs: string, body: string) =>
      `<pre dir="ltr"><code${attrs}>${isolateComments(body)}</code></pre>`,
    )
    .replaceAll("<code>", '<code dir="ltr">')
    .replace(/<p>\{\{figure:([\w-]+)\}\}<\/p>/g, (_, name: string) => figure(name));
  return { doc, html };
}
