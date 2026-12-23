# سرهم‌بندی (از پایین ۳): از گره تا آزمایش

آجرها آماده‌اند: تابع، مدل داده، کلاس، عامل. در این صفحه چهار پلهٔ آخر را بالا می‌رویم و می‌بینیم این آجرها چطور به هم وصل می‌شوند:

- **پلهٔ ۵:** یک متد عادی چطور به یک **گره** امن تبدیل می‌شود (decorator).
- **پلهٔ ۶:** گره‌ها چطور به یک **گراف** وصل می‌شوند.
- **پلهٔ ۷:** چه کسی همهٔ شیءها را **می‌سازد** و به هم می‌دهد.
- **پلهٔ ۸:** همهٔ این‌ها چطور ۶۳ بار در یک **آزمایش** تکرار می‌شود.

## پلهٔ ۵: decorator، پوششی دور هر گره

هر گره در `TeamCrew` این شکل را دارد:

```python
@guarded("coder")
async def code(self, s: CrewState) -> dict:
    ...
    _, edits = await self.a.coder.run(s["spec"], loc, ...)
    return {"pending_edits": edits, "attempts": [*attempts, attempt]}
```

خطی که با `@` شروع می‌شود یک **decorator** است.

<div class="box py">

**decorator از صفر.** در پایتون یک تابع هم یک «مقدار» است: می‌شود آن را در متغیر گذاشت، به تابع دیگری داد، یا از تابعی برگرداند. decorator تابعی است که یک تابع می‌گیرد و یک تابع **جدید** برمی‌گرداند که دور قبلی پیچیده شده:

```python
def loud(fn):                      # یک تابع می‌گیرد
    def wrapper(*args):
        print("start", fn.__name__)
        result = fn(*args)         # تابع اصلی را صدا می‌زند
        print("end", fn.__name__)
        return result
    return wrapper                 # یک تابع جدید برمی‌گرداند

@loud                              # یعنی دقیقاً: greet = loud(greet)
def greet(name):
    return f"hi {name}"

greet("Sara")   # چاپ می‌کند: start greet ... end greet، و برمی‌گرداند "hi Sara"
```

`@guarded("coder")` یک پله پیچیده‌تر است: `guarded("coder")` **اول** یک decorator می‌سازد (که اسم عامل را به خاطر دارد)، و آن decorator روی `code` اعمال می‌شود. به تابعی که تابعی برمی‌گرداند که تابعی برمی‌گرداند «کارخانهٔ decorator» می‌گویند.

</div>

خود `guarded`:

```python
def guarded(agent):
    def decorator(fn):
        @functools.wraps(fn)                         # اسم و توضیح تابع اصلی را نگه دار
        async def wrapper(self, state):
            with self.rt.recorder.node(agent, fn.__name__):      # ۱. یک span در trace
                try:
                    return await fn(self, state)                 # ۲. خود گره
                except BudgetExceeded as exc:                    # ۳. بودجه تمام شد
                    self.rt.recorder.guardrail(agent, "budget", str(exc), "run stopped")
                    return {"status": RunStatus.BUDGET_EXCEEDED, "error": str(exc)}
                except AgentOutputError as exc:                  # ۴. LLM جواب معتبر نداد
                    self.rt.recorder.event("agent_output_error", agent, error=str(exc))
                    return {"status": RunStatus.ERROR, "error": str(exc)}
        return wrapper
    return decorator
```

<div class="box why">

**چرا decorator، و نه try/except داخل هر گره؟** این کارها به منطق هیچ گره‌ای ربط ندارند. «ثبت شروع و پایان» و «تبدیل خطای بودجه به وضعیت» برای همهٔ ۱۱ گره یکسان‌اند. به این‌ها **دغدغه‌های مقطعی** (cross-cutting concerns) می‌گویند. با decorator:

- منطق هر گره کوتاه و خوانا می‌ماند و فقط کار خودش را می‌کند.
- قانون در **یک** جا تعریف شده است. اگر روزی نوع خطای دیگری اضافه شود، یک جا عوض می‌شود.
- امکان ندارد گره‌ای «یادش برود» بودجه را مدیریت کند.

