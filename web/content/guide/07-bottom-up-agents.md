# عامل‌ها و async (از پایین ۲): ارث‌بری و حلقهٔ ابزار

در صفحهٔ قبل `PatchApplier` را دیدیم که متن Coder را اعمال می‌کند. ولی آن متن از کجا آمد؟ از `CoderAgent`، که پلهٔ چهارم است. در این صفحه می‌بینیم یک «عامل» در کد چیست، چرا هر شش عامل از یک کلاس پدر ساخته شده‌اند، و وقتی یک عامل ابزاری صدا می‌زند دقیقاً چه اتفاقی می‌افتد.

## یک عامل در کد چیست؟

خیلی ساده‌تر از آن است که اسمش نشان می‌دهد. یک عامل در این پروژه یک شیء است با سه چیز:

1. یک **مدل چت** (`self.llm`) که با `build_chat_model` ساخته شده است،
2. یک **پرامپت سیستمی** که از `prompts/<role>.md` خوانده می‌شود،
3. یک متد **`run`** که ورودی‌های تایپ‌دار را به پیام تبدیل می‌کند، مدل را صدا می‌زند و خروجی تایپ‌دار برمی‌گرداند.

مثلاً کل `TriageAgent` این است:

```python
class TriageAgent(LLMAgent):
    """The only agent that ever reads the raw issue. It has no tools."""
    role = "triage"

    async def run(self, issue_text: str) -> IssueSpec:
        messages = [
            self.system,
            HumanMessage(f"<untrusted_issue>\n{issue_text}\n</untrusted_issue>\n\n"
                         "Produce the IssueSpec JSON for this issue."),
        ]
        return await self.structured(IssueSpec, messages, purpose="issue_spec")
```

چند خط بیشتر نیست، چون همهٔ کارهای سخت در کلاس پدر، `LLMAgent`، انجام می‌شود.

## ارث‌بری: یک پدر، شش فرزند

{{figure:agents}}

شکل ۱۱ — `LLMAgent` و فرزندانش. هر فرزند فقط `role` و `run` خودش را دارد. چیپ‌های زیر هر فرزند نشان می‌دهند از کدام متدهای پدر استفاده می‌کند.

<div class="box py">

**ارث‌بری (inheritance).** `class TriageAgent(LLMAgent)` یعنی «TriageAgent هر چیزی که LLMAgent دارد را دارد، به‌علاوهٔ چیزهایی که اینجا اضافه یا عوض می‌شود». پس روی یک `TriageAgent` می‌شود `self.chat(...)` و `self.structured(...)` را صدا زد، با اینکه این متدها در کلاس `TriageAgent` نوشته نشده‌اند.

```python
class Animal:
    sound = "..."
    def speak(self):
        return f"I say {self.sound}"

class Cat(Animal):
    sound = "meow"          # فقط همین عوض شد

Cat().speak()               # → "I say meow"   (speak از پدر آمد، sound از فرزند)
```

`LLMAgent` و `role` دقیقاً همین‌طورند: پدر `role = "agent"` دارد، هر فرزند `role` خودش را می‌گذارد، و ویژگی `system` در پدر با `load_prompt(self.role)` پرامپت درست را برای هر فرزند پیدا می‌کند.

</div>

```python
class LLMAgent:
    role: ClassVar[str] = "agent"

    def __init__(self, llm, profile, runtime):
        self.llm = llm               # مدل چت
        self.profile = profile       # قیمت و تنظیم‌های مدل
        self.rt = runtime            # بودجه، ثبت‌کننده و ToolHub مشترک

    @property
    def system(self):
        return SystemMessage(load_prompt(self.role))
```

<div class="box py">

**`ClassVar`** می‌گوید `role` مال **کلاس** است، نه هر شیء جداگانه. همهٔ `CoderAgent`ها `role = "coder"` دارند. این فقط یک type hint است و برای خواننده و ابزارهای بررسی کد نوشته شده.

