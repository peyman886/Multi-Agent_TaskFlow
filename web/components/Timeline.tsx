import type { TraceEvent } from "@/lib/data";
import { AGENT_LABEL, AGENTS } from "@/lib/format";

// The crew as lanes: one row per agent, node spans as pale bars in the agent's identity tint,
// LLM calls as solid teal segments inside them, tool calls as ticks, guardrails as red diamonds.
const W = 1100;
const LABEL_W = 120;
const LANE = 30;
const TOP = 8;

function niceStep(total: number) {
  const raw = total / 6;
  const pow = 10 ** Math.floor(Math.log10(raw || 1));
  return [1, 2, 5, 10].map((m) => m * pow).find((s) => s >= raw) ?? raw;
}

export function Timeline({ events }: { events: TraceEvent[] }) {
  const end = Math.max(1, ...events.map((e) => e.t));
  const present = new Set(events.map((e) => e.agent).filter(Boolean) as string[]);
  const lanes = AGENTS.filter((a) => present.has(a));
  const plotW = W - LABEL_W - 12;
  const x = (t: number) => LABEL_W + (Math.max(0, t) / end) * plotW;
  const y = (agent: string) => TOP + lanes.indexOf(agent) * LANE;
  const H = TOP + lanes.length * LANE + 26;
  const step = niceStep(end);
  const ticks = Array.from({ length: Math.floor(end / step) + 1 }, (_, i) => i * step);

  const spans = events.filter((e) => e.kind === "node_end" && e.agent && lanes.includes(e.agent));
  const llm = events.filter((e) => e.kind === "llm_call" && e.agent && lanes.includes(e.agent));
  const tools = events.filter((e) => e.kind === "tool_call" && e.agent && lanes.includes(e.agent));
  const guards = events.filter((e) => e.kind === "guardrail");
  const reworks = events.filter((e) => e.kind === "rework");

  return (
    <div className="timeline">
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`Timeline of ${lanes.length} agents over ${end.toFixed(0)} seconds`}>
        {ticks.map((t) => (
          <g key={t}>
            <line x1={x(t)} x2={x(t)} y1={TOP - 4} y2={H - 22} stroke="#eef0f1" />
            <text x={x(t)} y={H - 6} fontSize="11" fill="#5d5f60" textAnchor={t === 0 ? "start" : "middle"} className="num">
              {t}s
            </text>
          </g>
        ))}
        {reworks.map((r, i) => (
          <g key={`rw${i}`}>
            <line x1={x(r.t)} x2={x(r.t)} y1={TOP - 4} y2={H - 22} stroke="#a86f0c" strokeDasharray="3 3" />
          </g>
        ))}
        {lanes.map((a) => (
          <g key={a}>
            <text x={0} y={y(a) + 18} fontSize="12.5" fill="#131416">
              {AGENT_LABEL[a] ?? a}
            </text>
          </g>
        ))}
        {spans.map((e, i) => {
          const s = Number(e.seconds ?? 0);
          const x0 = x(e.t - s);
          return (
            <rect key={`s${i}`} x={x0} y={y(e.agent!) + 5} width={Math.max(2, x(e.t) - x0)} height={20} rx={4}
              fill={`var(--a-${e.agent}, #eef0f2)`}>
              <title>{`${e.node} · ${s.toFixed(1)} s`}</title>
            </rect>
          );
        })}
        {llm.map((e, i) => {
          const s = Number(e.seconds ?? 0);
          const x0 = x(e.t - s);
          return (
            <rect key={`l${i}`} x={x0} y={y(e.agent!) + 9} width={Math.max(2, x(e.t) - x0)} height={12} rx={2} fill="var(--chart-1)">
              <title>{`LLM ${e.purpose} · ${s.toFixed(1)} s · ${e.prompt_tokens}+${e.completion_tokens} tokens`}</title>
            </rect>
          );
        })}
        {tools.map((e, i) => (
          <rect key={`t${i}`} x={x(e.t) - 1} y={y(e.agent!) + 3} width={2} height={24} fill={e.ok === false ? "var(--negative)" : "#131416"}>
            <title>{`${e.tool}${e.ok === false ? " (refused)" : ""}`}</title>
          </rect>
        ))}
        {guards.map((e, i) => {
          const lane = e.agent && lanes.includes(e.agent) ? e.agent : lanes[lanes.length - 1];
          const cx = x(e.t);
          const cy = y(lane) + 15;
          return (
            <path key={`g${i}`} d={`M${cx} ${cy - 7}L${cx + 7} ${cy}L${cx} ${cy + 7}L${cx - 7} ${cy}Z`} fill="var(--negative)" stroke="#fff" strokeWidth="1.5">
              <title>{`guardrail: ${e.rule} — ${e.action}`}</title>
            </path>
          );
        })}
      </svg>
      <div className="legend" style={{ padding: "8px 0 0" }}>
        <span><svg width="22" height="12"><rect width="22" height="12" rx="3" fill="#e9eefc" /></svg>agent working</span>
        <span><svg width="22" height="12"><rect y="2" width="22" height="8" rx="2" fill="#1b6c80" /></svg>LLM call</span>
        <span><svg width="6" height="14"><rect x="2" width="2" height="14" fill="#131416" /></svg>tool call (MCP)</span>
        <span><svg width="14" height="14"><path d="M7 0L14 7L7 14L0 7Z" fill="#c4242a" /></svg>guardrail fired</span>
        <span><svg width="10" height="14"><line x1="5" x2="5" y1="0" y2="14" stroke="#a86f0c" strokeDasharray="3 3" /></svg>rework loop</span>
      </div>
    </div>
  );
}
