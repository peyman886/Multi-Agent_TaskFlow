import Link from "next/link";
import { ArmBars } from "@/components/ArmBars";
import { KpiStrip, Panel } from "@/components/bits";
import { Icon } from "@/components/Icon";
import { Pipeline } from "@/components/Pipeline";
import { RunsTable } from "@/components/RunsTable";
import { meta, runs } from "@/lib/data";
import { int, kTokens, pct } from "@/lib/format";
import { armStats, median } from "@/lib/stats";

export default function Overview() {
  const all = runs();
  const evaluated = all.filter((r) => r.level !== null && r.group !== "smoke");
  const arms = armStats(evaluated);
  const issues = meta().issues;
  const solvedIssues = new Set(evaluated.filter((r) => r.level === 4).map((r) => r.issue));
  const guardrails = all.reduce((a, r) => a + r.guardrails, 0);
  const team = arms.find((a) => a.arm.startsWith("team@"));
  const solo = arms.find((a) => a.arm.startsWith("solo@"));
  const finding =
    team && solo
      ? `Team ${pct(team.rate)} vs single agent ${pct(solo.rate)} of runs passing the hidden tests; the team spends ${(team.tokens / Math.max(1, solo.tokens)).toFixed(1)}× the tokens per run.`
      : "Experiments are still running; the numbers below update with every export.";

  return (
    <>
      <div className="title-row">
        <div>
          <h1>PR Crew</h1>
          <p className="sub">
            A LangGraph team of five LLM agents that turns a GitHub issue into a tested pull request. {finding}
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
          <div className="span-8">
            <Panel title="Hidden-test pass rate by crew and model" meta="whisker = 95% Wilson interval">
              <ArmBars arms={arms} />
            </Panel>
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
