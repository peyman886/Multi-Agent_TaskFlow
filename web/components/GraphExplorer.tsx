"use client";

import { forceCollide, forceLink, forceManyBody, forceSimulation, forceX, forceY, type SimulationNodeDatum } from "d3-force";
import { useMemo, useRef, useState } from "react";
import type { GraphData, GraphNode, Issue } from "@/lib/data";
import { Ranker } from "@/lib/rank";

type N = GraphNode & SimulationNodeDatum;
type E = { source: N; target: N; relation: string };

const KIND_COLOR: Record<string, string> = {
  module: "#0f4f5f",
  class: "#1b6c80",
  method: "#5e9dac",
  function: "#5e9dac",
  test: "#a86f0c",
  fixture: "#8a8f92",
};
const KIND_R: Record<string, number> = { module: 7, class: 5.5, method: 3.5, function: 4, test: 3.5, fixture: 4.5 };
const W = 900;
const H = 640;

function layout(g: GraphData): { nodes: N[]; edges: E[] } {
  const nodes: N[] = g.nodes.map((n) => ({ ...n }));
  const byId = new Map(nodes.map((n) => [n.id, n]));
  const links = g.edges
    .filter((e) => byId.has(e.source) && byId.has(e.target))
    .map((e) => ({ source: byId.get(e.source)!, target: byId.get(e.target)!, relation: e.relation }));
  forceSimulation(nodes)
    .force("link", forceLink<N, E>(links).distance((l) => (l.relation === "contains" ? 18 : 46)).strength((l) => (l.relation === "imports" ? 0.05 : 0.4)))
    .force("charge", forceManyBody().strength(-80))
    .force("collide", forceCollide<N>((n) => KIND_R[n.kind] + 2))
    .force("x", forceX(W / 2).strength(0.035))
    .force("y", forceY(H / 2).strength(0.05))
    .stop()
    .tick(320);
  return { nodes, edges: links };
}

