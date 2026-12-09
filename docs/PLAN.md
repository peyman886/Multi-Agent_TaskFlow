# Execution plan & progress log

Living checklist for HW3 (Multi-Agent Systems, "The Pull Request Crew").
Every phase lists **what** is being built, **why** (which grading item it serves) and **status**.
Update this file at the end of every phase.

Grading recap (100 XP): Base camp 40 · 5 best badges 40 (≥1 from category 1) · Field notes 20 · Show & tell (separate).

## Phase 0 — Groundwork ✅
- [x] Read `docs/assignment/HW3.md`, research prompt and report.
- [x] Clone the starter kit into this repo, keeping its history (`upstream` remote = course repo).
- [x] Inspect hardware: RTX 2080 Max-Q 8 GB (Turing, sm_75, CUDA 12.9 driver 576.28), Docker Desktop 29.9 + WSL2, GPU pass-through OK.
- [x] Tooling: `uv` 0.13 (Python 3.12), `pnpm` 12 / Node 24 (web), `gh` 2.103 (logged in).
- [x] Pin Python deps (`pyproject.toml` + `uv.lock`).
- [x] AvalAI key: the first one was rejected ("recovery mode"); a new key works from 2026-12-09. OpenRouter key = free tier only.

## Phase 1 — Skeleton & infrastructure (Base camp 1, 5) ✅
- [x] `docs/ARCHITECTURE.md`, `docs/DECISIONS.md` (ADR log), `CLAUDE.md`.
- [x] `docker-compose.yml`: Phoenix (pinned), llama.cpp CUDA server (profile `llm`), Ollama (profile `ollama`).
- [x] Sandbox image `pr-crew-sandbox` (starter Dockerfile) + `crew doctor`.
- [x] Config: `config/llm_profiles.yaml`, `config/crews.yaml`, `.env.example`.

## Phase 2 — Core crew (Base camp 1–4, Team Player, Self-Correction) ✅
- [x] Domain models (`IssueSpec`, `Localization`, `FileEdit`, `TestReport`, `Review`, `RunOutcome`).
- [x] Workspace (per-run copy + git baseline), SEARCH/REPLACE patch applier with path policy.
- [x] Docker sandbox runner (no network, read-only mount, CPU/RAM caps).
- [x] Custom FastMCP server `taskflow-tools` (Toolsmith) + ready-made `mcp-server-git` (Plug & Play).
- [x] Code knowledge graph (AST + NetworkX), graph retrieval, team memory notes (Cartographer).
- [x] Agents: Triage (quarantined), Localizer (tool loop), TestWriter, Coder, Reviewer; Solo baseline.
- [x] LangGraph team graph with bounded rework loop; publisher (branch + commit + PR text).
- [x] Guardrails: token/cost budget, step limits, tool allowlists, path policy, injection scanner, HITL.
- [x] Tracing: Phoenix (OpenInference) + per-run JSONL timeline with tokens/cost per agent.
- [x] Unit tests for the deterministic parts.

## Phase 3 — Local + API models (Local Hero)
- [ ] llama.cpp server (CUDA 12, v1.1.0) + Qwen3.5-9B Q4_K_M, measure tok/s + VRAM at 16K/32K.
- [x] Ollama profile (qwen3:8b) as second local engine.
- [x] AvalAI profiles (once the key works); OpenRouter fallback.

## Phase 4 — Experiments (Little Scientist, Injection Survivor, Guardrails evidence)
- [x] Oracle: 4 progress levels (L1 localisation, L2 valid patch, L3 public tests, L4 hidden tests) run in the sandbox.
- [x] Experiment runner: configs × issues × 3 repetitions, `results.csv`, pass@3.
- [ ] Analyse; rerun anything broken; collect three trace stories.

## Phase 5 — Real World + Automation
- [ ] Real PR on GitHub from a crew run (`crew run --open-pr`, human approval gate).
- [x] GitHub Action: label `crew-fix` on an issue → crew runs (API profile) → PR.

## Phase 6 — Presentation layer (dashboard ✅)
- [x] Next.js dashboard (`web/`): runs, timeline, experiments, code graph, Persian docs for the oral exam.
- [ ] Field notes: `field_notes.html` (bilingual-safe RTL layout) → `field_notes.pdf` (≤ 2 pages).
- [ ] `README.md` (repo link first, clone → run, pinned versions), `ai_chats.md`, `traces/` export, zip packager.

## Progress log
- 2026-12-02 — Crew, MCP servers, code graph, guardrails, oracle and experiment runner done; 30 unit tests green.
- 2026-12-02 — Found and fixed: local engines ignored the token cap (D10); 8B TestWriter wrote broken or wrong
  tests (D11). Contaminated runs deleted, `local-crew` restarted.
- 2026-12-02 — Dashboard + Persian docs; Phoenix 22 auth turned off on the localhost-only dev server (spans were
  rejected with 401); OpenRouter free tier (Nemotron 3 Ultra) as the API path while AvalAI is down (D14).
- 2026-12-09 — New AvalAI key. Append-only cost ledger for parallel experiments (D18). First API runs exposed
  three bugs: reasoning cut off at max_tokens (D19), a compaction window too small for API models (D20), malformed
  tool-call JSON replayed to the API (D21). Pre-fix runs set aside; `api-crew`, `api-models`, `hybrid` and
  `injection-api` run in parallel processes. `injection-api` found that `search_code` bypassed the read-time filter
  (D22); the rerun `injection-d22` found the last channel, pytest output (D23), and `injection-d23` confirmed
  the fix (0 of 6 runs saw the text; 2 solo runs ran out of steps instead). Issue #3 → PR #4 through the
  GitHub Action (L4). Experiments and CI cost $4.05 on the key (about $4.10 with the smoke runs).
