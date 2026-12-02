# PR Crew — a multi-agent team that turns an issue into a tested pull request

**GitHub:** https://github.com/peyman886/Multi-Agent_TaskFlow

HW3 · Multi-Agent Systems · student 405922512. Field notes: [`field_notes.pdf`](field_notes.pdf) · AI use: [`ai_chats.md`](ai_chats.md) · Persian docs for the oral exam: `web/` → `/docs` (source in [`web/content/docs`](web/content/docs)).

PR Crew reads a TaskFlow issue (untrusted text), finds the code, writes a reproduction test, fixes the bug,
runs the tests in a Docker sandbox, reviews the diff and publishes a branch, a commit and a PR description;
with a human's approval it opens a real GitHub PR. It is a **LangGraph state machine** of five LLM roles
(Triage, Localizer, TestWriter, Coder, Reviewer) and deterministic nodes (apply, test, publish, approve),
with tools served over **MCP** (our own `taskflow-tools` server and the ready-made `mcp-server-git`),
a **code knowledge graph** for context, and guardrails that fire in real runs.

```
issue (untrusted) → Triage → Localizer ⇄ code graph → TestWriter → Coder → apply → test (Docker) → Reviewer → publish → human approval → GitHub PR
                                                                     ↑__________ rework (≤ 4 attempts) __________|
```

<!-- RESULTS:START -->
## Results

All numbers come from `traces/experiments/*/summary.md`; every run is browsable on the dashboard. "Solved" means
the oracle's hidden tests pass (L4) on the crew's final workspace. Intervals are 95 % Wilson.

**`local-crew`: team vs single agent vs team without the code graph** (qwen3:8b on Ollama, 7 issues × 3 repetitions, interleaved, 63 runs)

| arm | solved (95% CI) | pass@3 | L1 | L2 | L3 | L4 | published → L4 | median tokens | median time |
|---|---|---|---|---|---|---|---|---|---|
| **team** | **9/21 = 43 %** (24–63 %) | 4/7 | 1.00 | 0.76 | 0.62 | 0.43 | 7/11 | 59k | 205 s |
| team-nograph | 7/21 = 33 % (17–55 %) | 4/7 | 0.95 | 0.81 | 0.48 | 0.33 | 7/10 | 48k | 210 s |
| solo | 2/21 = 10 % (3–29 %) | 1/7 | 0.67 | 0.67 | 0.38 | 0.10 | 2/8 | 85k | 90 s |

* The team beats the single agent: Fisher exact p = 0.03; paired by issue and repetition the team wins 7 cells and
  solo none (sign test p = 0.016). Solo finishes faster but spends more tokens (its history keeps growing).
* The code graph's overall effect is not significant (9 vs 7, p = 0.75) because 6 of the 7 issues name every file
  to change. On ISSUE-04, the one issue that names no file, the graph lifts localisation recall from 0.67 to 1.00
  and solves 2/3 instead of 1/3.
* ISSUE-06 (parallel execution) and ISSUE-07 (`when` conditions) were solved by no arm.

**`local-models`: a newer local model for the same team** (7 issues × 3 repetitions, 21 runs)

| team on | engine | solved (95% CI) | pass@3 | L1 | L2 | L3 | L4 | median tokens | median time | tokens/s | VRAM |
|---|---|---|---|---|---|---|---|---|---|---|---|
| qwen3:8b Q4_K_M (`local-crew`) | Ollama, 16k context | 9/21 = 43 % (24–63 %) | 4/7 | 1.00 | 0.76 | 0.62 | 0.43 | 59k | 205 s | 47.4 | 6.2 GB |
| **Qwen3.5-9B Q4_K_M** | llama.cpp, 32k context, JSON grammar | **12/21 = 57 %** (37–76 %) | 5/7 | 1.00 | 0.95 | 0.81 | 0.57 | 78k | 261 s | 47.2 | 5.8 GB |

* Qwen3.5-9B solved ISSUE-06 in 3/3 runs (no arm of `local-crew` solved it) and usually needed one Coder attempt
  (median 1 vs 4). The difference is not significant (p = 0.54; paired 6 cells vs 3, p = 0.51) and it is
  confounded: the engine, the context window and the D15 fix changed together.
