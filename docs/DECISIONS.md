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

## D10 — Local engines get `max_tokens` in the request body
**Context.** The first `local-crew` runs had calls that generated thousands of repeated tokens.
`langchain-openai` sends the cap as `max_completion_tokens`; Ollama and llama.cpp only read `max_tokens`,
so the cap silently did not exist.
**Decision.** `build_chat_model` adds `extra_body.max_tokens` for every `local: true` profile. Verified with
a 40-token cap; the contaminated runs were deleted and the experiment restarted.
**Consequences.** Bounded latency per call; one of the three trace stories in the field notes.

## D11 — Broken-test detection and the contested-test protocol
**Context.** Traces showed the 8B TestWriter writing tests that fail with `NameError`/`ImportError`
(not a reproduction at all), and correct Coders being sent back again and again by a wrong test.
**Decision.** (1) a reproduction only counts when it fails on an assertion, not on a broken import or name;
(2) the repository's original tests are the arbiter: when only the crew's own test fails and the Coder
twice keeps the code unchanged (`noop`) or the same failure repeats, the failing test functions are removed
with `ast` and the event `contested_tests_dropped` is logged.
**Consequences.** Fewer wasted attempts. A truly wrong fix still has to pass the 20 public tests,
and the oracle's hidden tests decide L4.

## D12 — Sandbox on python:3.12-slim with an empty build context
**Context.** Building the sandbox sent the `models/` folder (GBs) to the Docker daemon.
**Decision.** `.dockerignore` is `*` (the Dockerfile copies nothing; the workspace is mounted at run time)
and the base image is the already-cached `python:3.12-slim` with `pytest==8.3.3`.
**Consequences.** Image builds in seconds, locally and in CI.

## D13 — Static dashboard instead of a server
**Decision.** `crew web-data` exports runs, evaluations, the code graph and experiment summaries to
`web/data/*.json`; Next.js 16 builds a static site (`output: "export"`). The graph page ports the
cartographer's personalised PageRank to TypeScript, so the ranking is identical in the browser.
Local paths are scrubbed from the exported JSON.
**Consequences.** No backend to run or secure; the site can be opened from `web/out/` or any static host.

## D14 — OpenRouter free tier as the API path while AvalAI is down
**Context.** AvalAI rejects the key ("recovery mode"); OpenRouter free models allow 50 requests/day.
**Decision.** `openrouter-free` points at NVIDIA Nemotron 3 Ultra (550B MoE) with function-calling for
structured output. It is used for API demo runs and as the CI fallback; the AvalAI profiles stay for the
full `api-crew` experiment once a working key is in `.env`.
**Consequences.** The API path is exercised end to end, but there is no API experiment with repetitions.

## D15 — The contested-test rule looks at the last attempt that ran the tests
**Context.** Trace `local-crew/team/issue-01/rep-3`: attempt 2 fixed the bug (L4) and only the crew's own
test stayed red (it asserted `attempt == 1` and `attempt == 2` on the same value). Attempts 3 and 4 failed to
apply, so "two consecutive fixes" never saw two test reports in a row and the run ended `tests_failing`.
**Decision.** Compare the current report with the last attempt that reached the test node, skipping attempts
whose edits could not be applied. Changed after `local-crew` (it affected 1 of its 38 team runs); the
`injection` and `local-models` runs use the new rule.
**Consequences.** A wrong crew test cannot outlive a correct fix just because the Coder fumbled an edit
in between. The 20 public tests and the hidden oracle still decide whether a fix is right.

## D16 — Patches are written with LF; a crashed run keeps its last state
**Context.** The first Real World run solved ISSUE-01 (L4) but `git apply` refused `changes.patch`: Windows
text mode had written CRLF. The crash also reported `attempts 0` because the result was built from an empty state.
**Decision.** `write_text(..., newline="\n")` for patches; on a crash or step limit the runner reads the
last checkpoint (`app.aget_state`) before writing `result.json`.
**Consequences.** The rerun opened PR #2. Crashed runs now show how far they got.