</div>

<div class="box why">

**چرا ارث‌بری اینجا، در حالی که بقیهٔ پروژه تقریباً هیچ ارث‌بری ندارد؟** ارث‌بری وقتی درست است که رابطهٔ «**یک نوع از**» واقعی باشد: Coder **یک نوع** عامل LLM است. همهٔ عامل‌ها **دقیقاً** همان سازوکار را لازم دارند: قبل از هر فراخوانی بودجه چک شود، بعد از هر فراخوانی توکن و هزینه حساب و ثبت شود، و خروجی ساختاریافته با تلاش دوباره گرفته شود. اگر هر عامل این‌ها را خودش می‌نوشت، شش نسخهٔ کمی متفاوت داشتیم و یکی‌شان دیر یا زود بودجه را چک نمی‌کرد.

جاهای دیگر از **ترکیب** (composition) استفاده شده است: `PatchApplier` یک `PathPolicy` **دارد** و از آن ارث نمی‌برد، و `TeamCrew` پنج عامل **دارد** و از هیچ‌کدام ارث نمی‌برد. قاعدهٔ رایج طراحی شیءگرا همین است: «ترکیب را به ارث‌بری ترجیح بده، مگر رابطه واقعاً یک نوع از باشد».

</div>

## سه راه حرف زدن با LLM

`LLMAgent` سه متد اصلی دارد و هر فرزند یکی یا دو تا را استفاده می‌کند:

| متد | چه وقت | چه برمی‌گرداند | چه کسی استفاده می‌کند |
|---|---|---|---|
| `chat` | جواب متنی آزاد لازم است | یک پیام متنی | TestWriter (کد تست)، Coder (بلوک‌های SEARCH/REPLACE) |
| `structured` | جواب باید در یک قالب مشخص باشد | یک شیء Pydantic | Triage (`IssueSpec`)، Localizer (`Localization`)، Reviewer (`Review`) |
| `tool_loop` | مدل باید چند قدم کاوش کند | کل گفتگو | Localizer، Solo |

### `chat`: پایهٔ همه

```python
async def chat(self, messages, *, purpose, runnable=None):
    self.rt.budget.ensure_available()                     # ۱. بودجه هست؟ اگر نه، BudgetExceeded
    started = time.perf_counter()
    ai = await (runnable or self.llm).ainvoke(messages, config=self._config(purpose))   # ۲. فراخوانی
    self._account(ai, purpose, time.perf_counter() - started)   # ۳. حساب توکن، هزینه و ثبت در trace
    return ai
```

هر فراخوانی LLM در کل پروژه از این سه خط رد می‌شود. برای همین هیچ فراخوانی‌ای بدون چک بودجه یا بدون ثبت وجود ندارد.

<div class="box py">

**`async` و `await`.** فراخوانی یک LLM ممکن است ۳۰ ثانیه طول بکشد و در این مدت برنامهٔ ما فقط **منتظر** است. `async def` یعنی «این تابع ممکن است وسط کار منتظر بماند». `await` یعنی «اینجا منتظر می‌مانم؛ در این فاصله برنامه آزاد است کار دیگری بکند».

تشبیه: یک پیشخدمت سفارش را به آشپزخانه می‌دهد و **کنار اجاق نمی‌ایستد**. می‌رود سراغ میز بعدی، و وقتی غذا آماده شد برمی‌گردد.

```python
async def get_answer():
    reply = await llm.ainvoke(messages)    # منتظر می‌ماند، بدون اینکه کل برنامه را قفل کند
    return reply
```

قانون ساده‌اش: تابعی که `await` دارد باید `async def` باشد، و یک تابع `async` را باید با `await` صدا زد. برای همین `async` در کد «بالا می‌رود»: `chat` async است، پس `run` هر عامل async است، پس گره‌های گراف async هستند، و همین‌طور تا `CrewRunner.run`.

