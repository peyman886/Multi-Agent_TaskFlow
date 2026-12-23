# نقشهٔ ماژول‌ها: هر فایل چه کار می‌کند و به چه کسی تکیه دارد

در صفحهٔ قبل لایه‌ها را دیدیم. حالا داخل هر لایه را نگاه می‌کنیم: تک‌تک فایل‌های هسته، کار هر کدام، و وابستگی‌هایشان. این صفحه را می‌شود مثل نقشهٔ شهر استفاده کرد. هر وقت در کد گم شدید، برگردید اینجا.

## نقشه

{{figure:modules}}

شکل ۴ — ماژول‌های هسته با importهای واقعی. موس را روی یک ماژول نگه دارید: خط‌های سبزآبی می‌گویند آن ماژول از چه چیزهایی استفاده می‌کند و خط‌های کهربایی می‌گویند چه کسانی از آن استفاده می‌کنند. توضیح کوتاه هر ماژول هم ظاهر می‌شود.

این شکل از روی کد ساخته شده، نه با دست: اسکریپت `scripts/docs_figures.py` همهٔ فایل‌ها را با ماژول استاندارد `ast` می‌خواند و importها را بیرون می‌کشد. اگر روزی ماژولی اضافه یا حذف شود، اسکریپت خطا می‌دهد تا شکل کهنه نماند.

<div class="box ex">

**چرا همهٔ خط‌ها از اول دیده نمی‌شوند؟** اگر `team` از `state` استفاده کند و `state` از `domain`، خط مستقیم `team → domain` چیز تازه‌ای نمی‌گوید، چون از راه `state` هم می‌شود به `domain` رسید. این خط‌های «میان‌بُر» پنهان شده‌اند تا شکل شلوغ نشود. اسم این کار در نظریهٔ گراف **کاهش ترایایی** (transitive reduction) است. با hover همهٔ خط‌ها، از جمله میان‌بُرها، دیده می‌شوند.

</div>

## پایه: واژه‌ها و قانون‌ها

این چهار فایل به هیچ فایل دیگری از پروژه وابسته نیستند. بقیهٔ کد روی آن‌ها ساخته شده است.

| ماژول | کارش | چیز اصلی داخلش |
|---|---|---|
| `domain.py` | **واژه‌نامهٔ مشترک تیم.** هر چیزی که بین عامل‌ها رد و بدل می‌شود یک «مدل» تایپ‌دار است | `IssueSpec`، `Localization`، `FileEdit`، `ApplyResult`، `TestReport`، `Review`، `Attempt`، `RunStatus` |
| `guardrails.py` | **قانون‌ها و ترمزها** | `Budget` (سقف توکن و دلار)، `CostLedger` (دفتر هزینهٔ کل)، `PathPolicy` (کجا را می‌شود خواند و نوشت)، `InjectionScanner` (فیلتر prompt injection)، `diff_policy_violations` |
| `settings.py` | **تنظیمات محیط**: مسیر پوشه‌ها، سقف‌های هزینه، آدرس‌ها؛ از `.env` خوانده می‌شود | `Settings`، `load_yaml` |
| `tracing.py` | **دفترچهٔ ثبت وقایع** | `RunRecorder` که هر رویداد (شروع گره، فراخوانی LLM، فراخوانی ابزار، guardrail) را به `trace.jsonl` اضافه می‌کند؛ اتصال به Phoenix |

<div class="box ex">

**یک نمونه از واژه‌نامه.** این بخشی از `IssueSpec` است. Triage باید خروجی‌اش را دقیقاً در همین شکل بدهد:

```python
class IssueSpec(BaseModel):
    title: str = Field(description="One-line title of the problem or feature.")
    kind: Literal["bug", "feature"]
    summary: str = Field(description="2-4 sentences: what is wrong / what is wanted, in your own words.")
    expected_behavior: list[str] = Field(default_factory=list, description="What should happen.")
    mentioned_files: list[str] = Field(default_factory=list, description="Repository paths named in the issue.")
    suspicious_instructions: list[str] = Field(default_factory=list, ...)
```

اگر LLM به‌جای `"bug"` بنویسد `"defect"`، یا فیلدی را جا بیندازد، خطا همان لحظه گرفته می‌شود، نه سه قدم بعد. `description`ها هم مستقیم به LLM نشان داده می‌شوند و راهنمای پر کردن فیلدها هستند. (`class` و `BaseModel` در صفحهٔ ۶ توضیح داده می‌شوند.)

</div>

<div class="box why">

**چرا یک واژه‌نامهٔ تایپ‌دار، و نه پیام‌های متنی آزاد بین عامل‌ها؟**

