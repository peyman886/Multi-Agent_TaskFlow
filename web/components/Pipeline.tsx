// The team graph exactly as orchestration/team.py wires it, with each role's MCP allowlist (tools.py ROLE_TOOLS).
type Step = { id: string; label: string; sub: string; tools: string; agent: string };

const STEPS: Step[] = [
  { id: "triage", label: "Triage", sub: "reads the raw issue", tools: "no tools · quarantined", agent: "triage" },
  { id: "localize", label: "Localizer", sub: "finds the code", tools: "graph_query · read_file · search_code", agent: "localizer" },
  { id: "write_test", label: "Test writer", sub: "reproduces the bug", tools: "run_tests (sandbox)", agent: "test_writer" },
  { id: "code", label: "Coder", sub: "SEARCH/REPLACE edits", tools: "none · sees sources only", agent: "coder" },
  { id: "test", label: "Tester", sub: "pytest in Docker", tools: "run_tests", agent: "tester" },
  { id: "review", label: "Reviewer", sub: "diff policy + LLM", tools: "git_add · git_diff_staged", agent: "reviewer" },
  { id: "publish", label: "Publisher", sub: "branch, commit, PR", tools: "git_* (mcp-server-git)", agent: "publisher" },
];

const W = 1100;
const BOX_W = 132;
const GAP = (W - STEPS.length * BOX_W) / (STEPS.length - 1);
const X = (i: number) => i * (BOX_W + GAP);

export function Pipeline() {
  const yBox = 44;
  const hBox = 64;
  const codeX = X(3) + BOX_W / 2;
  return (
    <div className="pipeline">
      <svg viewBox={`0 0 ${W} 200`} role="img" aria-label="Team pipeline: triage, localizer, test writer, coder, tester, reviewer, publisher, with a rework loop back to the coder">
        <defs>
          <marker id="arr" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
            <path d="M0 0L8 4L0 8z" fill="#5d5f60" />
          </marker>
        </defs>
        {/* rework loop: tester and reviewer back to the coder */}
        {[4, 5].map((i) => (
          <path key={i} d={`M${X(i) + BOX_W / 2} ${yBox} C ${X(i) + BOX_W / 2} 6, ${codeX + 20} 6, ${codeX + 8} ${yBox - 2}`}
            fill="none" stroke="#a86f0c" strokeWidth="1.5" strokeDasharray="4 3" markerEnd="url(#arr)" />
        ))}
        <text x={(X(4) + X(5)) / 2 + BOX_W / 2 - 40} y="14" fontSize="12" fill="#92400e">rework · max 4 attempts</text>
        {STEPS.map((s, i) => (
          <g key={s.id}>
            {i > 0 && (
              <line x1={X(i - 1) + BOX_W + 2} x2={X(i) - 3} y1={yBox + hBox / 2} y2={yBox + hBox / 2} stroke="#5d5f60" strokeWidth="1.5" markerEnd="url(#arr)" />
            )}
            <rect x={X(i)} y={yBox} width={BOX_W} height={hBox} rx={8} fill={`var(--a-${s.agent})`} />
            <text x={X(i) + 12} y={yBox + 26} fontSize="14" fontWeight="600" fill={`var(--a-${s.agent}-ink)`}>{s.label}</text>
            <text x={X(i) + 12} y={yBox + 46} fontSize="12" fill="#3d4446">{s.sub}</text>
            <text x={X(i)} y={yBox + hBox + 22} fontSize="11.5" fill="#5d5f60">
              {s.tools.split(" · ").map((t, k) => (
                <tspan key={k} x={X(i)} dy={k === 0 ? 0 : 16}>{t}</tspan>
              ))}
            </text>
          </g>
        ))}
        <text x={W} y={192} fontSize="12" fill="#5d5f60" textAnchor="end">
          then human approval (LangGraph interrupt) → GitHub PR
        </text>
      </svg>
    </div>
  );
}