**چرا اینجا لازم است؟** همهٔ کارهای کند این پروژه «انتظار» هستند، نه «محاسبه»: انتظار برای LLM، برای سرور MCP، برای Docker. کتابخانه‌های LangGraph و MCP هم async طراحی شده‌اند. کلاینت MCP باید هم‌زمان با دو سرور صحبت کند و پیام‌هایشان را بخواند.

</div>

### `structured`: جواب در قالب

```python
async def structured(self, schema, messages, *, purpose):
    runnable = self.llm.with_structured_output(schema, method=self.profile.structured_output, include_raw=True)
    for attempt in range(2):                                   # حداکثر دو بار
        self.rt.budget.ensure_available()
        out = await runnable.ainvoke(convo, ...)
        parsed = out.get("parsed") or _parse_json_fallback(schema, out["raw"])
        if parsed is not None:
            return parsed                                      # یک شیء IssueSpec یا Review یا ...
        convo = [*messages, HumanMessage(
            f"Your previous answer was invalid: {error}\n"
            "Answer again with ONLY a JSON object matching this schema:\n" + json.dumps(schema.model_json_schema()))]
    raise AgentOutputError(...)
```

`with_structured_output` از LangChain به مدل می‌گوید جوابش باید JSONی با این schema باشد. موتورهایی مثل llama.cpp حتی می‌توانند تولید توکن را به همین گرامر محدود کنند. اگر باز هم جواب خراب بود:

1. یک تجزیهٔ دستی امتحان می‌شود (`_parse_json_fallback`). مدل‌های کوچک گاهی JSON را داخل متن یا داخل ```` ``` ```` می‌گذارند.
2. اگر آن هم نشد، **یک بار دیگر** با پیام خطا و schema کامل پرسیده می‌شود.
3. اگر باز نشد، `AgentOutputError` پرتاب می‌شود، و گره آن را به وضعیت `error` تبدیل می‌کند (صفحهٔ بعد).

`schema` در این متد خود **کلاس** است، مثل `IssueSpec`، نه یک شیء از آن. در پایتون کلاس‌ها هم مثل بقیهٔ چیزها می‌توانند به تابع داده شوند.

## حلقهٔ ابزار: وقتی عامل خودش کاوش می‌کند

Localizer نمی‌داند باگ کجاست. باید فایل بخواند، جست‌وجو کند، دوباره بخواند. به این الگو **ReAct** می‌گویند: فکر ← عمل (ابزار) ← مشاهده (نتیجه) ← فکر... . متد `tool_loop` این حلقه را با چند ترمز پیاده می‌کند:

```python
async def tool_loop(self, messages, tools, *, role, max_steps, ...):
    bound = self.llm.bind_tools(tools)        # به مدل بگو چه ابزارهایی داری
    convo = list(messages)
    for step in range(1, max_steps + 1):
        self._compact(convo, keep_recent)      # نتیجه‌های قدیمی را خلاصه کن
        ai = await self.chat(convo, purpose=f"tool_step_{step}", runnable=bound)
        convo.append(ai)
        if not ai.tool_calls:
            return convo                       # مدل ابزاری نخواست، پس کارش تمام است
        for call in ai.tool_calls:
            ...                                # ترمز تکرار؛ بعد اجرای ابزار از راه ToolHub
            result = await self.rt.hub.call(role, call["name"], call["args"])
            convo.append(ToolMessage(content=_clip(result), ...))
    self.rt.recorder.guardrail(role, "max_tool_steps", ...)   # قدم‌ها تمام شد
    return convo