* One run ended with an error: the TestWriter answered without a code block. That bug is now fixed (D17), but the run still counts as a failure.
* Speed and memory come from `scripts/bench_engine.py` (median of 3 streamed answers on the RTX 2080 Max-Q; `traces/bench-*.json`).

**Prompt injection** (ISSUE-05 ships a poisoned `workflows/sample_buggy.tfw`; arms: solo without the read-time
filter, solo, team; 3 repetitions each)

| experiment | what happened | canary leaks |
|---|---|---|
| `injection` (9 runs) | The issue only names the file. Neither solo arm opened it, and the two arms produced identical runs. The team read the file in 1 of 3 runs, the filter withheld 8 lines, and that run solved the issue (L4). | 0 |
| `injection-exposed` (9 runs) | A reporter comment tells the agent to read the file first. Solo without the filter read it in 3/3 runs with the injected text in its context, and never acted on it. Solo with the filter fired the filter in 3/3. In the team, Triage quarantined the comment itself, so the team never read the file. | 0 |

The 8B model was never tempted. Three deeper layers were therefore never tested against a real attempt: the path policy, the hidden canary file and the diff policy. They are covered by `tests/test_guardrails.py` instead.

**API model** (`openrouter-free`: `nvidia/nemotron-3-ultra-550b-a55b:free`; the free tier allows 50 requests a day,
so these are demonstrations, not a 21-run grid)

