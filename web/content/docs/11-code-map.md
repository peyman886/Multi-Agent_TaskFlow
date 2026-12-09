# نقشهٔ کد

کل بک‌اند حدود ۴۵۰۰ خط Python در `src/prcrew/` است. هر فایل یک مسئولیت دارد (SRP). وابستگی‌ها از بیرون تزریق می‌شوند (DIP)، مثلاً عامل‌ها یک `AgentRuntime` با recorder، budget و ToolHub می‌گیرند و `TeamCrew` مجموعهٔ عامل‌ها (`TeamAgents`) را از بیرون دریافت می‌کند.

## ورودی‌ها

| فایل | خط | نقش |
|---|---|---|
| `cli.py` | ۲۸۱ | Typer CLI با فرمان‌های `run`، `evaluate`، `experiment`، `report`، `graph stats/context`، `web-data`، `export-traces` و `doctor` |
| `settings.py` | ۷۶ | مسیرها، خواندن `.env` و YAMLها، سقف‌های هزینه |
| `domain.py` | ۱۱۱ | مدل‌های Pydantic بین عامل‌ها: `IssueSpec`، `Localization`، `Review`، `FileEdit`، `ApplyResult`، `TestReport`، `Attempt`، `RunStatus` |

## هماهنگی (`orchestration/`)

| فایل | نقش |
|---|---|
| `state.py` | `CrewState` (TypedDict) |
| `config.py` | خواندن `crews.yaml` و ادغام با پیش‌فرض‌ها ← `CrewConfig` |
| `team.py` | گراف تیمی: گره‌ها، یال‌های شرطی، rework، پروتکل تست مورد مناقشه، interrupt |
| `solo.py` | گراف خط پایه |
| `runner.py` | `CrewRunner`: workspace، MCP، budget، اجرای گراف، تأیید انسانی، نوشتن خروجی‌ها |

## عامل‌ها (`agents/`) و پرامپت‌ها (`prompts/`)

| فایل | نقش |
|---|---|
| `base.py` | `LLMAgent`: فراخوانی LLM با شمارش توکن و هزینه، `structured()`، حلقهٔ ابزار محدود، فشرده‌سازی context |
| `team.py` | `TriageAgent`، `LocalizerAgent`، `TestWriterAgent`، `CoderAgent`، `ReviewerAgent` |
| `solo.py` | `SoloAgent` |
| `prompts/*.md` | یک پرامپت سیستمی برای هر نقش |

## زیرساخت

| فایل | نقش |
|---|---|
| `llm.py` | پروفایل‌ها و `build_chat_model` (یک `ChatOpenAI` برای همه) |
| `tools.py` | `ToolHub`: اتصال MCP، allowlist نقش‌ها، ثبت هر فراخوانی |
| `mcp_server/server.py` | سرور FastMCP `taskflow-tools` |
| `context/codegraph.py` | ساخت گراف AST، `resolve`، `callers`، `tests_for`، یادداشت‌ها |
| `context/retrieval.py` | بذرها، PageRank شخصی‌سازی‌شده، رندر `<code_graph>` |
| `editing.py` | parser و applier بلوک‌های SEARCH/REPLACE (اتمی، fuzzy، بررسی syntax) |
| `workspace.py` | کپی `target_repo` برای هر اجرا با git baseline (بدون فایل‌های مخفی) |
| `sandbox.py` | اجرای pytest در Docker و خلاصه کردن خروجی |
| `guardrails.py` | `Budget`، `CostLedger`، `PathPolicy`، `InjectionScanner`، سیاست diff |
| `publishing.py` | branch و commit با git MCP، متن PR، `gh pr create` |
| `tracing.py` | Phoenix و `RunRecorder` |
| `webdata.py` | خروجی JSON برای داشبورد |

## ارزیابی (`evaluation/`)

| فایل | نقش |
|---|---|
| `oracle.py` | سطوح L1 تا L4 و بررسی canary |
| `experiment.py` | `Arm`، `Experiment`، `ExperimentRunner` (درهم‌آمیخته و قابل ادامه) |
| `report.py` | Wilson، pass@k، تجمیع، CSV، JSON و Markdown |

## بقیهٔ مخزن

```
config/            crews.yaml · llm_profiles.yaml · issues.yaml · experiments/*.yaml
docker/            sandbox.Dockerfile
docker-compose.yml phoenix · sandbox · llamacpp (profile llm) · ollama (profile ollama)
tests/             37 pytest unit tests
target_repo/       the TaskFlow repository the crew works on
web/               this dashboard (Next.js 16, static export)
runs/              run outputs (trace.jsonl, result.json, eval.json, changes.patch, pr.md)
traces/            Phoenix spans for the submission
.github/workflows/ ci.yml · pr-crew.yml
```

## اصول طراحی که رعایت شد

* **بدون over-engineering**: نه کلاس انتزاعی بی‌مصرف، نه plugin system، نه پایگاه داده. YAML برای پیکربندی و JSON برای خروجی کافی است.
* **LLM برای قضاوت، کد برای قطعیت**: هر چیزی که می‌شود قطعی انجام داد (اعمال ویرایش، اجرای تست، git و ارزیابی) LLM نیست.
* **پیکربندی به‌جای کد**: هر بازوی آزمایش فقط یک ورودی در `crews.yaml` است.