دقت کنید decorator خطا را **به داده تبدیل می‌کند**: `{"status": "budget_exceeded"}`. حالا یال‌های شرطی گراف (`_ok_or_finalize` و بقیه) این status را می‌بینند و مستقیم به `finalize` می‌روند. یعنی تمام شدن بودجه یک «خروج منظم» است، نه یک crash.

</div>

<div class="box py">

**`with` و context manager.** `with self.rt.recorder.node(...)` یعنی: «قبل از این بلوک کاری انجام بده و بعدش، **حتی اگر خطا رخ داد**، کار دیگری». مثال آشنا:

```python
with open("notes.txt") as f:
    text = f.read()
# اینجا فایل حتماً بسته شده، حتی اگر read خطا داده باشد
```

`recorder.node` قبل از گره رویداد `node_start` و بعدش `node_end` با مدت زمان و وضعیت را ثبت می‌کند. خط زمانی هر اجرا در داشبورد از همین جفت‌ها ساخته می‌شود.

</div>

## پلهٔ ۶: گره‌ها در یک گراف

در صفحهٔ ۴ متد `build` را دیدیم. حالا دو ریزه‌کاری پایتونی‌اش را باز می‌کنیم:

```python
for name in ("triage", "localize", ..., "finalize"):
    g.add_node(name, getattr(self, name))
```

<div class="box py">

**`getattr(self, name)`** یعنی «ویژگی‌ای از این شیء که اسمش در متغیر `name` است». پس `getattr(self, "code")` همان `self.code` است. نتیجه یک **متد متصل** (bound method) است: تابعی که `self` را به خاطر دارد. وقتی LangGraph بعداً آن را با `state` صدا می‌زند، گره به `self.a.coder`، `self.applier` و بقیه دسترسی دارد. پس اسم هر گره در گراف دقیقاً اسم متد آن در کلاس است.

</div>

```python
@staticmethod
def _ok_or_finalize(nxt):
    return lambda s: "finalize" if s.get("status") else nxt
```

<div class="box py">

**`lambda`** یک تابع یک‌خطی بی‌اسم است. `lambda s: ...` یعنی «تابعی که `s` می‌گیرد و این را برمی‌گرداند». `_ok_or_finalize("localize")` یک تابع مسیریابی **می‌سازد** که «اگر status پر شده برو finalize، وگرنه برو localize». این کار جلوی سه بار نوشتن یک تابع تقریباً یکسان را گرفته است (برای triage، write_test و code).

</div>

## پلهٔ ۷: چه کسی چه کسی را می‌سازد؟

تا اینجا هر کلاس چیزهایی را **لازم داشت** (`TeamCrew` عامل‌ها و workspace را، عامل‌ها مدل و runtime را)، ولی هیچ‌کدام آن‌ها را **نمی‌ساخت**. سازنده یک جاست: `CrewRunner`.

{{figure:objects}}

شکل ۱۳ — شیءهای یک اجرا. `CrewRunner` یک بار ساخته می‌شود. در هر اجرا پنج سرویس را می‌سازد، سه تایشان را در یک `AgentRuntime` می‌گذارد، و عامل‌ها و `TeamCrew` را با آن‌ها می‌سازد. خط‌چین یعنی «همان شیء به دیگری هم داده می‌شود»؛ همهٔ عامل‌ها **یک** بودجه و **یک** ToolHub مشترک دارند.

متد `CrewRunner.run` را قدم به قدم بخوانیم (ساده‌شده):

```python
async def run(self, req):
    cfg = self.crews.get(req.crew)                                    # ۱. تنظیم تیم از YAML
    ws = Workspace.create(self.settings.target_repo, run_dir / "workspace")   # ۲. کپی تازهٔ TaskFlow
    recorder = RunRecorder(run_dir / "trace.jsonl", run_id)           # ۳. دفترچهٔ ثبت
    budget = Budget(max_tokens, max_usd, self.ledger)                 # ۴. بودجهٔ همین اجرا
    role_profiles = {r: self.profiles.get(cfg.profile_for(r, default)) for r in roles}   # ۵. مدل هر نقش
    specs = [McpServerSpec.taskflow_tools(ws.root, ...), McpServerSpec.git(ws.root)]

    async with ToolHub(specs, recorder) as hub:                       # ۶. سرورهای MCP بالا می‌آیند
        runtime = AgentRuntime(recorder, budget, hub, run_id)         # ۷. جعبه‌ابزار مشترک
        publisher = Publisher(hub, ws, recorder, run_dir, ...)
        graph = self._build_graph(cfg, role_profiles, runtime, ws, publisher, req)   # ۸. عامل‌ها و گراف
        app = graph.compile(checkpointer=InMemorySaver())
        final = await app.ainvoke({"issue_text": ...}, config=...)    # ۹. اجرا
    # ۱۰. اینجا سرورهای MCP حتماً بسته شده‌اند
    (run_dir / "result.json").write_text(...)                         # ۱۱. خروجی‌ها
```