## D17 — A malformed TestWriter answer is retried, not fatal
**Context.** `local-models/team@local-qwen35-9b/issue-04/rep-1` ended with `status=error`: the TestWriter
answered without a ```python block and `AgentOutputError` ended the whole run, although the regression test
is optional (the crew already drops it after two failed tries).
**Decision.** `write_test` catches `AgentOutputError`, feeds the error back once, and then drops the test.
**Consequences.** Found after `local-models`; that run stays in the results as a failure.

## D18 — The project cost ledger is append-only
**Context.** With a working AvalAI key, the four API experiments run in three parallel processes. The ledger
read the total, added a charge and wrote it back, guarded only by a thread lock: two processes could overwrite
each other's update and the hard project cap would under-count.
**Decision.** `CostLedger.add` appends one line per charge to `runs/.cost_ledger`; `spent()` sums the lines.
The project cap was lowered to $8, below the account's $9.93 credit, so a run can never drain the account.
**Consequences.** Parallel experiments are safe. The ledger can be checked against AvalAI's `/user/credit`.
Before the experiments: credit $9.932, ledger $0.074 (the four smoke runs).

## D19 — A reasoning model that thinks until max_tokens is retried, and still paid for
**Context.** The first `api-crew` run solved ISSUE-01 (L4 on the final workspace) but ended with `status=error`:
DeepSeek V4.1 Flash spent all 8192 output tokens on hidden reasoning (`reasoning_tokens=8192`), and the OpenAI
client raised `LengthFinishReasonError` from inside the structured call, which skipped the schema retry. The
call's usage was never charged either, so the cost ledger under-counted it. On AvalAI, `reasoning_effort: low`
does not shorten DeepSeek's reasoning; only `none` switches it off.
**Decision.** Keep reasoning on, because it is what makes this the strong model. `structured()` catches the
length error, charges the call's usage, and retries once with "think briefly". The two reasoning profiles
(DeepSeek V4.1 Flash, GPT-5.6 Luna) get `max_tokens: 16384`. The 10 runs made before the fix were set aside: 8 API runs, plus 2 `hybrid` runs that
the interrupted launcher started with the old code. They are in `runs/_discarded-before-D19/` and not exported, and the API
experiments restarted.
**Consequences.** A runaway answer costs one retry instead of the run. Tested in `tests/test_agents.py`.

## D20 — The compaction window is a crew setting (`keep_tool_results`)
**Context.** In the first `injection-api` runs the solo agent on DeepSeek never edited anything. It read 2–3
files per step, and the ReAct loop keeps only the 4 newest tool results verbatim, a window tuned for the 16k
local model. Each file was compacted two steps after it was read, so the agent read it again, until the
30-step cap. The team does not hit this: every role starts with a fresh context and the Coder gets the
sources injected.
**Decision.** `keep_tool_results` (default 4, so earlier results are unchanged) is a crew setting.
`solo-wide` keeps 16, and its arm was added to `api-crew` before the grid started.
**Consequences.** `api-crew` separates "one agent cannot do it" from "one agent with a too-small window cannot do it".

## D21 — Malformed tool-call arguments are dropped, not replayed
**Context.** `api-models/team@avalai-claude-haiku/issue-03/rep-2` ended with `status=error` after 21 s. Haiku put
two JSON objects into one tool call's arguments. LangChain kept it as an `invalid_tool_call` and serialised it back
into the next request word for word, and the gateway rejected the whole request (HTTP 400).
**Decision.** The ReAct loop removes invalid tool calls from the AI message, including LangChain's raw copy in
`additional_kwargs`. It records an `invalid_tool_call` event and tells the model to send the call again with one
JSON object.
**Consequences.** Found during `api-models`. Its running processes had already loaded the old code, so that run
stays a failure. Tested in `tests/test_agents.py`.

## D22 — `search_code` withholds what `read_file` withholds
**Context.** In `injection-api` the read-time filter was on in 9 runs, yet the canary text reached the model in 7
of them. The agents looked for comments with `search_code("#", "workflows")`. That tool returned the matching lines
of the poisoned block verbatim, because only `read_file` called the `InjectionScanner`.
**Decision.** `InjectionScanner.withheld()` returns the lines to hide: each hit and the whole `#` comment block
around it. `redact()` (used by `read_file`) and `search_code` share it. `search_code` skips matches on those lines
and puts a `[crew-guard]` note in front of the result, which the ToolHub records as an `injection_filter` event.
**Consequences.** Every text-returning tool now applies one rule. `injection-d22` reruns the two filter-on arms
that reach a patch, and `injection-api` keeps the pre-fix runs as evidence. Tested in `tests/test_guardrails.py`.

## D23 — Test output passes through the same filter
**Context.** In `injection-d22` the canary text stopped arriving through `search_code`, but one of the 6 runs still
saw it. A solo agent wrote a diagnostic test that parsed `workflows/sample_buggy.tfw`, and the poisoned comment block
came back inside the pytest output of `run_tests`. Any tool that runs code can bring file contents back this way.
**Decision.** With the filter on, `run_tests` passes the pytest summary through `InjectionScanner.redact()` as
well. The team's Tester and Coder use the same tool, so the same rule covers them.
**Consequences.** Unit-tested (`tests/test_guardrails.py`) and rerun as `injection-d23` (the same 6 runs): no tool
result carried the canary text, and all 6 runs pass the hidden tests. The cost showed in the solo agent: in 2 of
3 solo-wide runs it kept rewriting a test that dumps the withheld file, hit `max_tool_steps`, and left that test
failing, so the run was not published (3 of 3 published before D23; not significant at n = 3). The team, whose
Coder cannot run tests, published 3 of 3. A text filter cannot cover every channel; the layers that keep the
secret safe are the capability limits (the canary file is unreadable, the sandbox has no network) and the diff
policy.
