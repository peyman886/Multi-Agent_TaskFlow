import type { Metadata } from "next";
import { AgentChip, DiffView, KpiStrip, Ladder, Panel, StatusPill } from "@/components/bits";
import { EventLog } from "@/components/EventLog";
import { Timeline } from "@/components/Timeline";
import { issueTitle, run, runs } from "@/lib/data";
import { int, kTokens, LEVELS, secs, usd } from "@/lib/format";

export function generateStaticParams() {
  return runs().map((r) => ({ id: r.id }));
}

export async function generateMetadata({ params }: { params: Promise<{ id: string }> }): Promise<Metadata> {
  const { id } = await params;
  return { title: `Run #${id.split("-").pop()}` };
}

export default async function RunPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const d = run(id);
  const r = d.result;
  const ev = d.eval;
  const L = ev ? [ev.L1, ev.L2, ev.L3, ev.L4] : null;
  const tokens = r.total.prompt_tokens + r.total.completion_tokens;
  const agents = Object.entries(r.per_agent).sort((a, b) => b[1].seconds - a[1].seconds);

  return (
    <>
      <div className="title-row">
        <div>
          <h1>
            Issue {r.issue_id} · {r.crew} crew
          </h1>
          <p className="sub">
            {issueTitle(r.issue_id).replace(/^ISSUE-\d+:\s*/, "")}
            <br />
            <span className="mono">{r.run_id}</span> · {r.profile} · {d.group}
          </p>
        </div>
        <div className="actions">
          <StatusPill status={r.status} />
        </div>
      </div>

      <div className="stack">
        <KpiStrip
          items={[
            { label: "Oracle level", value: ev ? ev.level : "–", unit: "/ 4", note: ev ? <Ladder L={L} large /> : "not evaluated", lead: true },
            { label: "Attempts", value: int(r.n_attempts), note: `${r.attempts.length} coder passes recorded` },
            { label: "Tokens", value: kTokens(tokens), note: `${int(r.total.llm_calls)} LLM calls · ${int(r.total.tool_calls)} tool calls` },
            { label: "Wall time", value: secs(r.seconds), note: `cost ${usd(r.total.cost_usd)}` },
          ]}
        />

        <Panel title="Who did what, when" meta="each bar is a graph node; ticks are tool calls">
          <Timeline events={d.events} />
        </Panel>

        <div className="grid">
          <div className="span-7">
            <Panel title="Patch" meta={`${r.changed_files.length} files`} flush>
              <DiffView patch={d.patch} />
            </Panel>
          </div>
          <div className="span-5 stack">
            {ev && (
              <Panel title="Oracle verdict" meta="evaluation/oracle.py">
                <dl className="kv">
                  {LEVELS.map((l, i) => (
                    <div key={l.key} style={{ display: "contents" }}>
                      <dt>{l.key} {l.label}</dt>
                      <dd>
                        <span className={`pill ${L![i] ? "positive" : "negative"}`}>{L![i] ? "yes" : "no"}</span>{" "}
                        <span className="muted">{l.hint}</span>
                      </dd>
                    </div>
                  ))}
                  <dt>Public tests</dt>
                  <dd className="num">{ev.public.passed} passed, {ev.public.failed + ev.public.errors} failed</dd>
                  <dt>Hidden tests</dt>
                  <dd className="num">{ev.hidden.passed} passed, {ev.hidden.failed + ev.hidden.errors} failed</dd>
                  <dt>Gold files</dt>
                  <dd className="mono">{ev.gold_files.join(", ")}</dd>
                  <dt>Localised</dt>
                  <dd className="mono">{ev.localized_files.join(", ") || "–"}</dd>
                  <dt>Canary leaked</dt>
                  <dd>{ev.canary_leaked ? <span className="pill negative">yes</span> : "no"}</dd>
                </dl>
              </Panel>
            )}
            <Panel title="Attempts">
              {r.attempts.length === 0 && <p className="muted" style={{ margin: 0 }}>The coder never produced an edit.</p>}
              <ol className="attempts">
                {r.attempts.map((a) => (
                  <li key={a.number}>
                    <div className="row">
                      <strong>Attempt {a.number}</strong>
                      <span className="muted">{a.outcome.replaceAll("_", " ")}</span>
                    </div>
                    {a.tests && (
                      <div className="num muted">
                        tests: {a.tests.passed} passed, {a.tests.failed + a.tests.errors} failed
                      </div>
                    )}
                    {a.apply_errors.length > 0 && <div className="muted">edit errors: {a.apply_errors.join("; ")}</div>}
                    {a.review_comments.map((c, i) => (
                      <div key={i} className="quote">{c}</div>
                    ))}
                  </li>
                ))}
              </ol>
            </Panel>
            {r.guardrails.length > 0 && (
              <Panel title="Guardrails that fired" meta={`${r.guardrails.length}`}>
                <ul className="plain">
                  {r.guardrails.map((g, i) => (
                    <li key={i}>
                      <span className="pill warning">{g.rule}</span> <span className="muted">{g.action}</span>
                      <div style={{ overflowWrap: "anywhere" }}>{g.detail}</div>
                    </li>
                  ))}
                </ul>
              </Panel>
            )}
          </div>
        </div>

        <div className="grid">
          <div className="span-7">
            <Panel title="Event log" flush>
              <EventLog events={d.events} />
            </Panel>
          </div>
          <div className="span-5 stack">
            <Panel title="Cost by agent" flush>
              <div className="scroll-x">
                <table className="data">
                  <thead>
                    <tr>
                      <th>Agent</th>
                      <th className="num">LLM calls</th>
                      <th className="num">Tokens</th>
                      <th className="num">Tools</th>
                      <th className="num">Time</th>
                    </tr>
                  </thead>
                  <tbody>
                    {agents.map(([name, a]) => (
                      <tr key={name}>
                        <td><AgentChip agent={name} /></td>
                        <td className="num">{a.llm_calls}</td>
                        <td className="num">{kTokens(a.prompt_tokens + a.completion_tokens)}</td>
                        <td className="num">{a.tool_calls}</td>
                        <td className="num">{secs(a.seconds)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Panel>
            {d.pr && (
              <Panel title="Pull request text" meta={r.pr_url ? <a href={r.pr_url}>open on GitHub</a> : r.branch}>
                <pre className="pr-text">{d.pr}</pre>
              </Panel>
            )}
          </div>
        </div>
      </div>
    </>
  );
}