- **مرز امنیتی.** فقط Triage متن خام issue را می‌بیند. بقیه فقط `IssueSpec` را می‌بینند که فیلدهای مشخص دارد. یک دستور مخفی در issue باید از این «صافی» رد شود تا به Coder برسد.
- **context کوچک.** هر عامل فقط همان چند فیلدی را می‌گیرد که لازم دارد، نه کل گفتگوی قبلی. برای مدل محلی ۸ میلیارد پارامتری با پنجرهٔ ۱۶ هزار توکنی این حیاتی است.
- **خطای زودهنگام.** خروجی بد در همان قدم رد و دوباره درخواست می‌شود.
- **ساختار تخت.** توضیح بالای `domain.py` می‌گوید فیلدها عمداً تخت و ساده‌اند، چون مدل‌های کوچک ساختارهای تودرتو را بد پر می‌کنند.

</div>

## سرویس‌ها: یک کار، قطعی

| ماژول | کارش | چیز اصلی | تکیه دارد به |
|---|---|---|---|
| `llm.py` | از روی یک profile در YAML، یک مدل چت می‌سازد. همهٔ مدل‌ها، محلی یا ابری، از یک راه ساخته می‌شوند | `LLMProfile`، `ProfileCatalog`، `build_chat_model` | `settings` |
| `tools.py` | اتصال به سرورهای MCP و اجرای فهرست مجاز ابزارها برای هر نقش | `ToolHub`، `McpServerSpec`، `ROLE_TOOLS` | `tracing` |
| `workspace.py` | یک کپی یک‌بارمصرف از TaskFlow با یک commit پایه می‌سازد | `Workspace` | `guardrails` |
| `editing.py` | جواب Coder را به لیست تغییر تبدیل و روی فایل‌ها اعمال می‌کند؛ یا همه‌اش، یا هیچ | `parse_edit_blocks`، `PatchApplier` | `domain`، `guardrails` |
| `publishing.py` | branch و commit را از راه سرور MCP گیت می‌سازد و `pr.md` و `changes.patch` را می‌نویسد؛ در صورت درخواست PR واقعی باز می‌کند | `Publisher` | `tools`، `workspace`، `domain`، `tracing` |

<div class="box why">

**چرا همهٔ مدل‌ها از یک کارخانه (`build_chat_model`) ساخته می‌شوند؟** llama.cpp، Ollama، AvalAI و OpenRouter همه یک API «سازگار با OpenAI» دارند. پس با یک کلاس (`ChatOpenAI`) و فقط با عوض کردن `base_url` و `model` می‌شود با همه حرف زد. فرق‌های ریز هم در profile نوشته شده‌اند، مثلاً قیمت، یا اینکه موتور محلی سقف توکن را با چه اسمی می‌خواند. نتیجه: عامل‌ها نمی‌دانند و لازم هم نیست بدانند پشتشان چیست. در مهندسی نرم‌افزار به این **اصل باز-بسته** می‌گویند: سیستم برای افزودن (یک profile تازه) باز است و برای تغییر (کد عامل‌ها) بسته.

</div>

## عامل‌ها: حرف زدن با LLM

| ماژول | کارش | چیز اصلی |
|---|---|---|
| `agents/base.py` | **کلاس پدر همهٔ عامل‌ها.** همهٔ کارهای مشترک یک‌جا: چک بودجه، فراخوانی مدل، حساب توکن و هزینه، گرفتن خروجی ساختاریافته، و حلقهٔ ابزار | `LLMAgent` با متدهای `chat`، `structured` و `tool_loop`؛ `AgentRuntime` |
| `agents/team.py` | پنج نقش تیم. هر کدام فقط پرامپت خودش را می‌سازد و یکی از متدهای پدر را صدا می‌زند | `TriageAgent`، `LocalizerAgent`، `TestWriterAgent`، `CoderAgent`، `ReviewerAgent` |
| `agents/solo.py` | خط پایه: یک عامل با همهٔ ابزارها، به‌علاوهٔ `edit_file` و `finish` | `SoloAgent` |
| `prompts/*.md` | پرامپت سیستمی هر نقش، یک فایل markdown برای هر نقش | `triage.md`، `coder.md` و غیره |

## هماهنگی: چه کسی، کی

| ماژول | کارش | چیز اصلی |
|---|---|---|
| `orchestration/state.py` | **تختهٔ مشترک.** فهرست چیزهایی که گره‌های گراف می‌خوانند و می‌نویسند | `CrewState` |
| `orchestration/config.py` | تنظیم‌های هر نوع تیم، از `config/crews.yaml` | `CrewConfig`، `CrewCatalog` |
| `orchestration/team.py` | **قلب سیستم.** گراف LangGraph تیم: گره‌ها، یال‌های شرطی و حلقهٔ اصلاح | `TeamCrew`، `guarded` |
| `orchestration/solo.py` | گراف کوچک تک‌عامل: solo ← final_check ← publish ← finalize | `SoloCrew` |
| `orchestration/runner.py` | **سیم‌کشی یک اجرا.** workspace، سرورهای MCP، بودجه، مدل‌ها، عامل‌ها و گراف را می‌سازد، اجرا می‌کند و خروجی‌ها را می‌نویسد | `CrewRunner`، `RunRequest` |