و ساختن عامل‌ها در `_build_graph`:

```python
agents = TeamAgents(
    triage=TriageAgent(*llm("triage"), rt),
    localizer=LocalizerAgent(*llm("localizer"), rt),
    test_writer=TestWriterAgent(*llm("test_writer"), rt),
    coder=CoderAgent(*llm("coder"), rt),
    reviewer=ReviewerAgent(*llm("reviewer"), rt),
)
return TeamCrew(cfg, agents, rt, ws, publisher, ...).build()
```

<div class="box py">

**چند ابزار پایتون در همین چند خط:**

- **`async with`**: همان `with` است، برای چیزهایی که باز و بسته کردنشان «انتظار» دارد. `ToolHub` دو متد ویژه دارد: `__aenter__` سرورها را اجرا می‌کند و فهرست ابزارهایشان را می‌گیرد، و `__aexit__` آن‌ها را می‌بندد. حتی اگر اجرا وسط کار crash کند، هیچ فرایند MCP یتیمی باقی نمی‌ماند.
- **`@classmethod`**: `Workspace.create(...)`، `ProfileCatalog.from_yaml(...)` و `CrewCatalog.from_yaml(...)` «سازنده‌های جایگزین» هستند. به‌جای `Workspace(root)` که فقط یک مسیر نگه می‌دارد، `Workspace.create` پوشه را کپی و git را راه‌اندازی می‌کند و بعد شیء را برمی‌گرداند. اسم متد می‌گوید شیء از کجا ساخته می‌شود.
- **`*llm("coder")`**: تابع `llm` یک جفت `(مدل، profile)` برمی‌گرداند. `*` آن جفت را باز می‌کند و دو آرگومان جدا به `CoderAgent` می‌دهد. `llm` مدل هر profile را فقط یک بار می‌سازد و برای نقش‌های هم‌مدل دوباره استفاده می‌کند.
- **`TeamAgents`**: یک dataclass ساده است که پنج عامل را با اسم کنار هم نگه می‌دارد، تا `TeamCrew` به‌جای پنج پارامتر یکی بگیرد و بنویسد `self.a.coder`.

</div>

<div class="box why">

**چرا `TeamCrew` عامل‌هایش را خودش نمی‌سازد؟** این الگو اسم دارد: **تزریق وابستگی** (dependency injection). یعنی هر کلاس آنچه لازم دارد را **از بیرون می‌گیرد** و خودش نمی‌سازد. فایده‌هایش در همین پروژه دیده می‌شوند:

- **تیم ترکیبی رایگان شد.** چون `CrewRunner` تصمیم می‌گیرد هر عامل با چه مدلی ساخته شود، تیم hybrid (دو نقش محلی، سه نقش ابری) بدون یک خط تغییر در `TeamCrew` یا عامل‌ها ساخته شد. فقط YAML عوض شد.
- **تست بدون LLM.** در `tests/test_agents.py` به‌جای مدل واقعی یک مدل جعلی با جواب‌های از پیش نوشته‌شده داده می‌شود. کلاس فرقی نمی‌فهمد.
- **یک بودجه برای همه.** همهٔ عامل‌ها **همان** شیء `Budget` را می‌گیرند، پس جمع هزینهٔ همه با هم کنترل می‌شود. اگر هر عامل بودجهٔ خودش را می‌ساخت، سقف ۰٫۵ دلار پنج برابر می‌شد.
- **یک جای سیم‌کشی.** برای فهمیدن اینکه یک اجرا از چه قطعه‌هایی ساخته شده، فقط یک متد را می‌خوانید.

