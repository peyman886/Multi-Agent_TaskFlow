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
- [!] AvalAI key rejected ("recovery mode"); the key must be re-created at https://ava.al/keys. OpenRouter key = free tier only.

## Phase 1 — Skeleton & infrastructure (Base camp 1, 5)
- [ ] `docs/ARCHITECTURE.md`, `docs/DECISIONS.md` (ADR log), `CLAUDE.md`.
- [ ] `docker-compose.yml`: Phoenix (pinned), llama.cpp CUDA server (profile `llm`), Ollama (profile `ollama`).
- [ ] Sandbox image `pr-crew-sandbox` (starter Dockerfile) + `crew doctor`.
- [ ] Config: `config/llm_profiles.yaml`, `config/crews.yaml`, `.env.example`.

## Phase 2 — Core crew (Base camp 1–4, Team Player, Self-Correction)
- [ ] Domain models (`IssueSpec`, `Localization`, `FileEdit`, `TestReport`, `Review`, `RunOutcome`).
- [ ] Workspace (per-run copy + git baseline), SEARCH/REPLACE patch applier with path policy.
- [ ] Docker sandbox runner (no network, read-only mount, CPU/RAM caps).
- [ ] Custom FastMCP server `taskflow-tools` (Toolsmith) + ready-made `mcp-server-git` (Plug & Play).
- [ ] Code knowledge graph (AST + NetworkX), graph retrieval, team memory notes (Cartographer).
- [ ] Agents: Triage (quarantined), Localizer (tool loop), TestWriter, Coder, Reviewer; Solo baseline.
- [ ] LangGraph team graph with bounded rework loop; publisher (branch + commit + PR text).
- [ ] Guardrails: token/cost budget, step limits, tool allowlists, path policy, injection scanner, HITL.
- [ ] Tracing: Phoenix (OpenInference) + per-run JSONL timeline with tokens/cost per agent.
- [ ] Unit tests for the deterministic parts.

## Phase 3 — Local + API models (Local Hero)
- [ ] llama.cpp server (CUDA 12, v1.1.0) + Qwen3.5-9B Q4_K_M, measure tok/s + VRAM at 16K/32K.
- [ ] Ollama profile (qwen3:8b) as second local engine.
- [ ] AvalAI profiles (once the key works); OpenRouter fallback.

## Phase 4 — Experiments (Little Scientist, Injection Survivor, Guardrails evidence)
- [ ] Oracle: 4 progress levels (L1 localisation, L2 valid patch, L3 public tests, L4 hidden tests) run in the sandbox.
- [ ] Experiment runner: configs × issues × 3 repetitions, `results.csv`, pass@3.
- [ ] Analyse; rerun anything broken; collect three trace stories.

## Phase 5 — Real World + Automation
- [ ] Real PR on GitHub from a crew run (`crew run --open-pr`, human approval gate).
- [ ] GitHub Action: label `crew-fix` on an issue → crew runs (API profile) → PR.

## Phase 6 — Presentation layer
- [ ] Next.js dashboard (`web/`): runs, timeline, experiments, code graph, Persian docs for the oral exam.
- [ ] Field notes: `field_notes.html` (bilingual-safe RTL layout) → `field_notes.pdf` (≤ 2 pages).
- [ ] `README.md` (repo link first, clone → run, pinned versions), `ai_chats.md`, `traces/` export, zip packager.
