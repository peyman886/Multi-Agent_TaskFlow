# AI use · استفاده از ابزار هوش مصنوعی

<div dir="rtl">

**استفاده از ابزار هوش مصنوعی:** پیاده‌سازی و نگارش با کمک Claude Code (Anthropic) انجام شد و پژوهش پیشینه با یک پرامپت deep research (فایل‌های `research-prompt.md` و `research-report.md` در مخزن).

</div>

## Tools used while building the project

| Tool | Used for |
|---|---|
| Claude Code (Anthropic) | Implementation, tests, dashboard, documentation and the field notes |
| Deep-research prompt | Background research on multi-agent coding systems, MCP, code graphs and prompt-injection defences: [`docs/research/research-prompt.md`](docs/research/research-prompt.md) → [`docs/research/research-report.md`](docs/research/research-report.md) |

## Models the crew itself runs on

These are the LLMs *inside* the system (the agents), configured in [`config/llm_profiles.yaml`](config/llm_profiles.yaml).

| Profile | Model | Where it runs | Used in |
|---|---|---|---|
| `local-qwen3-8b` | Qwen3-8B, Q4_K_M | Ollama 0.40.11 on the laptop GPU (RTX 2080 Max-Q, 8 GB) | `local-crew`, `injection`, `injection-exposed` experiments |
| `local-qwen35-9b` | Qwen3.5-9B, Q4_K_M (Unsloth GGUF) | llama.cpp server-cuda12 v1.1.0 on the same GPU | `local-models` experiment |
| `openrouter-free` | NVIDIA Nemotron 3 Ultra (550B MoE) | OpenRouter free tier (API) | API demo runs, the real GitHub PR (#2), default profile of the GitHub Action |
| `avalai-*` | DeepSeek V4.1 Flash, Claude Haiku 5.5, GPT-5.6 Luna, Qwen3.5-27B | AvalAI gateway (API) | `api-crew`, `api-models`, `hybrid` (with `local-qwen35-9b` for Triage and Localizer), `injection-api`, and the CI profile of the GitHub Action. The first key returned 401; the experiments ran with a new key |