```

حالا یک فراخوانی واحد، مثلاً `read_file`، را از اول تا آخر دنبال کنیم:

{{figure:toolcall}}

شکل ۱۲ — سفر یک فراخوانی ابزار. جعبه‌های قرمز چهار ترمز سر راه هستند. هر ترمزی بگیرد، به‌جای نتیجه یک پیام خطا به مدل برمی‌گردد، نه یک exception.

1. **LLM** تصمیم می‌گیرد `read_file("src/taskflow/runner.py")` را صدا بزند. این فقط یک درخواست در جوابش است؛ مدل خودش چیزی اجرا نمی‌کند.
2. **ترمز تکرار** (در عامل): اگر این دقیقاً سومین بار است که همین فراخوانی با همین آرگومان‌ها آمده، اجرا نمی‌شود و به مدل گفته می‌شود از نتیجهٔ قبلی استفاده کند.
3. **فهرست مجاز** (در ToolHub): آیا نقش `localizer` اجازهٔ `read_file` را دارد؟ `ROLE_TOOLS` این را می‌گوید.
4. ToolHub درخواست را از راه **stdio** به سرور MCP می‌فرستد.
5. **PathPolicy** (در سرور): مسیر مخفی است یا از workspace بیرون می‌زند؟
6. سرور فایل را می‌خواند. **InjectionScanner** خط‌های مشکوک را حذف می‌کند و به‌جایشان یک یادداشت `[crew-guard]` می‌گذارد.
7. سرور فراخوانی را در `mcp_audit.jsonl` ثبت می‌کند و متن را با شمارهٔ خط برمی‌گرداند.
8. ToolHub رویداد `tool_call` را در `trace.jsonl` می‌نویسد.
9. عامل نتیجه را حداکثر تا ۶۰۰۰ نویسه می‌بُرد و به‌عنوان `ToolMessage` به گفتگو اضافه می‌کند.
10. در قدم بعد، `_compact` فقط ۴ نتیجهٔ آخر را کامل نگه می‌دارد.

<div class="box why">

**چرا ترمزها در سه جای مختلف هستند؟** هر کدام جایی است که اطلاعات لازمش آنجاست:

- **عامل** تاریخچهٔ گفتگو را دارد، پس تکرار را تشخیص می‌دهد.
- **ToolHub** نقش را می‌داند، پس فهرست مجاز را چک می‌کند.
- **سرور** فایل‌ها را می‌بیند، پس مسیر و محتوا را چک می‌کند.

مهم‌ترین ترمزها (مسیر و محتوا) در **دورترین** نقطه از LLM هستند، پشت مرز فرایند. اگر عامل یا ToolHub باگ داشته باشند، آن ترمزها هنوز سر جایشان‌اند. به این ایده **دفاع در عمق** (defense in depth) می‌گویند.

</div>

<div class="box ex">

**Coder چرا ابزار ندارد؟** Coder همهٔ کد لازم را از قبل در پرامپتش می‌گیرد: محتوای فایل‌هایی که Localizer پیدا کرده (`render_sources`)، بلوک گراف، تست، بازخورد و حافظه. پس یک فراخوانی `chat` کافی است. نداشتن حلقهٔ ابزار هم ارزان‌تر است و هم امن‌تر: Coder نه می‌تواند چیزی اجرا کند و نه فایلی را بخواند که کسی به او نشان نداده است.

</div>

<div class="box check">

**خودت امتحان کن.**

1. اگر بخواهید یک نقش ششم بسازید (مثلاً «مستندنویس» که docstring اضافه کند)، حداقل چه چیزهایی لازم است؟ (یک کلاس `DocWriterAgent(LLMAgent)` با `role = "doc_writer"` و یک `run`، یک فایل `prompts/doc_writer.md`، و یک گره در گراف که آن را صدا بزند.)
2. چرا `run` در `TriageAgent` باید `async def` باشد؟ (چون داخلش `await self.structured(...)` است، و تابعی که `await` دارد باید async باشد.)
3. مدلی سه بار پشت سر هم `read_file` را روی همان فایل و همان خط‌ها صدا می‌زند. چه اتفاقی می‌افتد؟ (دو بار اول اجرا می‌شود. بار سوم اجرا نمی‌شود، یک رویداد guardrail ثبت می‌شود، و مدل پیامی می‌گیرد که از نتیجهٔ قبلی استفاده کند.)

</div>