**چرا خطاها در `run` گرفته می‌شوند و اجرا را نمی‌کشند؟** کد می‌گوید: «a crashed run is still a data point». در یک آزمایش ۶۳ اجرایی، یک crash نباید ۶۲ اجرای دیگر را خراب کند. خطا ثبت می‌شود، آخرین حالت گراف ذخیره می‌شود، `result.json` با وضعیت `error` نوشته می‌شود، و آزمایش ادامه پیدا می‌کند. همین داده‌ها بعداً به تصمیم‌هایی مثل D17 و D21 رسیدند.

</div>

## پلهٔ ۸: آزمایش

بالاترین پله تقریباً ساده‌ترین است. `ExperimentRunner` یک `CrewRunner` و یک `Oracle` می‌گیرد (باز هم تزریق وابستگی) و یک حلقه می‌چرخاند:

```python
def plan(self):
    """Interleave (rep → issue → arm) so drift (GPU heat, API load) does not hit one arm only."""
    return [(rep, issue, arm)
            for rep in range(1, self.repetitions + 1)
            for issue in self.issues
            for arm in self.arms]

async def run(self, exp):
    for rep, issue, arm in exp.plan():
        rdir = self.run_dir(exp, arm, issue, rep)
        if (rdir / "eval.json").exists():
            continue                                  # قبلاً انجام شده (ادامه‌پذیری)
        result = await self.runner.run(RunRequest(issue_id=issue, crew=arm.crew, profile=arm.profile, ...))
        ev = self.oracle.evaluate(rdir)               # نمره، بلافاصله
```

<div class="box py">

**list comprehension با سه `for`.** `[(rep, issue, arm) for rep in ... for issue in ... for arm in ...]` همان سه حلقهٔ تو در تو است که نتیجه را در یک لیست جمع می‌کند. ترتیب `for`ها ترتیب درهم کردن را تعیین می‌کند: بیرونی‌ترین (`rep`) آهسته‌تر از همه عوض می‌شود. پس اول همهٔ issueها و بازوها برای تکرار ۱ اجرا می‌شوند.

</div>

## کل مسیر، یک بار دیگر

حالا می‌توانید شکل ۱۰ را از پایین به بالا بخوانید و هر پله را بشناسید:

| پله | چیست | مفهوم پایتون | کجا |
|---|---|---|---|
| ۱ | `parse_edit_blocks` | تابع خالص، حلقه، regex | `editing.py` |
| ۲ | `FileEdit` | کلاس، Pydantic، type hint | `domain.py` |
| ۳ | `PatchApplier` | `__init__`، `self`، کپسوله‌سازی، اعمال اتمی | `editing.py` |
| ۴ | `CoderAgent(LLMAgent)` | ارث‌بری، `async`/`await`، property | `agents/` |
| ۵ | `@guarded("coder") code()` | decorator، `with` | `orchestration/team.py` |
| ۶ | `TeamCrew.build()` | `getattr`، متد متصل، `lambda` | `orchestration/team.py` |
| ۷ | `CrewRunner.run()` | `async with`، `classmethod`، تزریق وابستگی | `orchestration/runner.py` |
| ۸ | `ExperimentRunner` | list comprehension، ادامه‌پذیری | `evaluation/experiment.py` |

<div class="box check">

**خودت امتحان کن.**

1. اگر `@guarded` را از روی `code` بردارید و وسط Coder بودجه تمام شود، چه اتفاقی می‌افتد؟ (`BudgetExceeded` از گره بیرون می‌زند، LangGraph متوقف می‌شود، و `CrewRunner.run` آن را به‌عنوان یک crash با وضعیت `error` ثبت می‌کند، به‌جای `budget_exceeded` و یک رویداد guardrail مرتب.)
2. چرا `async with ToolHub(...)` و نه `hub = ToolHub(...)` و بعد شروع کار؟ (تا سرورهای MCP **همیشه** بسته شوند، حتی اگر اجرا crash کند. وگرنه بعد از چند اجرای ناموفق، ده‌ها فرایند پایتون رها شده داریم.)
3. اگر بخواهید یک آزمایش با یک مدل جدید روی همان ۷ issue اجرا کنید، به کدام کلاس‌ها دست می‌زنید؟ (هیچ‌کدام. یک profile در `config/llm_profiles.yaml` و یک فایل آزمایش در `config/experiments/` اضافه می‌کنید، بعد `crew experiment <name>`.)

</div>
