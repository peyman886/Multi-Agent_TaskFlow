import { AGENT_LABEL, LEVELS, STATUS_LABEL, STATUS_TONE } from "@/lib/format";

export function StatusPill({ status }: { status: string }) {
  return <span className={`pill ${STATUS_TONE[status] ?? "neutral"}`}>{STATUS_LABEL[status] ?? status}</span>;
}

export function Ladder({ L, large = false }: { L: boolean[] | null; large?: boolean }) {
  if (!L) return <span className="dash">–</span>;
  const reached = L.filter(Boolean).length;
  return (
    <span className={`ladder${large ? " lg" : ""}`} role="img" aria-label={`Oracle level ${reached} of 4`} title={LEVELS.map((l, i) => `${l.key} ${l.label}: ${L[i] ? "yes" : "no"}`).join("\n")}>
      {L.map((on, i) => (
        <i key={i} className={on ? "on" : ""} />
      ))}
    </span>
  );
}

export function AgentChip({ agent }: { agent: string }) {
  return (
    <span className="agent-chip" style={{ background: `var(--a-${agent}, #eef0f2)`, color: `var(--a-${agent}-ink, #3d4446)` }}>
      {AGENT_LABEL[agent] ?? agent}
    </span>
  );
}

export type Kpi = { label: string; value: React.ReactNode; unit?: string; note?: React.ReactNode; lead?: boolean };

export function KpiStrip({ items }: { items: Kpi[] }) {
  return (
    <div className="kpis">
      {items.map((k) => (
        <div key={k.label} className={`kpi${k.lead ? " lead" : ""}`}>
          <div className="kpi-label">{k.label}</div>
          <div className="kpi-value">
            {k.value}
            {k.unit && <span className="unit">{k.unit}</span>}
          </div>
          {k.note && <div className="kpi-note">{k.note}</div>}
        </div>
      ))}
    </div>
  );
}

export function Panel({
  title,
  meta,
  children,
  flush = false,
  className = "",
}: {
  title: React.ReactNode;
  meta?: React.ReactNode;
  children: React.ReactNode;
  flush?: boolean;
  className?: string;
}) {
  return (
    <section className={`panel ${className}`}>
      <div className="panel-head">
        <h2>{title}</h2>
        {meta && <span className="meta">{meta}</span>}
      </div>
      <div className={`panel-body${flush ? " flush" : ""}`}>{children}</div>
    </section>
  );
}

export function DiffView({ patch }: { patch: string }) {
  if (!patch.trim()) return <p className="muted" style={{ padding: "4px 20px 12px", margin: 0 }}>This run changed no files.</p>;
  return (
    <pre className="diff" aria-label="Patch">
      {patch.split("\n").map((line, i) => {
        const cls = line.startsWith("diff --git")
          ? "file"
          : line.startsWith("@@")
            ? "hunk"
            : line.startsWith("+") && !line.startsWith("+++")
              ? "add"
              : line.startsWith("-") && !line.startsWith("---")
                ? "del"
                : "";
        if (line.startsWith("index ") || line.startsWith("+++") || line.startsWith("---") || line.startsWith("new file")) return null;
        return (
          <span key={i} className={cls}>
            {line.startsWith("diff --git") ? line.replace(/^diff --git a\/(\S+) b\/\S+$/, "$1") : line || " "}
          </span>
        );
      })}
    </pre>
  );
}
