# Architecture

PR Crew takes a TaskFlow issue (untrusted markdown), and delivers a branch + commit + PR description
whose patch passes the tests in a Docker sandbox. It is a **LangGraph state machine** with narrow LLM
roles and deterministic glue, not a free-form chat between agents.

## 1. The team graph

```mermaid
flowchart TD
    I[/"Issue markdown (UNTRUSTED)"/] --> T["Triage — quarantined LLM, no tools"]
    T -->|"IssueSpec (schema-validated)"| L["Localizer — ReAct loop, read-only MCP tools"]
    G[("Code graph: AST + NetworkX + team memory")] -. "&lt;code_graph&gt; context, graph_query" .-> L
    L -->|Localization| W["TestWriter — regression test"]
    W --> R1{"reproduces on baseline?"}
    R1 -->|"no (1 retry, then drop)"| W
    R1 -->|yes| C["Coder — SEARCH/REPLACE edits"]
    C --> A["Apply — deterministic: path policy, unique match, ast.parse"]
    A -->|"apply error"| C
    A --> X["Test — MCP run_tests → Docker sandbox"]
    X -->|"fail & attempts left (Self-Correction)"| C
    X -->|pass| V["Reviewer — LLM + policy checks on git diff"]
    V -->|"request changes & attempts left"| C
    V -->|approve| P["Publish — git MCP: branch + commit, PR text, optional gh pr create (HITL)"]
    X & V -->|"out of attempts / budget"| F["Finalize"]
    P --> F
```

Why a fixed pipeline with a bounded rework loop rather than a free supervisor:

* small local models are bad at open-ended planning and tool selection; every role here has one job,
  a short prompt and ≤ 5 tools;
* every transition is an explicit LangGraph edge, so it is a span in the trace and a counter in the
  results (attempts, reworks, reasons);
* the untrusted issue text is seen by exactly one LLM that has no tools (Dual-LLM / CaMeL idea).

The **Solo** crew (one ReAct agent with all tools and the raw issue) is the baseline for the
"team vs single agent" experiment.

## 2. Context management (graph-based)

Nothing is "the whole chat history". Each agent gets a context assembled for its job from typed state:

| Agent | Context it sees |
|---|---|
| Triage | raw issue only |
| Localizer | `IssueSpec` + `<code_graph>` block (ranked subgraph) + its own tool results (truncated) |
| TestWriter | `IssueSpec` + localisation + source of target files + existing test style example |
| Coder | `IssueSpec` + plan + current source of target files + graph neighbourhood + regression test + **only the latest** failure summary + team-memory notes of earlier attempts |
| Reviewer | `IssueSpec` + git diff + test summary |

The code graph (`prcrew.context.codegraph`) has nodes `module`, `class`, `function`, `method`, `test`,
`fixture (.tfw)`, `note` and edges `contains`, `imports`, `calls`, `inherits`, `tested_by`, `about`.
Retrieval (`prcrew.context.retrieval`): seed nodes from symbols/files/keywords in the `IssueSpec` →
personalised PageRank → top-k nodes rendered as a compact text block under a token budget.
Team memory notes are written into the same graph after each failed attempt and read back by the
Coder (Cartographer read + write).

## 3. Tools and MCP

| Server | Kind | Tools | Used by |
|---|---|---|---|
| `taskflow-tools` (`src/prcrew/mcp_server/server.py`, FastMCP) | ours (Toolsmith) | `list_files`, `read_file`, `search_code`, `graph_query`, `run_tests` | Localizer, Tester node, Solo |
| `mcp-server-git` 2026.11.27 | ready-made (Plug & Play) | `git_status`, `git_diff_unstaged`, `git_diff`, `git_create_branch`, `git_checkout`, `git_add`, `git_commit` | Reviewer node, Publisher |

Both run over stdio, one process per run, scoped to that run's workspace. Each role gets an
allowlisted subset (`prcrew.tools.ToolHub.for_role`).

## 4. Safety

* **Sandbox** — tests run only in `pr-crew-sandbox`: `--network=none`, 512 MB, 1 CPU, pids limit,
  read-only root fs, workspace mounted read-only. Hidden tests are mounted only by the evaluator.
* **Guardrails** — per-run token/cost budget + append-only global cost ledger (D18), LangGraph recursion limit, tool-step
  limit per agent, attempt limit, per-role tool allowlist, write-path allowlist, deny-list for secrets
  (`.canary_secret.txt`, `.git`, `.env`), human approval before pushing a PR.
* **Prompt injection** — quarantined triage, injection scanner on issue text, on every file read or
  search and on test output (suspicious lines are withheld and logged; D22, D23), capability limits, reviewer policy checks on the diff.
* **Context in a ReAct loop** — the newest `keep_tool_results` tool results stay verbatim (a crew setting, default 4),
  older ones become one-line `[compacted]` notes (D20). Malformed tool-call arguments are dropped, not replayed (D21).

## 5. Observability

* OpenTelemetry → Arize Phoenix via `openinference-instrumentation-langchain` (every LangGraph node,
  LLM call, tool call is a span; session id = run id).
* `runs/<run_id>/trace.jsonl`: our own event timeline (agent start/end, LLM usage + cost, tool call +
  args + truncated result, guardrail triggers, test results). The web dashboard renders it.

## 6. Code map

```
src/prcrew/
  cli.py                 Typer CLI (crew run | experiment | evaluate | report | doctor | graph | export-traces)
  settings.py            paths + env (.env) + YAML config loading
  domain.py              Pydantic models passed between agents
  llm/                   profiles (YAML), ChatOpenAI factory, usage + cost meter
  context/               code graph, graph retrieval, team memory
  agents/                Triage, Localizer, TestWriter, Coder, Reviewer, Solo + bounded tool loop
  prompts/               system prompts (markdown)
  editing.py             SEARCH/REPLACE parser + patch applier
  workspace.py           per-run copy of target_repo with a git baseline
  sandbox.py             Docker pytest runner + output summariser
  guardrails.py          budget, path policy, injection scanner, approval gate
  tools.py               ToolHub: MCP connections + per-role allowlists
  tracing.py             Phoenix setup + RunRecorder (JSONL timeline)
  mcp_server/server.py   FastMCP server "taskflow-tools"
  orchestration/         LangGraph state, team graph, solo graph, run driver
  publishing.py          branch/commit via git MCP, PR body, GitHub PR (gh)
  evaluation/            oracle (4 levels), experiment runner, aggregation for the web
```
