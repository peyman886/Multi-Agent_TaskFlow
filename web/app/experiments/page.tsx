import type { Metadata } from "next";
import Link from "next/link";
import { Panel } from "@/components/bits";
import { experiments, meta } from "@/lib/data";
import { int, pct } from "@/lib/format";

export const metadata: Metadata = { title: "Experiments" };

export default function ExperimentsPage() {
  const done = new Map(experiments().map((e) => [e.name, e]));
  const planned = meta().experiments;
  return (
    <>
      <div className="title-row">
        <div>
          <h1>Experiments</h1>
          <p className="sub">
            Each experiment asks one question, states a hypothesis first, and runs every arm on the same issues with
            repetitions so the error bars mean something.
          </p>
        </div>
      </div>
      <div className="grid">
        {planned.map((p) => {
          const e = done.get(p.name);
          const arms = e ? Object.entries(e.per_arm) : [];
          return (
            <div key={p.name} className="span-6">
              <Panel
                title={e ? <Link href={`/experiments/${p.name}/`}>{p.name}</Link> : p.name}
                meta={e ? `${int(arms.reduce((a, [, s]) => a + s.runs, 0))} runs` : "not run yet"}
              >
                <p style={{ margin: "0 0 8px" }}>{p.question}</p>
                <p className="muted" style={{ margin: "0 0 14px" }}>Hypothesis: {p.hypothesis}</p>
                {arms.length > 0 && (
                  <dl className="kv">
                    {arms.map(([arm, s]) => (
                      <div key={arm} style={{ display: "contents" }}>
                        <dt>{arm}</dt>
                        <dd className="num">
                          {pct(s.solve_rate)} solved <span className="muted">(95% CI {pct(s.solve_ci95[0])}–{pct(s.solve_ci95[1])})</span>
                        </dd>
                      </div>
                    ))}
                  </dl>
                )}
              </Panel>
            </div>
          );
        })}
      </div>
    </>
  );
}
