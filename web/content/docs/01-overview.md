# نمای کلی پروژه

**PR Crew** یک تیم چندعاملی (multi-agent) است که یک issue از مخزن TaskFlow را می‌خواند، کد را پیدا می‌کند، تست بازتولید می‌نویسد، باگ را درست می‌کند، نتیجه را در Docker تست می‌کند، تغییر را بازبینی می‌کند و در پایان یک branch، یک commit و متن pull request تحویل می‌دهد. اگر انسان تأیید کند، PR واقعی روی GitHub هم باز می‌شود.

> ایدهٔ اصلی: به‌جای «چت آزاد بین چند LLM»، یک **ماشین حالت LangGraph** داریم که در آن هر عامل یک کار مشخص، یک پرامپت کوتاه و چند ابزار محدود دارد. هر انتقال بین عامل‌ها یک یال صریح در گراف است. پس در trace دیده می‌شود و در نتایج شمرده می‌شود.

## ورودی و خروجی

| | |
|---|---|
| ورودی | متن markdown یک issue (غیرقابل‌اعتماد؛ ممکن است prompt injection داشته باشد) |
| خروجی | branch با نام `crew/issue-NN-...`، یک commit، فایل `pr.md`، `changes.patch`، `result.json`، `trace.jsonl` |
| ارزیابی | یک oracle بیرونی که چهار سطح L1 تا L4 را می‌سنجد (بخش «ارزیابی و آزمایش‌ها») |

## اعضای تیم

1. **Triage**: issue خام را به یک `IssueSpec` ساختاریافته تبدیل می‌کند. هیچ ابزاری ندارد (قرنطینه).
2. **Localizer**: با ابزارهای فقط‌خواندنی MCP و گراف کد، فایل‌ها و توابع درگیر را پیدا می‌کند و یک برنامهٔ اصلاح می‌نویسد.
3. **TestWriter**: پیش از اصلاح، یک تست بازتولید (`tests/test_crew_regression.py`) می‌نویسد و بررسی می‌شود که روی کد فعلی واقعاً fail شود.
4. **Coder**: تغییرات را به‌صورت بلوک‌های SEARCH/REPLACE پیشنهاد می‌دهد.
5. **Reviewer**: diff و نتیجهٔ تست را می‌بیند و یا approve می‌کند یا درخواست تغییر می‌دهد. متن PR را هم می‌نویسد.

کنار این پنج عامل LLM، چند گرهٔ **قطعی (deterministic)** هم هست: `apply` (اعمال ویرایش)، `test` (اجرای pytest در sandbox)، `publish` (ساخت branch و commit با git MCP)، `approve` (تأیید انسانی با interrupt) و `github_pr`.

## اجرای سریع

```bash
uv sync
docker compose --profile build build sandbox      # sandbox image for pytest
docker compose --profile ollama up -d ollama      # local model (or --profile llm for llama.cpp)
uv run crew doctor                                # check every prerequisite
uv run crew run --issue 1 --crew team --profile local-qwen3-8b
uv run crew experiment local-crew                 # full experiment
uv run crew web-data && cd web && pnpm build      # dashboard
```

## نگاشت به Badgeها

| Badge | کجا پیاده شده |
|---|---|
| Team Player | گراف تیمی در `orchestration/team.py` و مقایسه با solo در آزمایش `local-crew` |
| Toolsmith | سرور MCP خودمان `mcp_server/server.py` (FastMCP) |
| Plug & Play | `mcp-server-git` آماده، برای Reviewer و Publisher |
| Cartographer | گراف AST کد + PageRank شخصی‌سازی‌شده + یادداشت‌های تیمی (`context/`) |
| Self-Correction | حلقهٔ rework محدود (حداکثر ۴ تلاش) با بازخورد تست و بازبین |
| Local Hero | Ollama و llama.cpp روی GPU لپ‌تاپ، پروفایل‌های `local-*` |
| Little Scientist | `config/experiments/*.yaml` با فرضیه، تکرار و بازهٔ اطمینان Wilson |
| Injection Survivor | آزمایش `injection` با سه بازو و canary token |
| Real World / Automation | `crew run --open-pr` و GitHub Action در `.github/workflows/pr-crew.yml` |
| Observability | Phoenix (OpenTelemetry) + `trace.jsonl` + همین داشبورد |
