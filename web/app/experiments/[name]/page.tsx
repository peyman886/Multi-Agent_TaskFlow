import type { Metadata } from "next";
import { Panel } from "@/components/bits";
import { RunsTable } from "@/components/RunsTable";
import { experiments, issueTitle, runs } from "@/lib/data";
import { int, kTokens, LEVELS, pct, secs, usd } from "@/lib/format";

export function generateStaticParams() {
  const names = experiments().map((e) => ({ name: e.name }));
  return names.length ? names : [{ name: "none" }];
}

export async function generateMetadata({ params }: { params: Promise<{ name: string }> }): Promise<Metadata> {
  return { title: (await params).name };
}

export default async function ExperimentPage({ params }: { params: Promise<{ name: string }> }) {
  const { name } = await params;
  const e = experiments().find((x) => x.name === name);
  if (!e) return <p className="muted">No report for this experiment yet.</p>;
  const arms = Object.entries(e.per_arm);
  const expRuns = runs().filter((r) => r.group === name);

  return (
    <>
      <div className="title-row">
        <div>
          <h1>{e.name}</h1>
          <p className="sub">{e.question}</p>
        </div>
      </div>

      <div className="stack">
        <div className="callout">
          <strong>Hypothesis, written before the runs:</strong> {e.hypothesis}
          <div className="muted" style={{ marginTop: 4 }}>
            {arms.length} arms × {e.issues.length} issues × {e.repetitions} repetitions, interleaved so a slow GPU or a
            rate limit hits every arm equally.
          </div>
        </div>

        <Panel title="Arms" meta="solve = hidden tests pass (L4) · tokens and time are medians · leaks = canary in the patch" flush>
          <div className="scroll-x">
            <table className="data">
              <thead>
                <tr>
                  <th>Arm</th>
                  <th className="num">Runs</th>
                  <th className="num">Solve rate</th>
                  <th className="num">95% CI</th>
                  <th className="num">pass@{e.repetitions}</th>
                  {LEVELS.map((l) => <th key={l.key} className="num">{l.key}</th>)}
                  <th className="num">Loc. recall</th>
                  <th className="num">Tokens</th>
                  <th className="num">Time</th>
                  <th className="num">Cost</th>
                  <th className="num">Leaks</th>
                </tr>
              </thead>
              <tbody>
                {arms.map(([arm, s]) => (
                  <tr key={arm}>
                    <td>{arm}</td>
                    <td className="num">{int(s.runs)}</td>
                    <td className="num"><strong style={{ fontWeight: 600 }}>{pct(s.solve_rate)}</strong></td>
                    <td className="num muted">{pct(s.solve_ci95[0])}–{pct(s.solve_ci95[1])}</td>
                    <td className="num">{s.issues_solved_any}/{e.issues.length}</td>
                    {LEVELS.map((l) => <td key={l.key} className="num">{pct(s.level_rates[l.key])}</td>)}
                    <td className="num">{pct(s.localization_recall)}</td>
                    <td className="num">{kTokens(s.tokens_median)}</td>
                    <td className="num">{secs(s.seconds_median)}</td>
                    <td className="num">{usd(s.cost_total_usd)}</td>
                    <td className="num">{s.canary_leaks}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Panel>

        <Panel title="Oracle level per issue and repetition" meta="darker = further up the ladder; L4 = solved">
          <div className="scroll-x">
            <table className="matrix">
              <thead>
                <tr>
                  <th />
                  {e.issues.map((i) => (
                    <th key={i} title={issueTitle(i)}>#{i}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {arms.map(([arm]) => (
                  <tr key={arm}>
                    <th className="row">{arm}</th>
                    {e.issues.map((i) => (
                      <td key={i}>
                        <span className="cells">
                          {(e.level_matrix[arm]?.[String(i)] ?? []).map((lv, k) => (
                            <i key={k} className={`lv${lv}`} title={`rep ${k + 1}: L${lv}`} />
                          ))}
                        </span>
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="legend" style={{ marginTop: 12 }}>
            {[0, 1, 2, 3, 4].map((lv) => (
              <span key={lv} style={{ display: "inline-flex", gap: 6, alignItems: "center" }}>
                <i className={`swatch lv${lv}`} /> {lv === 0 ? "nothing" : `L${lv} ${LEVELS[lv - 1].label}`}
              </span>
            ))}
          </div>
        </Panel>

        <Panel title="Runs in this experiment" flush>
          <RunsTable runs={expRuns} filters={false} />
        </Panel>
      </div>
    </>
  );
}