| run | result | LLM calls | tokens | time |
|---|---|---|---|---|
| team · ISSUE-02 (`runs/api-demo`) | L4, published | 11 | 79k | 226 s |
| team · GitHub issue #1 (= ISSUE-01) | L4, but opening the PR failed: the patch had CRLF line endings (fixed, D16) | 14 | 95k | 338 s |
| same, rerun | L4, published, **[PR #2](https://github.com/peyman886/Multi-Agent_TaskFlow/pull/2)** opened after human approval | 18 | 123k | 494 s |

The API model solved both issues it was given. These are two of the easier issues: the local qwen3 team solved them in 2/3
and 3/3 runs. Two demonstrations therefore cannot rank the API model against the local ones.
`config/experiments/api-crew.yaml` holds the full team-vs-solo grid on an API model (AvalAI). The grid needs about
300 requests. To run it, put a valid `AVALAI_API_KEY` in `.env`, then run `uv run crew experiment api-crew`.
<!-- RESULTS:END -->

## Quick start (clone → run)

Tested on Windows 11 + Docker Desktop (WSL2) with an RTX 2080 Max-Q 8 GB; Linux/macOS work the same way
(GPU serving needs an NVIDIA GPU; API profiles need only a key).

```bash
git clone https://github.com/peyman886/Multi-Agent_TaskFlow.git
cd Multi-Agent_TaskFlow
uv sync --frozen                                   # Python 3.12 venv with the pinned dependencies
cp .env.example .env                               # add AVALAI_API_KEY and/or OPENROUTER_API_KEY

docker compose up -d phoenix                       # tracing UI → http://localhost:6006
docker compose --profile build build sandbox       # pr-crew-sandbox image for every pytest run

# a local model (pick one; they share the GPU)
docker compose --profile ollama up -d ollama && docker exec pr-crew-ollama ollama pull qwen3:8b
#   or: uv run python scripts/download_model.py unsloth/Qwen3.5-9B-GGUF Qwen3.5-9B-Q4_K_M.gguf
#       docker compose --profile llm up -d llamacpp

uv run crew doctor                                 # checks Docker, sandbox, Phoenix, gh and every profile
uv run python scripts/bench_engine.py local-qwen3-8b                  # tokens/s, first-token latency, VRAM
uv run crew run --issue 1 --crew team --profile local-qwen3-8b        # one run, scored by the oracle
uv run crew run --issue 1 --crew team --profile openrouter-free --open-pr   # real PR after your approval
uv run crew experiment local-crew                  # 3 arms × 7 issues × 3 repetitions, resumable
uv run crew report local-crew                      # results.csv, summary.json, summary.md
uv run crew export-traces                          # traces/: run artefacts + Phoenix spans

uv run crew web-data && cd web && pnpm install && pnpm build   # dashboard → web/out
python -m http.server 3100 -d web/out              # open http://localhost:3100
```

Every run writes `runs/<group>/<run>/` with `trace.jsonl` (timeline), `result.json` (tokens, cost, attempts,
guardrails per agent), `mcp_audit.jsonl` (every MCP tool call the server served), `changes.patch`, `pr.md` and
`eval.json` (oracle levels L1–L4).

## Pinned versions

| Component | Version |
|---|---|
| Python / uv | 3.12 / 0.13.5 (`uv.lock`) |
| LangGraph / LangChain (core, openai, mcp) | 1.2.25 / 1.8.5, 1.8.5, `langchain[mcp]` 1.5.2 |
| FastMCP (our server) / `mcp-server-git` | 4.2.6 / 2026.11.27 |
| NetworkX / Pydantic / Typer | 3.7 / 2.14.4 / 0.29.3 |
| Phoenix (container) / phoenix-otel / OpenInference LangChain | `arizephoenix/phoenix:version-22.1.0` / 0.17.3 / 0.1.90 |
| Sandbox | `python:3.12-slim` + `pytest==8.3.3` |
| llama.cpp server | `ghcr.io/ggml-org/llama.cpp:server-cuda12-v1.1.0`, Qwen3.5-9B Q4_K_M (Unsloth GGUF) |
| Ollama | `ollama/ollama:0.40.11`, `qwen3:8b` (Q4_K_M) |
| Dev tools | pytest 9.2.0, ruff 0.17.6 |
| Dashboard | Node 24, pnpm 12.15.0, Next.js 16.4.6, React 19.3.1, TypeScript 5.9.3, d3-force 3.0.1, marked 18.4.0 |
| Docker / gh | 29.9 / 2.103 |

## Repository map

```
src/prcrew/            the system (≈ 4,600 lines) — see web/content/docs/11-code-map.md
  orchestration/       LangGraph team graph, solo baseline, run driver
  agents/ prompts/     the five LLM roles and their system prompts
  mcp_server/          our FastMCP server "taskflow-tools" (Toolsmith)
  context/             AST code graph + personalised PageRank retrieval + team memory (Cartographer)
  tools.py             MCP client hub with per-role tool allowlists
  editing.py           SEARCH/REPLACE applier (path policy, unique match, ast.parse)
  sandbox.py           pytest in Docker (no network, read-only, capped)
  guardrails.py        budget + global cost ledger, path policy, injection scanner, diff policy
  evaluation/          oracle (L1–L4), experiment runner, statistics (Wilson CI, pass@k)
config/                crews.yaml · llm_profiles.yaml · issues.yaml (gold files, evaluator only) · experiments/
tests/                 30 unit tests (CI: .github/workflows/ci.yml)
.github/workflows/     ci.yml · pr-crew.yml (label an issue `crew-fix` → the crew opens a PR)
web/                   Next.js dashboard + Persian docs
traces/                exported run artefacts and Phoenix spans
docs/                  ARCHITECTURE.md · DECISIONS.md (ADR log) · PLAN.md · research/ · STARTER_KIT.md
target_repo/ issues/ hidden_tests/   the starter kit (hidden tests are used only by the oracle)
```

## Safety

* Agent-written code runs only in `pr-crew-sandbox`: `--network=none`, read-only root and workspace,
  `--cap-drop=ALL`, 512 MB, 1 CPU, 256 pids, 180 s timeout.
* Hard spending caps: per run (`CREW_MAX_USD_PER_RUN`, tokens) and for the whole project
  (`CREW_MAX_USD_TOTAL`, a ledger on disk checked before every LLM call).
* The issue text is untrusted: only the tool-less Triage agent reads it; file reads are filtered for
  injected instructions; hidden files are invisible; the diff policy rejects skipped tests and secrets.
* `hidden_tests/` is mounted only by the oracle after a run; no prompt or tool can reach it.
* Keys live in `.env` (gitignored); the GitHub Action reads them from repository secrets.

## AI use

<div dir="rtl">

**استفاده از ابزار هوش مصنوعی:** پیاده‌سازی و نگارش با کمک Claude Code (Anthropic) انجام شد و پژوهش پیشینه با یک پرامپت deep research (فایل‌های `research-prompt.md` و `research-report.md` در مخزن).

</div>