export function GraphExplorer({ graph, issues }: { graph: GraphData; issues: Issue[] }) {
  const { nodes, edges } = useMemo(() => layout(graph), [graph]);
  const ranker = useMemo(() => new Ranker(graph), [graph]);
  const byId = useMemo(() => new Map(nodes.map((n) => [n.id, n])), [nodes]);
  const preset = (i: Issue) => i.graph_terms || i.title;
  const [query, setQuery] = useState(issues[0] ? preset(issues[0]) : "");
  const [selected, setSelected] = useState<string | null>(null);
  const [view, setView] = useState({ x: 0, y: 0, k: 1 });
  const drag = useRef<{ x: number; y: number } | null>(null);

  const ranked = useMemo(() => ranker.rank(query), [ranker, query]);
  const top = useMemo(() => new Map(ranked.map((r, i) => [r.id, i])), [ranked]);
  const maxScore = ranked[0]?.score ?? 1;
  const sel = selected ? byId.get(selected) : null;
  const neighbours = useMemo(() => {
    if (!selected) return [];
    return edges
      .filter((e) => e.source.id === selected || e.target.id === selected)
      .map((e) => ({ relation: e.relation, out: e.source.id === selected, other: e.source.id === selected ? e.target : e.source }));
  }, [edges, selected]);

  const near = (id: string) => top.has(id) || id === selected;
  const dim = ranked.length > 0 || selected !== null;

  return (
    <div className="graph-wrap">
      <div className="graph-canvas">
        <svg
          viewBox={`0 0 ${W} ${H}`}
          role="img"
          aria-label={`Code graph of target_repo: ${nodes.length} nodes, ${edges.length} edges`}
          onWheel={(e) => {
            const k = Math.min(4, Math.max(0.6, view.k * (e.deltaY < 0 ? 1.12 : 1 / 1.12)));
            setView({ ...view, k });
          }}
          onPointerDown={(e) => {
            drag.current = { x: e.clientX - view.x, y: e.clientY - view.y };
            (e.target as Element).setPointerCapture?.(e.pointerId);
          }}
          onPointerMove={(e) => drag.current && setView({ ...view, x: e.clientX - drag.current.x, y: e.clientY - drag.current.y })}
          onPointerUp={() => (drag.current = null)}
        >
          <g transform={`translate(${view.x} ${view.y}) translate(${W / 2} ${H / 2}) scale(${view.k}) translate(${-W / 2} ${-H / 2})`}>
            {edges.map((e, i) => {
              const hot = near(e.source.id) && near(e.target.id);
              return (
                <line
                  key={i}
                  x1={e.source.x}
                  y1={e.source.y}
                  x2={e.target.x}
                  y2={e.target.y}
                  stroke={hot ? "#1b6c80" : "#c9d0d3"}
                  strokeWidth={hot ? 1.4 : 0.7}
                  strokeOpacity={dim && !hot ? 0.35 : 0.9}
                  strokeDasharray={e.relation === "tests" ? "3 3" : undefined}
                />
              );
            })}
            {nodes.map((n) => {
              const rank = top.get(n.id);
              const r = rank === undefined ? KIND_R[n.kind] : KIND_R[n.kind] + 6 * (ranked[rank].score / maxScore) + 2;
              const on = !dim || near(n.id);
              return (
                <g key={n.id} transform={`translate(${n.x} ${n.y})`} style={{ cursor: "pointer" }} onClick={() => setSelected(n.id)}>
                  <circle
                    r={r}
                    fill={KIND_COLOR[n.kind] ?? "#8a8f92"}
                    fillOpacity={on ? 1 : 0.22}
                    stroke={n.id === selected ? "#131416" : rank !== undefined ? "#fff" : "none"}
                    strokeWidth={n.id === selected ? 2 : 1.5}
                  >
                    <title>{`${n.id} (${n.kind})`}</title>
                  </circle>
                  {(rank !== undefined && rank < 6) || n.id === selected || (!dim && n.kind === "module") ? (
                    <text x={r + 3} y={4} fontSize={11} fill="#131416" stroke="#fff" strokeWidth={3} paintOrder="stroke">
                      {n.name}
                    </text>
                  ) : null}
                </g>
              );
            })}
          </g>
        </svg>
        <div className="legend graph-legend">
          {["module", "class", "function", "test", "fixture"].map((k) => (
            <span key={k}>
              <i className="swatch" style={{ background: KIND_COLOR[k], borderRadius: 99 }} /> {k === "function" ? "function / method" : k}
            </span>
          ))}
          <span>scroll to zoom · drag to pan</span>
        </div>
      </div>

      <div className="graph-side">
        <section className="panel">
          <div className="panel-head"><h2>What would the coder be shown?</h2></div>
          <div className="panel-body">
            <label className="field-label" htmlFor="q">Terms the triage agent extracted (edit freely)</label>
            <textarea id="q" className="field" rows={5} value={query} onChange={(e) => setQuery(e.target.value)} />
            <div className="chips" role="group" aria-label="Load an issue title">
              {issues.map((i) => (
                <button key={i.id} type="button" className="chip" aria-pressed={query === preset(i)} title={i.title} onClick={() => setQuery(preset(i))}>
                  #{i.id}
                </button>
              ))}
            </div>
            {ranked.length === 0 ? (
              <p className="muted" style={{ margin: "12px 0 0" }}>No identifier in the text matches the code, so no context would be added.</p>
            ) : (
              <ol className="ranklist">
                {ranked.map((r) => (
                  <li key={r.id}>
                    <button type="button" onClick={() => setSelected(r.id)} aria-pressed={selected === r.id}>
                      <span className="mono">{r.id.replace(/^taskflow\./, "")}</span>
                      {r.seed && <span className="muted"> · seed</span>}
                    </button>
                    <span className="bar" style={{ width: `${(r.score / maxScore) * 100}%` }} />
                  </li>
                ))}
              </ol>
            )}
            <p className="kpi-note" style={{ marginTop: 10 }}>
              Personalised PageRank (α = 0.8) from the identifiers in the text, the same code as
              <span className="mono"> context/retrieval.py</span>.
            </p>
          </div>
        </section>

        {sel && (
          <section className="panel">
            <div className="panel-head">
              <h2 style={{ overflowWrap: "anywhere" }}>{sel.name}</h2>
              <span className="meta">{sel.kind}</span>
            </div>
            <div className="panel-body">
              <div className="mono muted">{sel.file}:{sel.lineno}</div>
              {sel.doc && <p style={{ margin: "8px 0 12px" }}>{sel.doc}</p>}
              <ul className="plain neighbours">
                {neighbours.slice(0, 14).map((n, i) => (
                  <li key={i}>
                    <span className="muted">{n.out ? n.relation : `${n.relation} by`}</span>{" "}
                    <button type="button" className="linklike mono" onClick={() => setSelected(n.other.id)}>
                      {n.other.id.replace(/^taskflow\./, "")}
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          </section>
        )}
      </div>
    </div>
  );
}
