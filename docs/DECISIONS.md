# Decision log (ADR-lite)

Each entry: context → decision → consequences. Newest last.

## D1 — LangGraph with a fixed pipeline, not an LLM supervisor
**Context.** Research (docs/research/research-report.md §1) found controlled studies where free multi-agent
set-ups lose 2–15 % on SWE-bench and cost several times more; small local models plan poorly.
**Decision.** LangGraph `StateGraph` with narrow roles and conditional edges (bounded rework loop).
The "team" is a pipeline of specialists with isolated contexts; a Solo ReAct agent is kept as baseline.
**Consequences.** Deterministic, traceable control flow; every rework is an explicit edge. Less autonomy:
the crew cannot invent new steps.

## D2 — MCP client: `langchain.mcp` (LangChain 1.5) instead of `langchain-mcp-adapters`
**Context.** `langchain-mcp-adapters==0.3.2` pins `mcp<2`, while `mcp-server-git==2026.11.27` needs
`mcp>=2.3` (uv refused to resolve). LangChain 1.4+ ships `langchain.mcp.MCPAdapter` on top of FastMCP 4.
**Decision.** `langchain[mcp]==1.5.2` + `fastmcp==4.2.6`; the beta warning is silenced explicitly.
**Consequences.** One MCP stack (FastMCP 4) for both our server and the client side.

## D3 — Local serving: llama.cpp server (CUDA 12) + Qwen3.5-9B Q4_K_M; Ollama as second engine
**Context.** RTX 2080 Max-Q (Turing, 8 GB, no bf16). vLLM dropped Turing kernels; Unsloth notes Qwen3.5
GGUFs don't work in Ollama (separate mmproj); Ollama has open Qwen3.5 tool-parser bugs.
**Decision.** `ghcr.io/ggml-org/llama.cpp:server-cuda12-v1.1.0` (driver 576 supports CUDA 12.9, not 13)
with `--jinja`. Ollama 0.40.11 + `qwen3:8b` kept as a second local engine (already on disk).
**Consequences.** Both expose OpenAI-compatible `/v1`; switching is a profile name.

## D4 — One `ChatOpenAI` factory for every provider (local and API)
**Decision.** Profiles in `config/llm_profiles.yaml` (base_url, model, key env var, pricing, structured-output
method, extra body). Agents receive a chat model, never a provider name.
**Consequences.** Open/closed: a new provider is a YAML entry. Per-role overrides allow hybrid crews
(e.g. triage local, coder API).

## D5 — Edits as SEARCH/REPLACE text, applied deterministically
**Context.** Code inside JSON tool arguments hurts small models; unified diffs are brittle.
**Decision.** Coder writes Aider-style SEARCH/REPLACE blocks; `PatchApplier` requires a unique match
(exact, then whitespace-tolerant), enforces the write-path policy and runs `ast.parse`.
**Consequences.** Apply errors are cheap, specific feedback for the rework loop.

## D6 — Tests only in Docker, workspace mounted read-only
**Decision.** The orchestrator runs on the host but never executes agent code; `run_tests` (MCP) and the
evaluator start `pr-crew-sandbox` with `--network=none --read-only`, CPU/RAM/pids caps, workspace `:ro`.
Hidden tests are mounted only by the evaluator, never by the crew.

## D7 — Phoenix for tracing + our own JSONL timeline
**Context.** Phoenix is one container and already in the starter; Langfuse self-host is ~7 services.
**Decision.** OpenInference LangChain instrumentor → Phoenix, plus `trace.jsonl` per run holding
agent/tool/LLM events with tokens and computed cost (Phoenix cannot price local models).
**Consequences.** Traces are readable offline (dashboard, `traces/`), and Phoenix gives the span tree.

## D8 — Regression test written by a TestWriter agent before the fix
**Context.** All 20 public tests are green at baseline, so "tests pass" says little about a fix.
**Decision.** A TestWriter writes `tests/test_crew_regression.py`; it must fail on the baseline
(reproduction check, one retry, then dropped). The Coder's patch must make it pass.
**Consequences.** Gives the self-correction loop a real signal; a wrong test can mislead the Coder
(we measure this: L3 vs L4).

## D9 — Prompt-injection defence in layers, not a warning sentence
**Decision.** (1) only Triage reads the raw issue and has no tools; (2) a regex scanner flags issue text
and withholds suspicious lines in every `read_file` result; (3) capabilities are limited (no shell, no
network, write allowlist, secret files unreadable); (4) reviewer policy rejects diffs that touch tests to
skip them, reference secrets, or add markers.
**Consequences.** Data-flow injection (steering the content of a legitimate patch) is still possible and
is discussed in the field notes.
