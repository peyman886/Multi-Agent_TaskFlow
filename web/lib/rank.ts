// A TypeScript port of prcrew/context/retrieval.py: the same seeds, edge weights and personalised
// PageRank, so the graph page shows exactly what the cartographer would hand the coder.
import type { GraphData } from "./data";

const EDGE_WEIGHTS: Record<string, number> = {
  contains: 1.0, calls: 1.0, inherits: 0.7, tests: 0.6, imports: 0.3, parsed_by: 0.5, about: 1.0,
};
const IDENT = /[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*/g;
const STOP = new Set(
  ("the and for with that this when from into then true false none task tasks issue should must currently expected " +
    "behavior behaviour value values file files line lines test tests bug feature run add use").split(" "),
);

export type Ranked = { id: string; score: number; seed: boolean };

export class Ranker {
  private kind = new Map<string, string>();
  private name = new Map<string, string>();
  private file = new Map<string, string>();
  private adj = new Map<string, Map<string, number>>();

  constructor(private g: GraphData) {
    for (const n of g.nodes) {
      this.kind.set(n.id, n.kind);
      this.name.set(n.id, n.name);
      this.file.set(n.id, n.file);
      this.adj.set(n.id, new Map());
    }
    for (const e of g.edges) {
      const w = EDGE_WEIGHTS[e.relation] ?? 0.5;
      for (const [a, b] of [[e.source, e.target], [e.target, e.source]]) {
        const m = this.adj.get(a);
        if (m) m.set(b, Math.max(m.get(b) ?? 0, w));
      }
    }
  }

  resolve(ref: string): string[] {
    ref = ref.trim().replace(/^[`(]+|[`()]+$/g, "");
    if (!ref) return [];
    if (this.kind.has(ref)) return [ref];
    if (ref.endsWith(".py") || ref.includes("/")) {
      const tail = ref.replace(/^\.?\//, "");
      return this.g.nodes.filter((n) => (n.kind === "module" || n.kind === "fixture") && n.file.endsWith(tail)).map((n) => n.id);
    }
    const tail = ref.split("::").pop()!;
    const exact = this.g.nodes
      .map((n) => n.id)
      .filter((id) => id.endsWith("." + tail) || id === tail || id.endsWith("::" + tail));
    if (exact.length) {
      return exact.sort((a, b) => Number(this.kind.get(a) === "test") - Number(this.kind.get(b) === "test") || a.length - b.length);
    }
    const short = tail.split(".").pop()!.toLowerCase();
    return this.g.nodes.filter((n) => n.name.toLowerCase() === short).map((n) => n.id).sort((a, b) => a.length - b.length);
  }

  seeds(text: string): Map<string, number> {
    const w = new Map<string, number>();
    for (const ident of text.match(IDENT) ?? []) {
      if (STOP.has(ident.toLowerCase()) || ident.length < 3) continue;
      this.resolve(ident).slice(0, 4).forEach((node, rank) => {
        const k = this.kind.get(node);
        const base = k === "method" || k === "function" ? 3 : k === "class" ? 2 : 1;
        w.set(node, (w.get(node) ?? 0) + base / (rank + 1));
      });
    }
    for (const path of text.match(/[\w/]+\.(?:py|tfw)/g) ?? []) {
      const node = this.resolve(path)[0];
      if (node) w.set(node, (w.get(node) ?? 0) + 2);
    }
    return w;
  }

  rank(text: string, limit = 12, alpha = 0.8, iterations = 50): Ranked[] {
    const seeds = this.seeds(text);
    if (!seeds.size) return [];
    const total = [...seeds.values()].reduce((a, b) => a + b, 0);
    const restart = new Map([...seeds].map(([n, v]) => [n, v / total]));
    const strength = new Map([...this.adj].map(([n, m]) => [n, [...m.values()].reduce((a, b) => a + b, 0)]));
    let score = new Map(restart);
    for (let i = 0; i < iterations; i++) {
      const next = new Map<string, number>();
      for (const n of this.adj.keys()) next.set(n, (1 - alpha) * (restart.get(n) ?? 0));
      for (const [n, s] of score) {
        const st = strength.get(n);
        if (!s || !st) continue;
        for (const [v, wt] of this.adj.get(n)!) next.set(v, next.get(v)! + (alpha * s * wt) / st);
      }
      score = next;
    }
    return [...score]
      .filter(([n]) => ["function", "method", "class"].includes(this.kind.get(n)!))
      .sort((a, b) => b[1] - a[1])
      .slice(0, limit)
      .map(([id, s]) => ({ id, score: s, seed: seeds.has(id) }));
  }
}
