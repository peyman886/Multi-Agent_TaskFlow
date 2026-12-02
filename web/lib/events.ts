import type { TraceEvent } from "./data";

// One plain line per trace event for the run page's log. Unknown kinds fall back to their name.
const s = (v: unknown) => (typeof v === "string" ? v : JSON.stringify(v));
const list = (v: unknown) => (Array.isArray(v) && v.length ? v.join(", ") : "nothing");

export function describe(e: TraceEvent): string {
  switch (e.kind) {
    case "run_start":
      return `Run started: issue ${e.issue_id}, ${e.crew} crew on ${e.profile}`;
    case "mcp_connect":
      return `Connected to MCP server ${e.server} (${(e.tools as string[]).length} tools)`;
    case "llm_call":
      return `${s(e.purpose)} · ${e.prompt_tokens} in / ${e.completion_tokens} out tokens · ${Number(e.seconds).toFixed(1)} s`;
    case "tool_call":
      return `${e.ok === false ? "Failed: " : ""}${e.tool}(${Object.keys((e.args as object) ?? {}).join(", ")})${e.error ? ` — ${s(e.error)}` : ""}`;
    case "artifact":
      return `Produced ${e.name}`;
    case "node_end":
      return `${e.node} finished in ${Number(e.seconds).toFixed(1)} s (${e.status})`;
    case "test_report":
      return `Tests ${e.ok ? "passed" : "failed"}: ${e.passed} passed, ${e.failed} failed, ${e.errors} errors`;
    case "reproduction_check":
      return e.reproduced
        ? `The new test reproduces the bug (${e.failed} failing)`
        : `The new test does not reproduce the bug${(e.broken as string[])?.length ? " — it is broken" : ""}`;
    case "apply":
      return e.ok ? `Applied ${e.blocks} edit blocks to ${list(e.changed)}` : `Edit rejected: ${list(e.errors)}`;
    case "rework":
      return `Back to the coder for attempt ${e.next_attempt} (${s(e.reason).replaceAll("_", " ")})`;
    case "contested_tests_dropped":
      return `Dropped the crew's own test: ${list(e.tests)} — ${s(e.reason)}`;
    case "regression_test_dropped":
      return `Dropped the crew's regression test (${s(e.reason)})`;
    case "guardrail":
      return `${s(e.rule)}: ${s(e.detail)} → ${s(e.action)}`;
    case "published_branch":
      return `Committed ${list(e.files)} on ${e.branch}`;
    case "interrupt":
      return "Paused for human approval";
    case "approval":
      return `Human ${e.granted ? "approved" : "declined"} the pull request (${s(e.mode)})`;
    case "github_pr":
      return e.url ? `Opened ${s(e.url)}` : `PR not opened: ${s(e.error ?? "")}`;
    case "localization_fallback":
      return "Localizer returned nothing usable; fell back to the code graph's top files";
    case "schema_retry":
      return "Model output did not match the schema; asked again";
    case "context_compaction":
      return "Context trimmed to stay inside the window";
    case "agent_output_error":
      return `Agent output error: ${s(e.error ?? "")}`;
    case "finalize":
      return `Finished: ${s(e.status).replaceAll("_", " ")} after ${e.attempts} attempt(s)${e.error ? ` — ${s(e.error)}` : ""}`;
    case "run_end":
      return `Run ended in ${Number(e.seconds).toFixed(0)} s`;
    case "crash":
      return `Crashed: ${s(e.error ?? "")}`;
    default:
      return e.kind.replaceAll("_", " ");
  }
}

// The log hides the noisiest kinds by default; the timeline above already shows them.
export const QUIET = new Set(["node_start", "llm_call", "tool_call", "context_compaction"]);
