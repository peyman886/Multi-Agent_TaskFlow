import Link from "next/link";
import { ArmBars } from "@/components/ArmBars";
import { KpiStrip, Panel } from "@/components/bits";
import { Icon } from "@/components/Icon";
import { Pipeline } from "@/components/Pipeline";
import { RunsTable } from "@/components/RunsTable";
import { meta, runs } from "@/lib/data";
import { int, kTokens, pct } from "@/lib/format";
import { armStats, median } from "@/lib/stats";

const LOCAL = ["local-crew", "local-models"];
const API = ["api-crew", "api-models", "hybrid"];

export default function Overview() {
  const all = runs();
  const evaluated = all.filter((r) => r.level !== null && r.group !== "smoke");
  // Only the full 7 issues × 3 repetitions grids are comparable: the injection runs use ISSUE-05 alone, so pooling
  // them would skew every arm. Local and API arms are drawn apart because their models differ by two orders of size.
  const local = armStats(evaluated.filter((r) => LOCAL.includes(r.group)));
  const api = armStats(evaluated.filter((r) => API.includes(r.group)));
  const issues = meta().issues;
  const solvedIssues = new Set(evaluated.filter((r) => r.level === 4).map((r) => r.issue));
  const guardrails = all.reduce((a, r) => a + r.guardrails, 0);
  const controlled = armStats(evaluated.filter((r) => r.group === "local-crew"));
  const team = controlled.find((a) => a.arm.startsWith("team@"));
  const solo = controlled.find((a) => a.arm.startsWith("solo@"));
  const finding =
    team && solo
      ? `In the controlled local-crew experiment the team passes the hidden tests in ${pct(team.rate)} of runs and a single agent in ${pct(solo.rate)}, while the team uses ${(team.tokens / Math.max(1, solo.tokens)).toFixed(1)}× the single agent's median tokens.`
      : "Experiments are still running; the numbers below update with every export.";
  const apiCrew = armStats(evaluated.filter((r) => r.group === "api-crew"));
  const apiTeam = apiCrew.find((a) => a.arm.startsWith("team@"));
  const apiSolo = apiCrew.find((a) => a.arm.startsWith("solo@"));
  const apiWide = apiCrew.find((a) => a.arm.startsWith("solo-wide@"));
  const apiFinding =
    apiTeam && apiSolo && apiWide
      ? ` On DeepSeek V4.1 Flash (API) the team passes in ${pct(apiTeam.rate)}, a single agent in ${pct(apiSolo.rate)}, and ${pct(apiWide.rate)} once it keeps 16 tool results instead of 4.`
      : "";

  return (
    <>
      <div className="title-row">
        <div>
          <h1>PR Crew</h1>
          <p className="sub">
            A LangGraph team of five LLM agents that turns a GitHub issue into a tested pull request. {finding}{apiFinding}
          </p>
        </div>
        <div className="actions">
          <Link className="btn" href="/docs/"><Icon name="book" />Docs</Link>
          <Link className="btn primary" href="/experiments/">Open experiments</Link>
        </div>
      </div>

      <div className="stack">
        <KpiStrip
          items={[
            { label: "Issues solved", value: int(solvedIssues.size), unit: `/ ${issues.length}`, note: "hidden tests pass in ≥ 1 run", lead: true },
            { label: "Evaluated runs", value: int(evaluated.length), note: `${int(all.length)} runs recorded in total` },
            { label: "Median tokens per run", value: kTokens(median(evaluated.map((r) => r.tokens))), note: "prompt + completion" },
            { label: "Guardrail events", value: int(guardrails), note: "fired in real runs, each in the trace" },
          ]}
        />

        <Panel title="The crew" meta="orchestration/team.py · tools.py">
          <Pipeline />
        </Panel>

        <div className="grid">
          <div className="span-8 stack">
            <Panel title="Hidden-test pass rate · local GPU" meta="local-crew + local-models · 7 issues × 3 reps · whisker = 95% Wilson">
              <ArmBars arms={local} />
            </Panel>
            {api.length > 0 && (
              <Panel title="Hidden-test pass rate · API models" meta="api-crew + api-models + hybrid · 7 issues × 3 reps">
                <ArmBars arms={api} />
              </Panel>
            )}
          </div>
          <div className="span-4">
            <Panel title="How a run is scored">
              <dl className="kv">
                <dt>L1</dt><dd>names a file the issue really touches</dd>
                <dt>L2</dt><dd>changes src/ and every file parses</dd>
                <dt>L3</dt><dd>the 20 original tests still pass</dd>
                <dt>L4</dt><dd>the issue&apos;s hidden tests pass</dd>
              </dl>
              <p className="muted" style={{ margin: "14px 0 0" }}>
                Scored by an external oracle after the run, in the Docker sandbox. The agents never see the hidden tests or the gold files.
              </p>
            </Panel>
          </div>
        </div>

        <Panel title="Latest runs" meta={<Link className="meta" href="/runs/">View all {int(all.length)}</Link>} flush>
          <RunsTable runs={all} filters={false} limit={6} />
        </Panel>
      </div>
    </>
  );
}