## پشت مرز فرایند: سرور ابزارها

| ماژول | کارش | چیز اصلی |
|---|---|---|
| `mcp_server/server.py` | سرور MCP ما با هفت ابزار. هر ابزار `PathPolicy` را چک می‌کند، فیلتر injection را روی خروجی‌اش اجرا می‌کند و در audit log ثبت می‌شود | `TaskflowTools`، `create_server` |
| `sandbox.py` | pytest را در یک کانتینر Docker اجرا می‌کند: بدون شبکه (`--network=none`)، کد فقط‌خواندنی، حداکثر ۵۱۲ مگابایت RAM و یک CPU | `DockerSandbox` |
| `context/codegraph.py` | با `ast` همهٔ کد TaskFlow را می‌خواند و یک گراف می‌سازد: ماژول، کلاس، تابع، تست، و یال‌هایی مثل «صدا می‌زند» و «تست می‌کند» | `CodeGraph` |
| `context/retrieval.py` | از روی کلمه‌های issue، مرتبط‌ترین تکه‌های کد را با PageRank شخصی‌سازی‌شده پیدا می‌کند و در یک بلوک کوتاه (حدود ۱۸۰۰ توکن) می‌نویسد | `GraphRetriever` |

<div class="box ex">

**گراف کد در یک مثال.** issue شمارهٔ ۱ از `max_retries` و `TaskRunner` حرف می‌زند. این دو کلمه به گره‌های گراف نگاشت می‌شوند و «بذر» می‌شوند. PageRank از بذرها شروع می‌کند و در گراف پخش می‌شود. گره‌هایی که به بذرها نزدیک‌اند و زیاد به هم وصل‌اند امتیاز بالا می‌گیرند. نتیجه یک بلوک `<code_graph>` است. خروجی واقعی دستور `crew graph context max_retries TaskRunner` این‌طور شروع می‌شود:

```text
1. class taskflow.runner.TaskRunner
2. method taskflow.runner.TaskRunner.run
3. method taskflow.runner.TaskRunner._run_single_task
4. function taskflow.cli._handle_run
5. method taskflow.runner.TaskRunner._execute_with_retries
   sig: def _execute_with_retries(self, task: TaskSpec, upstream_outputs: Dict) -> TaskResult
   doc: Invoke a task handler with configured retry behavior.
   called by: runner.TaskRunner._run_single_task | calls: emit, TaskResult |
   tests: ..., test_runner_succeeds_first_attempt_with_retries_configured
```

باگ ISSUE-01 در ردیف ۵ است، کنار تستی که همین رفتار را می‌سنجد. جزئیات کامل الگوریتم در [صفحهٔ مرجع context](/docs/context/) است.

</div>

## کنار کار

این‌ها در شکل بالا نیستند، چون هستهٔ کار نیستند. هستهٔ کار را **استفاده** می‌کنند تا آزمایش و گزارش بسازند. در صفحهٔ ۵ با شکل خودشان می‌آیند.

| ماژول | کارش |
|---|---|
| `cli.py` | دستورهای `crew run`، `crew experiment`، `crew report`، `crew web-data`، `crew doctor` و غیره |
| `evaluation/experiment.py` | آزمایش: هر بازو روی هر issue، چند بار؛ اگر قطع شود از همان‌جا ادامه می‌دهد |
| `evaluation/oracle.py` | داور: سطح L1 تا L4 را با تست‌های مخفی تعیین می‌کند |
| `evaluation/report.py` | جمع‌بندی: نرخ حل، بازهٔ اطمینان، pass@k، هزینه |
| `webdata.py` | خروجی‌ها را برای همین داشبورد به JSON تبدیل می‌کند |
| `artefacts.py` | trace اجراها را برای تحویل در `traces/` کپی و مسیرهای محلی را پاک می‌کند |

<div class="box check">

**خودت امتحان کن.**

1. اگر بخواهید یک ابزار جدید به Localizer بدهید (مثلاً «فهرست کلاس‌ها»)، کدام دو فایل عوض می‌شوند؟ (اول `mcp_server/server.py` برای خود ابزار، بعد `ROLE_TOOLS` در `tools.py` برای مجاز کردنش برای نقش `localizer`.)
2. کدام ماژول تصمیم می‌گیرد بعد از یک تست قرمز چه اتفاقی بیفتد؟ (`orchestration/team.py`، در تابع `_after_test`.)
3. اگر Coder بنویسد که `.env` را تغییر دهد، کجا جلویش گرفته می‌شود؟ (`PatchApplier` در `editing.py` از `PathPolicy` در `guardrails.py` می‌پرسد. `.env` جزو مسیرهای قابل‌نوشتن نیست، پس آن بلوک رد می‌شود و هیچ فایلی تغییر نمی‌کند.)

</div>
