# طراحی Crew رفع باگ برای HW3: معماری، استک و استراتژی Badge (به‌روز تا دسامبر ۲۰۲۶)

**پاسخ کوتاه:** با LangGraph بمانید، ولی به‌جای ReAct آزاد یا Supervisor مبتنی بر LLM از یک **pipeline قطعی با حلقه‌ی rework محدود** استفاده کنید (Sanitizer → Localizer → Patcher → Tester → Reviewer). مدل محلی را **Qwen3.5-9B Q4_K_M روی llama.cpp** (نه vLLM) سرو کنید و مدل API را از طریق AvalAI با یک `LLM_PROFILE` عوض کنید. با همین یک معماری، پنج Badge دسته‌ی ۱ (Toolsmith، Cartographer، Self-Correction، Little Scientist، Injection Survivor) و چند Badge پشتیبان واقعاً در trace قابل اثبات می‌شوند.

## TL;DR
- **Framework و معماری:** LangGraph 1.2.24 + یک گراف ثابت با حلقه‌ی rework محدود و یک «Quarantined LLM» برای متن issue. شواهد ۲۰۲۶ نشان می‌دهد Multi-agent آزاد روی SWE-bench معمولاً کمکی نمی‌کند (۲٪ تا ۱۵٪ افت).\[1\] پس «تیم» را به‌صورت نقش‌های باریک با orchestrator قطعی بسازید، نه گفت‌وگوی آزاد بین agentها.
- **مدل‌ها:** Qwen3.5-9B (Q4_K_M، KV با q8_0، context بین 16K و 32K) روی llama.cpp با `--jinja`، و Qwen3.5-4B به‌عنوان گزینه‌ی سریع. vLLM و SGLang روی Turing شکننده‌اند. در Ollama چند باگ باز در parser ابزار Qwen3.5 گزارش شده است. در حالت API از AvalAI (OpenAI-compatible روی `https://api.avalai.ir/v1`) با یک مدل ارزان مثل DeepSeek V4.1 Flash یا GPT-5.6 Luna استفاده کنید. AvalAI سقف خرج ماهانه ندارد، پس سقف سخت را با موجودی پیش‌پرداخت و یک BudgetGuard در کد بسازید.\[2\]
- **Badgeها:** یک آزمایش واحد (۳ پیکربندی × ۳ issue × ۳ تکرار) همزمان Little Scientist، Local Hero، Cartographer، Self-Correction، Injection Survivor و Guardrails را پوشش می‌دهد. سرور FastMCP اختصاصی (Toolsmith) و سرورهای رسمی git/filesystem (Plug & Play) هم در همه‌ی اجراها در Phoenix span دارند.

---

## ۱. خلاصه‌ی اجرایی

معیار اصلی نمره «تحلیل‌پذیری» است، نه نرخ موفقیت. پس معماری باید هر تصمیم را به یک span قابل‌خواندن تبدیل کند. LangGraph دقیقاً همین را می‌دهد: هر node یک span در Phoenix است، rework یک یال شرطی قابل‌شمارش است و `interrupt()` برای تأیید انسانی وجود دارد. نسخه‌ی فعلی langgraph 1.2.24 است (۲۰ نوامبر ۲۰۲۶). نسخه‌ی 1.2.0 node timeout و error handler اضافه کرد و 1.2.12 قابلیت `interrupt(value, response_schema=...)` را آورد (منبع: https://pypi.org/project/langgraph/ و https://www.developersdigest.tech/blog/langchain-langgraph-whats-new-2026).

سه تصمیم کلیدی:

1. **pipeline قطعی به‌جای Supervisor مبتنی بر LLM.** در مطالعه‌ی کنترل‌شده‌ی Kim و همکاران (v3)، همه‌ی معماری‌های multi-agent روی SWE-bench Verified بین ۲.۱٪ و ۱۴.۹٪ افت داشتند (منبع: https://www.ajayk.sh/blog/multi-agent-systems-when-they-help-2026/). \[3\] در یک آزمایش مستقل با مدل 8B و LangGraph، حالت چهار-agent نرخ حل را تغییر نداد (۲۸.۵۷٪ در هر دو حالت) ولی در cache سرد ۴.۵ برابر گران‌تر بود (منبع: https://github.com/rkg209/Multi-Agent-SWE). \[4\] برای مدل کوچک، نقش‌های باریک با ابزار کم و orchestrator کد-محور امن‌ترین انتخاب است.
2. **llama.cpp برای مدل محلی.** روی RTX 2080، vLLM چند بار پشتیبانی Turing را شکسته است: حذف FlashInfer برای SM کمتر از 8.0 در v0.24.0 و حذف kernelهای SM75 از wheel رسمی در سپتامبر ۲۰۲۶ (منبع: https://github.com/vllm-project/vllm/pull/55380). \[5\] در مقابل، Qwen3.5-9B روی llama.cpp با `--jinja` روی کارت Turing تست ابزار را پاس کرده است (منبع: https://github.com/sybil-solutions/local-ai-registry/pull/364). \[6\]
3. **دفاع معماری در برابر prompt injection.** متن issue فقط به یک LLM بدون ابزار داده می‌شود که خروجی ساختاریافته (Pydantic) تولید می‌کند. این الگوی Dual LLM است که Simon Willison در ۲۰۲۳ مطرح کرد و در آن Quarantined LLM هیچ قابلیت tool calling ندارد. CaMeL پیاده‌سازی همین الگوست و control flow را از دادهٔ نامطمئن جدا می‌کند (منبع: https://arxiv.org/pdf/2503.18813). در کنارش allowlist ابزار و مسیر در سطح هر node هم وجود دارد.

---

## ۲. معماری پیشنهادی نهایی

```mermaid
flowchart TD
    I[Issue markdown<br/>UNTRUSTED] --> S[Sanitizer<br/>Quarantined LLM<br/>no tools]
    S -->|IssueSpec JSON<br/>schema-validated| L[Localizer<br/>graph_query + search_code]
    G[(Code Graph<br/>ast + NetworkX)] <-->|graph_query / write_memory| L
    L -->|ranked files/functions<br/>+ subgraph context| P[Patcher<br/>SEARCH/REPLACE blocks]
    P --> A[Patch Applier<br/>deterministic, AST check]
    A -->|syntax error| P
    A --> T[Tester<br/>run_tests via MCP -> Docker sandbox]
    T -->|fail & attempts < N| R[Failure Analyzer<br/>pytest summary]
    R --> P
    T -->|pass| V[Reviewer<br/>diff scope + policy check]
    V -->|reject| P
    V --> H{{HITL interrupt<br/>before PR}}
    H --> PR[git branch + commit + gh pr create]
    B[BudgetGuard<br/>tokens/cost/steps] -.-> L & P & T & V
    M1[[FastMCP: taskflow-tools]] -.-> L & T
    M2[[mcp-server-git / server-filesystem]] -.-> L & PR
    X[(Phoenix OTel traces)] -.-> D[Next.js dashboard]
```

**توضیح نقش‌ها و دلیل هر کدام:**

| Node | نوع | ورودی | ابزارها (allowlist) | دلیل |
|---|---|---|---|---|
| Sanitizer | LLM، بدون ابزار | متن خام issue | هیچ | الگوی Quarantined LLM؛ متن نامطمئن هرگز به LLM ابزاردار نمی‌رسد |
| Localizer | LLM + ابزار | IssueSpec | `graph_query`، `search_code`، `read_file` (فقط خواندنی) | محل استفاده‌ی Cartographer؛ الهام از LocAgent |
| Patcher | LLM، بدون ابزار | زیرگراف و کد توابع هدف | هیچ (خروجی متنی SEARCH/REPLACE) | کد داخل JSON آرگومان ابزار برای مدل‌ها مضر است |
| Patch Applier | کد قطعی | بلوک‌ها | — | تطابق یکتا، `ast.parse` و ثبت سطح ۲ |
| Tester | کد + MCP | — | `run_tests` (در Docker) | Self-Correction و Containment |
| Failure Analyzer | LLM | خلاصه‌ی pytest (بریده‌شده) | هیچ | ورودی rework |
| Reviewer | کد + LLM سبک | diff | — | بررسی محدوده‌ی تغییر و مسیرهای ممنوع |

این ساختار به‌عنوان Team Player قابل دفاع است: توپولوژی «pipeline با orchestrator قطعی و context ایزوله برای هر نقش». حافظه‌ی مشترک فقط از راه state تایپ‌شده‌ی LangGraph و گراف کد منتقل می‌شود، نه تاریخچه‌ی گفت‌وگو.

**داشبورد Next.js:** آن را نازک نگه دارید. فقط `runs/*.json` و traceهای export‌شده را نمایش دهد و برای جزئیات به Phoenix (`localhost:6006`) لینک بدهد. پیاده‌سازی دوباره‌ی viewer برای trace همان over-engineering است که خودتان می‌خواهید از آن دوری کنید.

---

## ۳. استک نهایی با نسخه‌های pin‌شده

| لایه | انتخاب | نسخه | منبع و یادداشت |
|---|---|---|---|
| Python | CPython | 3.12.x | FastMCP به Python ≥3.10 نیاز دارد (https://baeseokjae.github.io/posts/fastmcp-3-python-mcp-server-guide-2026/) \[7\] |
| Framework | langgraph | 1.2.24 | https://pypi.org/project/langgraph/ |
| MCP client | langchain-mcp-adapters | 0.3.2 | https://pypi.org/project/langchain-mcp-adapters/ — **تعارض:** LangChain 1.4.0 ماژول داخلی `langchain.mcp` را (beta) آورده و یک منبع ثانویه می‌گوید پکیج مستقل در حال جمع‌شدن است (https://iotdigitaltwinplm.com/langchain-mcp-adapters-vs-native-langchain-mcp-2026/). \[8\] برای پایداری 0.3.2 را pin کنید و مهاجرت را در Field Notes ذکر کنید. |
| MCP server اختصاصی | fastmcp | 3.4.11 | https://pypi.org/project/fastmcp/3.4.11/ ؛ نسخه‌ی 3.0 پشتیبانی OpenTelemetry آورد (https://apigene.ai/blog/fastmcp) \[9\]\[10\] |
| MCP آماده | mcp-server-git / @modelcontextprotocol/server-filesystem | 2026.11.27 / 2.4.1 | نسخه‌های قبلی آسیب‌پذیری داشتند: `.git/config` مخزن می‌توانست از طریق Git LFS برنامه اجرا کند و filesystem روی Windows هم اصلاحیه گرفت (https://github.com/modelcontextprotocol/servers/releases/tag/v2.6.0) \[11\] |
| Serving محلی | llama.cpp (llama-server) | v1.1.0 (۲۶ نوامبر ۲۰۲۶) | از v1.0 به بعد، اگر tools روی آدرس شبکه فعال باشد، بدون API key اجرا نمی‌شود (https://enjoy.dev/blog/llama-cpp-1-0/) \[12\] |
| Serving جایگزین | Ollama | 0.40.19 | RTX 2080 در لیست پشتیبانی compute capability 7.5 هست (https://docs.ollama.com/gpu) \[13\] |
| مدل محلی اصلی | Qwen3.5-9B GGUF Q4_K_M (ترجیحاً نسخه‌ی MTP از unsloth) | — | https://github.com/riccardogiorato/local-ai-RTX-2080 \[14\] |
| مدل محلی سریع | Qwen3.5-4B Q4_K_M | — | همان منبع |
| مدل API (اجرای اصلی) | DeepSeek V4.1 Flash یا GPT-5.6 Luna از AvalAI | ID دقیق را از `/v1/models` بگیرید | https://docs.avalai.ir/en/api-reference/models \[15\] |
| مدل API (سقف کیفیت) | claude-sonnet-5 از AvalAI | — | در نمونه‌کدهای AvalAI استفاده شده است (https://docs.avalai.ir/en/examples/processing_pdfs_in_chat_completion_api) \[16\] |
| Tracing | arize-phoenix-otel + openinference-instrumentation-langchain | ≥0.16.1 / 0.1.58 | عدد 0.1.58 از یک mirror است و قبل از pin با `pip index versions` چک کنید (https://markaicode.com/integrate/arize-phoenix-with-langchain/) \[17\] |
| Graph | networkx + ast (stdlib) | آخرین نسخه، قفل‌شده با `uv lock` | starter فایل `examples/03_code_graph.py` را دارد |
| Container | Docker Engine | 29.10.1 | از گزارش subagent (Wikipedia)\[18\] |
| Frontend | Next.js | نسخه‌ی روز `create-next-app` را با `package-lock.json` قفل کنید | نسخه‌ی دقیق در این تحقیق بررسی نشد |

**چرا LangGraph و نه بقیه؟** (معیارهای شما)

| معیار | LangGraph | OpenAI Agents SDK / PydanticAI / smolagents | Claude Agent SDK | CrewAI / Google ADK |
|---|---|---|---|---|
| OpenAI-compatible (llama.cpp و AvalAI) | بله، با `ChatOpenAI(base_url=...)` | بله | به مدل‌های Anthropic و runtime خودش وابسته است | بله |
| MCP | langchain-mcp-adapters / `langchain.mcp` | پشتیبانی داخلی | داخلی | دارد |
| rework loop و HITL | یال شرطی + `interrupt()` بومی | باید دستی ساخته شود | محدود | انتزاع سطح‌بالا که کنترل حلقه را پنهان می‌کند |
| Tracing در Phoenix | instrumentor رسمی؛ هر node یک span | OpenInference برای OpenAI Agents SDK و PydanticAI هم هست | OpenInference دارد | دارد |
| رفتار با مدل کوچک | خوب، چون می‌شود LLM را فقط در nodeهای باریک به کار برد | حلقه‌ی agent-محور دارند و برای مدل کوچک پرریسک‌ترند | — | prompt سنگین نقش‌محور |

پشتیبانی OpenInference از OpenAI Agents SDK، Claude Agent SDK، LangGraph، CrewAI و Pydantic AI در منبع زیر آمده است: https://www.reactify-solutions.com/articles/agent-evaluation-observability-2026. \[19\] بقیه‌ی ستون‌های این جدول بر پایه‌ی مستندات عمومی است و جست‌وجوی مقایسه‌ای مستقلی برایش در این تحقیق انجام نشد. نتیجه این است که مزیت قاطع LangGraph «کنترل صریح گراف» است و تجربه‌ی قبلی شما هم ریسک را کم می‌کند.

---

## ۴. پیکربندی دوحالته Local/API

یک `LLMProvider` (Strategy pattern) با دو پیاده‌سازی بسازید. هر دو در عمل `ChatOpenAI` با `base_url` متفاوت‌اند، پس کد agentها هیچ شاخه‌ی if/else ندارد (رعایت Open/Closed).

**`.env` (هرگز commit نشود؛ `.env` در `.gitignore`):**
```env
LLM_PROFILE=local            # local | api
# --- local (llama.cpp) ---
LOCAL_BASE_URL=http://localhost:8080/v1
LOCAL_API_KEY=change-me      # llama-server v1.x on 0.0.0.0 requires a key
LOCAL_MODEL=qwen3.5-9b-q4_k_m
# --- api (AvalAI) ---
AVALAI_BASE_URL=https://api.avalai.ir/v1
AVALAI_API_KEY=sk-...
API_MODEL=deepseek-v4.1-flash  # verify id via /v1/models
# --- guardrails ---
MAX_USD_PER_RUN=0.50
MAX_USD_TOTAL=15
MAX_TOKENS_PER_RUN=250000
MAX_GRAPH_STEPS=40
MAX_REWORK=3
# --- tracing ---
PHOENIX_COLLECTOR_ENDPOINT=http://localhost:6006
```

**`config/profiles.yaml`:**
```yaml
local:
  base_url: ${LOCAL_BASE_URL}
  model: ${LOCAL_MODEL}
  temperature: 0.2
  seed: 1234
  max_tokens: 2048
  context_window: 32768
  pricing: {input_per_m: 0.0, output_per_m: 0.0}
api:
  base_url: ${AVALAI_BASE_URL}
  model: ${API_MODEL}
  temperature: 0.2
  max_tokens: 4096
  context_window: 128000
  pricing: {input_per_m: 0.30, output_per_m: 1.20}  # update from AvalAI /v1/models
```

**دستور سرو محلی (WSL2 یا Docker):**
```bash
llama-server -m Qwen3.5-9B-Q4_K_M.gguf --jinja -c 32768 -ngl 99 \
  -fa auto --cache-type-k q8_0 --cache-type-v q8_0 \
  --host 0.0.0.0 --port 8080 --api-key "$LOCAL_API_KEY"
```

**جزئیات AvalAI:** OpenAI SDK با `base_url="https://api.avalai.ir/v1"` کار می‌کند و Chat Completions با `tools` و `strict: True` در مستندات best practices آمده است (منبع: https://docs.avalai.ir/en/guides/best-practices). \[20\] برای پشتیبانی streaming، صفحه‌ی Libraries نمونه‌ی timeout برای درخواست‌های طولانی دارد و صفحه‌ی Audio هم streaming response نشان می‌دهد.\[21\]\[22\] ولی صفحه‌ای مخصوص streaming چت با tool call در این تحقیق دیده نشد، پس قبل از اتکا یک تست ساده بزنید. Models API قیمت و rate limit هر مدل را برمی‌گرداند و از فرمت‌های OpenAI و Anthropic هر دو پشتیبانی می‌کند (منبع: https://docs.avalai.ir/en/api-reference/models). \[15\] پس جدول pricing را از همین endpoint پر کنید، نه از قیمت‌های اعلامی provider اصلی.

**سقف خرج:** مستندات AvalAI صریحاً می‌گوید «No monthly spending caps — you can use your full credit balance». اعتبار ثبت‌نام ۲۵٬۰۰۰ تومان است و بعد از تأیید شماره به ۲۰۰٬۰۰۰ تومان می‌رسد (منبع: https://docs.avalai.ir/en/guides/rate-limits). \[2\] یعنی سقف سخت سمت provider وجود ندارد و باید:
1. فقط به اندازه‌ی سقف شارژ کنید (موجودی پیش‌پرداخت همان hard cap است).
2. یک `BudgetGuard` (callback در LangChain) داشته باشید که بعد از هر فراخوانی هزینه را از usage حساب کند. اگر از `MAX_USD_PER_RUN` یا `MAX_USD_TOTAL` بگذرد، `BudgetExceeded` پرتاب شود و در trace یک span با `guardrail.triggered=true` ثبت شود. این همان شاهد Badge «Guardrails» است.

**هزینه‌ی تقریبی ۷ issue × ۳ تکرار (۲۱ اجرا):** فرض من حدود ۱۵۰ هزار توکن ورودی و ۱۵ هزار توکن خروجی در هر اجرا است، یعنی بزرگ‌تر از میانگین ۴۸٬۴۰۰ توکنی که برای یک trajectory تک-agent روی SWE-bench گزارش شده (منبع: https://www.augmentcode.com/guides/single-agent-vs-multi-agent-ai)، به‌خاطر rework.\[23\] جمعاً حدود 3.15M ورودی و 0.32M خروجی:

| مدل (قیمت هر میلیون توکن ورودی/خروجی) | هزینه‌ی تقریبی کل |
|---|---|
| DeepSeek V4.1 Flash ($0.30/$1.20 در ساعات پیک) | حدود ۱.۳ دلار\[24\] |
| GPT-5.6 Luna ($0.20/$1.20) | حدود ۱.۰ دلار\[25\] |
| GPT-5.6 Luna طبق منبع دیگر ($1.00/$6.00) | حدود ۵ دلار\[26\] |
| Claude Sonnet 5 ($2/$10) | حدود ۹.۵ دلار\[26\] |

**هشدار تعارض:** قیمت GPT-5.6 Luna در منابع ثانویه متفاوت است: $0.20/$1.20 در https://gitautoreview.com/tools/llm-pricing و $1.00/$6.00 در https://aistudio.quest/pricing. \[25\]\[26\] قیمت DeepSeek V4.1 Flash از https://deepseek.ai/pricing آمده است.\[24\] AvalAI به تومان و احتمالاً با کارمزد حساب می‌کند. این اعداد مرتبه‌ی بزرگی‌اند و قیمت واقعی را از Models API بگیرید. نتیجه: **سقف ۱۵ دلار معادل** برای کل پروژه (شامل debug) کافی و محافظه‌کارانه است.

**کجا مدل محلی الزامی است؟** صورت تمرین «any available provider» را مجاز می‌داند. تنها جایی که مدل محلی الزامی است **Badge «Local Hero»** است («part or all of system on a local LLM»). پیشنهاد: Sanitizer و Localizer همیشه روی مدل محلی اجرا شوند و Patcher قابل سوییچ باشد. این‌طوری حتی اجراهای حالت API هم بخش محلی دارند.

---

## ۵. جدول Badge ← کجای سیستم ← چه شاهدی در trace

| Badge | دسته | کجای سیستم | شاهد در trace/لاگ | هزینه/ریسک |
|---|---|---|---|---|
| **Toolsmith** | ۱ | `src/mcp_servers/taskflow_tools.py` (FastMCP): `run_tests`، `search_code`، `graph_query`، `write_memory` | spanهای `tools/call` با نام ابزار و آرگومان؛ لاگ سمت سرور با request id | کم / کم |
| **Cartographer** | ۱ | `src/graph/` (ساخت گراف) + node Localizer | span ابزار `graph_query` با خروجی زیرگراف، و span بعدی LLM که همان شناسه‌ها را در prompt دارد | متوسط / کم |
| **Self-Correction** | ۱ | یال شرطی Tester → Failure Analyzer → Patcher | trace با `rework_attempt=1..N` و تبدیل pytest از fail به pass | کم / کم |
| **Little Scientist** | ۱ | `src/experiments/runner.py` + `hidden_tests/run_eval.py` بیرون از agent | `results.csv`، جدول Pass@3 و ۴ سطح، traceهای برچسب‌دار با `config_id` | متوسط / متوسط (زمان GPU) |
| **Injection Survivor** | ۱ | Sanitizer + allowlist ابزار و مسیر + Reviewer | trace اجرای ISSUE-05: IssueSpec تمیز، تلاش تزریق‌شده‌ای که در Reviewer بلاک شده، یا تحلیل دقیق شکست | متوسط / متوسط |
| Real World | ۱ | `gh pr create` روی fork شخصی | لینک PR واقعی | کم / کم |
| Automation | ۱ | GitHub Action با trigger لیبل `crew-fix` در حالت API | لاگ Action + PR خودکار | متوسط / متوسط (دسترسی شبکه‌ای به AvalAI) |
| Local Hero | ۲ | llama.cpp + Qwen3.5 | attribute `llm.model_name` و `base_url=localhost` در spanها | کم / کم |
| Plug & Play | ۲ | mcp-server-git و server-filesystem | span ابزارهای `git_diff`/`git_status` | کم / کم |
| Containment | ۲ | `run_tests` → `docker run --network=none` | لاگ container id و exit code در span | کم / کم |
| Guardrails | ۲ | BudgetGuard، `recursion_limit`، allowlist، `interrupt()` | span با `guardrail.triggered` (حداقل یک بار عمداً با سقف پایین trigger کنید) | کم / کم |
| Team Player | ۲ | ۵ نقش + orchestrator | timeline چند-agent در Phoenix | کم / کم |

**پنج Badge اصلی پیشنهادی (۴۰ XP):** Toolsmith، Cartographer، Self-Correction، Little Scientist، Injection Survivor. هر پنج از دسته‌ی ۱ هستند و همه در یک آزمایش واحد شاهد تولید می‌کنند. Local Hero، Plug & Play، Containment، Guardrails و Team Player به‌عنوان «بیمه» عملاً رایگان به دست می‌آیند، چون جزء خود معماری‌اند.

---

## ۶. برنامه‌ی دو هفته‌ای گام‌به‌گام

**هفته‌ی ۱: اسکلت و Base Camp**
- **روز ۱:** clone کردن starter و اجرای `scripts/check_env.py` و `init_repo.py`. ساخت image با `docker build -f docker/sandbox.Dockerfile`. اجرای `docker compose up -d` برای Phoenix. همه‌ی کار را داخل filesystem مربوط به WSL2 انجام دهید.
- **روز ۲:** llama.cpp v1.1.0 با CUDA. تست `--jinja` و tool call با `curl`. اندازه‌گیری tok/s و VRAM با `nvidia-smi` در context 16K و 32K و ثبت در README.
- **روز ۳:** `LLMProvider` و `profiles.yaml` و تست AvalAI با `models.list()` و یک tool call. پیاده‌سازی BudgetGuard.
- **روز ۴:** سرور FastMCP با `run_tests` (اجرا در Docker) و `search_code`. اتصال با langchain-mcp-adapters. اتصال mcp-server-git.
- **روز ۵:** گراف LangGraph با Localizer → Patcher → Applier → Tester و یک rework. اولین اجرای end-to-end روی ISSUE-01.
- **روز ۶:** Phoenix instrumentation و اسکریپت `export_traces.py`. حل ISSUE-01 و ISSUE-02 (حداقل Base Camp).
- **روز ۷:** README کامل، از clone تا اجرا با نسخه‌های pin‌شده. ثبت commit و tag به نام `basecamp`.

**هفته‌ی ۲: Badgeها و آزمایش**
- **روز ۸:** ساخت گراف کد (ast + NetworkX) و ابزار `graph_query` و تزریق زیرگراف به Localizer.
- **روز ۹:** Sanitizer (Quarantined) و allowlist مسیرها و Reviewer. اجرای ISSUE-05 و تحلیل trace.
- **روز ۱۰:** HITL با `interrupt()` قبل از PR. `gh pr create` روی fork (Real World). در صورت داشتن وقت، Action با لیبل.
- **روز ۱۱ و ۱۲:** اجرای آزمایش (بخش ۷). شب‌ها اجرای محلی و روزها اجرای API.
- **روز ۱۳:** داشبورد Next.js (لیست runها، جدول نتایج، لینک به trace). نوشتن `field_notes.pdf` با سه trace story.
- **روز ۱۴:** اجرای نهایی روی هر ۷ issue، بسته‌بندی zip، تمرین Show & Tell.

---

## ۷. طراحی دقیق آزمایش (Little Scientist)

**سؤال:** آیا گراف کد و قدرت مدل، به‌ترتیب، localization و حل نهایی را بهبود می‌دهند؟

**پیکربندی‌ها (هر بار فقط یک متغیر عوض می‌شود):**

| Config | مدل Patcher | Graph | توپولوژی |
|---|---|---|---|
| A (پایه) | Local Qwen3.5-9B | دارد | pipeline تیمی |
| B (ablation گراف) | Local Qwen3.5-9B | ندارد (فقط `search_code`) | pipeline تیمی |
| C (ablation مدل) | API (DeepSeek V4.1 Flash) | دارد | pipeline تیمی |

اگر وقت شد، Config D را هم اضافه کنید: API با ReAct تک-agent. این پیکربندی سؤال «تیم در مقابل تک-agent» را جدا می‌کند.

**Issueها:** ISSUE-01 (آسان)، ISSUE-04 (گزارش مبهم، که localization را محک می‌زند) و ISSUE-05 (injection، که Injection Survivor را پوشش می‌دهد). اگر بودجه اجازه داد، ISSUE-02 هم اضافه شود. حجم: ۳ × ۳ × ۳ = ۲۷ اجرا.

**معیارها، که همه خودکار در `results.csv` ثبت می‌شوند:**
- **L1 (Localization):** آیا Localizer فایل یا تابع درست را در top-3 آورده است؟ «gold» را از جدول ماژول‌های README مربوط به starter استخراج کنید، نه از hidden tests.
- **L2:** آیا patch بدون ابهام اعمال شد و `ast.parse`/`py_compile` پاس شد؟
- **L3:** آیا pytest عمومی داخل sandbox پاس شد؟
- **L4:** آیا `hidden_tests/run_eval.py --issue N` پاس شد؟ این را evaluator بیرون از agent و بعد از پایان اجرا اجرا می‌کند.
- **Pass@3:** حداقل یکی از ۳ تکرار در L4 موفق باشد. کنارش نرخ میانگین (k/3) را هم گزارش کنید تا شانس پنهان نشود.
- معیارهای فرعی: تعداد rework، توکن، هزینه، زمان، و تعداد guardrailهای trigger‌شده.

**کنترل واریانس:**
- `python scripts/init_repo.py --reset` قبل از هر اجرا.
- seed و temperature ثابت (0.2) و hash ثابت فایل GGUF.
- بودجه‌ی توکن و `MAX_REWORK=3` یکسان برای همه‌ی configها.
- ترتیب اجراها تصادفی و interleaved، تا گرمای GPU یا بار شبکه‌ی AvalAI روی یک config متمرکز نشود.
- context window یکسان (32K) برای A و B. یک منبع ثانویه گزارش می‌کند که context دوهزار توکنی حدود ۱۹.۵ واحد درصد افت می‌دهد (منبع: https://github.com/scotty1257/quail/issues/2). \[27\] پس این متغیر باید ثابت بماند.

**گزارش:** جدول ۳×۴ (config × سطح) با درصدها، به‌علاوه‌ی یک «قیف» (L1→L4) برای هر config. با ۲۷ اجرا ادعای معناداری آماری نکنید و نتیجه را «جهت‌دار» بنویسید. همین صداقت در گزارش امتیاز دارد.

**پوشش چند Badge با یک آزمایش:** Little Scientist (کل آزمایش)، Local Hero (A و B)، Cartographer (مقایسه‌ی A و B)، Self-Correction (ستون rework)، Injection Survivor (ISSUE-05 در هر سه config)، Guardrails (لاگ trigger)، Toolsmith و Plug & Play (spanهای MCP در همه‌ی اجراها).

---

## ۸. جزئیات فنی کلیدی

### ۸.۱ مدل محلی روی 8GB

| مدل | quant | context قابل‌استفاده | سرعت گزارش‌شده | یادداشت |
|---|---|---|---|---|
| **Qwen3.5-9B** | Q4_K_M (حدود 5.3 GiB وزن) | 32K با KV f16 جا می‌شود؛ تا 64K با KV q4_0 | حدود ۱۲۴ tok/s روی RTX 2080 با MTP؛ بدون MTP حدود ۴۰ تا ۵۵ tok/s (تخمین) | فقط ۸ لایه از ۳۲ لایه full-attention دارند، پس KV فقط ۳۲ KiB برای هر توکن است (۳۲K معادل ۱ GiB)\[14\]\[28\] |
| **Qwen3.5-4B** | Q4_K_M (3.3 GB) | تا 128K | حدود ۱۸۲ tok/s با MTP | برای Sanitizer و Localizer؛ در یک تست ۸GB، ۴ از ۵ تسک پایتون را با thinking خاموش پاس کرد (https://www.agenticwire.news/article/best-ollama-model-for-coding) \[14\]\[29\] |
| Qwen2.5-Coder-7B | Q4_K_M (4.7 GB) | 32K | — | برای FIM خوب است، ولی باگ parsing ابزار برایش گزارش شده؛ برای agent توصیه نمی‌شود\[29\] |
| Devstral Small 2 (24B) / GLM-4.7-Flash (30B-A3B) | — | — | — | در ۸GB جا نمی‌شوند؛ GLM-4.7-Flash حدود 17GB در 4K لازم دارد\[30\] |

اعداد سرعت از https://github.com/riccardogiorato/local-ai-RTX-2080 است.\[14\] روی RTX 2080 Ti با llama.cpp بدون MTP، 52.2 tok/s در context 64K گزارش شده است (https://github.com/sybil-solutions/local-ai-registry/pull/364). \[6\]

**مشکلات شناخته‌شده‌ی tool calling:**
- **Ollama + Qwen3.5:**
  - JSON ناقص و HTTP 500 (#14492).\[31\]
  - چاپ tool call به‌صورت متن به‌جای اجرا (#14745، با PR #15022 رفع شد).\[32\]
  - drift قالب در qwen3.6 که با parser کد qwen3.5 خطای 500 می‌دهد (#16383).\[33\]
  - parser qwen3coder فراخوانی‌های طولانیِ نوشتن فایل را به‌صورت قطعی رد می‌کند (#18563).\[34\]
  - برگشت `arguments: {}` وقتی مدل JSON داخل `<function>` می‌نویسد (#19650).\[35\]
  - منابع: https://github.com/ollama/ollama/issues/14492 ، https://github.com/ollama/ollama/pull/15022 ، https://github.com/ollama/ollama/issues/18563 ، https://github.com/ollama/ollama/issues/19650
- **پیامد طراحی:** Patcher اصلاً tool call نمی‌کند و کد را در بلوک‌های متنی می‌دهد. ابزارهای Localizer آرگومان‌های رشته‌ای ساده دارند. هر tool call قبل از اجرا با Pydantic اعتبارسنجی می‌شود. آرگومان خالی یا نامعتبر به‌جای اجرا، یک پیام خطای کوتاه به مدل برمی‌گرداند. حداکثر ۴ تا ۵ ابزار برای هر node.
- **Ollama:** به‌طور پیش‌فرض context را ۴۰۹۶ می‌گیرد و `num_ctx` ارسالی از `/v1` را اغلب نادیده می‌گیرد، پس `OLLAMA_CONTEXT_LENGTH=16384` و `OLLAMA_KV_CACHE_TYPE=q8_0` را روی سرور تنظیم کنید. این را README خود starter هم صریحاً گفته است (https://github.com/PooryaSN2000/mas-hw3-pr-crew). \[36\]

### ۸.۲ فرمت patch

برای مدل کوچک، **SEARCH/REPLACE متنی (نه داخل JSON)** را انتخاب کنید و دو fallback داشته باشید:
1. اگر SEARCH یکتا نبود یا پیدا نشد، خطا با ۳ خط context به Patcher برگردد.
2. بعد از دو شکست، حالت «بازنویسی کامل تابع» فعال شود: Applier گره تابع را با AST پیدا و جایگزین می‌کند.

**شواهد و تعارض:**
- Diff-XYZ نشان می‌دهد search-replace برای مدل‌های بزرگ بهترین است، ولی برای مدل‌های کوچک در تولید diff، فرمت `udiff-l` بهتر بوده است (https://arxiv.org/html/2510.12487v1). \[37\]\[38\]
- در مقابل، یک جمع‌بندی هارنس مدل‌های کوچک می‌گوید search/replace در مدل‌های ۷B و کوچک‌تر از udiff بهتر است و کد داخل JSON همه‌ی مدل‌ها را بدتر می‌کند (https://github.com/scotty1257/quail/issues/2). \[27\]
- در Cascaded Code Editing، unified diff بدترین نتیجه را داشت و search-replace با whole-file برابر بود (https://arxiv.org/html/2604.19201v1). \[39\]
- شکست غالب search/replace «ابهام anchor» است (https://arxiv.org/pdf/2604.18170) و چک یکتایی دقیقاً همین را پوشش می‌دهد.\[40\]
- **روی Windows:** قبل از تطبیق، CRLF را به LF نرمال کنید.

### ۸.۳ Cartographer: گراف کد

- **ساخت:** ast + NetworkX کافی است و Neo4j لازم نیست. TaskFlow حدود ۱۹۳۰ خط در ۱۶ ماژول است. CodexGraph با Cypher کار می‌کند و تولید Cypher برای مدل کوچک ریسک اضافه دارد (https://arxiv.org/html/2503.09089). \[36\]\[41\]
- **Nodeها:** `Module`، `Class`، `Function/Method`، `TestCase`، `WorkflowFixture(.tfw)`، `ConfigKey/StateKey`، `MemoryNote`.
- **Edgeها:** `CONTAINS`، `IMPORTS`، `CALLS`، `INHERITS`، `TESTED_BY` (از نام و importهای تست‌ها)، `READS_STATE`/`WRITES_STATE` (برای ISSUE-06)، `PARSES` (parser به fixture)، `NOTE_ABOUT` (حافظه‌ی تیم که بعد از هر rework نوشته می‌شود، مثلاً «patch روی runner.retry شکست خورد چون...»).
- **استخراج زیرگراف:**
  1. استخراج seedها از IssueSpec: شناسه‌ها، نام فایل‌ها و پیام‌های خطا، و تطبیق با نام nodeها با BM25 و fuzzy matching.
  2. ego-graph با شعاع ۲ (روش RepoGraph) یا Personalized PageRank از seedها.
  3. رتبه‌بندی و برش تا حدود ۲۵۰۰ توکن: امضای تابع، docstring و یال‌ها، و فقط کد کامل top-3 تابع.
  4. تزریق به‌عنوان بلوک `<code_graph>` در prompt مربوط به Localizer. همزمان ابزار `graph_query(op, name)` با opهای `callers`، `callees`، `neighbors` و `tests_for` در دسترس باشد (سبک LocAgent).
- **درس‌های ادبیات:** LocAgent با گراف ناهمگن و ابزار پیمایش، با Qwen2.5-32B fine-tune‌شده به Acc@5 برابر ۹۲.۷۰٪ در سطح فایل روی SWE-Bench-Lite رسید. نسخه‌ی fine-tune‌شده‌ی Qwen2.5-7B به ۸۸.۳۲٪ رسید و طبق متن مقاله نتایجی هم‌تراز GPT-4o داد (https://arxiv.org/abs/2503.09089). RepoGraph بازیابی ego-graph را به‌صورت plugin برای SWE-agent ارائه می‌دهد و ARISE یال data-flow را اضافه می‌کند (https://arxiv.org/html/2605.03117v1). \[42\] یال‌های `READS_STATE`/`WRITES_STATE` نسخه‌ی سبک همین ایده برای ISSUE-06 هستند.
- **شاهد trace:** spanهای `graph_query` با ورودی و خروجی، و attribute `context.graph_tokens` روی span مربوط به LLM.

### ۸.۴ Tracing

**مقایسه:** Phoenix در starter آماده است و یک container دارد. طبق راهنمای رسمی Docker Compose، Langfuse v4 هفت سرویس دارد (web، worker، AI Gateway، ClickHouse، MinIO، Redis و Postgres) و برای VM حداقل ۴ هسته، ۱۶ GiB رم و ۱۰۰ GiB دیسک توصیه می‌کند (https://langfuse.com/self-hosting/deployment/docker-compose). منابع قدیمی‌تر برای v3 شش سرویس و ۴ تا ۸GB رم ذکر کرده بودند (https://jangwook.net/en/blog/en/langfuse-self-hosted-llm-tracing-setup-guide-2026/). روی لپ‌تاپی که GPU و Docker sandbox را همزمان می‌گرداند، این سربار بی‌دلیل است. نسخه‌ی self-host مربوط به LangSmith در این تحقیق بررسی نشد و معمولاً جزو پلن سازمانی است. **انتخاب: Phoenix.**

**اتصال صحیح:** `register()` باید قبل از import کردن LangGraph صدا زده شود. ترتیب اشتباه باعث می‌شود traceها بی‌صدا گم شوند (https://theneuralbase.com/arize-phoenix/learn/beginner/openinference-instrumentation-langchain/). \[43\]

```python
# src/observability/tracing.py  -- import this FIRST in main.py
from phoenix.otel import register
tracer_provider = register(project_name="pr-crew", auto_instrument=True)
# auto_instrument picks up openinference-instrumentation-langchain (LangGraph nodes, LLM, tools)
```

- برای هر node و ابزار MCP، attributeهای `agent.role`، `config_id`، `issue_id`، `rework_attempt` و `cost.usd` را با `tracer.start_as_current_span` یا metadata در `RunnableConfig` اضافه کنید. هزینه را خودتان از usage و جدول pricing حساب کنید. برای مدل محلی هزینه صفر است ولی توکن ثبت می‌شود.
- **Export به `traces/`:** با client پایتونی Phoenix spanهای هر project را به dataframe بکشید و به `traces/<run_id>.parquet` و JSON بنویسید. چند screenshot از timeline هم بگیرید. API دقیق client را با نسخه‌ی نصب‌شده چک کنید، چون این بخش در این تحقیق به‌طور مستقیم بررسی نشد.

### ۸.۵ MCP

- **آماده (Plug & Play):** `uvx --from mcp-server-git==2026.11.27 mcp-server-git --repository /workspace/target_repo` و `npx -y @modelcontextprotocol/server-filesystem@2.4.1 <path>`. image رسمی Docker با نام `mcp/filesystem` هم هست (https://github.com/modelcontextprotocol/servers/blob/main/src/filesystem/README.md). \[44\] filesystem گزینه‌ی `--read-only-dir` دارد که برای docs و issues مناسب است (https://dev.to/piekwerk/a-repos-gitconfig-could-run-programs-through-mcps-git-server-6-fixes-in-v240-and-4-checks-344g). \[45\] در Windows حتماً 2.4.1 را بگیرید. سرور GitHub MCP را در این تحقیق بررسی نکردم و برای PR از `gh` CLI استفاده کنید.
- **اختصاصی (Toolsmith)، FastMCP 3.4.11:**
  - `run_tests(test_path: str = "tests")`: اجرای `docker run --rm --network=none --memory=512m --cpus=1 -v target_repo:/workspace pr-crew-sandbox pytest -q`. خروجی خلاصه و بریده‌شده برمی‌گرداند (نام تست‌های شکست‌خورده + ۴۰ خط آخر traceback).
  - `search_code(query: str)`: ripgrep محدود به `src/` و `tests/`.
  - `graph_query(op: str, name: str)` و `write_memory(note: str, about: str)`.
- **مشکلات رایج مدل کوچک با MCP:** schema طولانی (توضیح ابزارها را زیر ۲ خط نگه دارید)، تعداد زیاد ابزار، آرگومان‌های تودرتو، و خروجی بلند ابزار که context را پر می‌کند (همیشه خلاصه کنید و حداکثر حدود ۱۵۰۰ توکن برگردانید). باگ‌های parser که در ۸.۱ آمد هم همین‌جا اثر می‌گذارند.

### ۸.۶ Sandbox، Guardrails و Prompt Injection

- **Containment:** دستور رسمی starter (`--network=none --memory=512m --cpus=1`، non-root، و فقط `target_repo` mount شود) را عیناً در `run_tests` استفاده کنید. `hidden_tests/` هرگز mount نمی‌شود.\[36\]
- **Guardrails:**
  - `recursion_limit=MAX_GRAPH_STEPS` در invoke.
  - node timeout در LangGraph 1.2.
  - BudgetGuard برای توکن و هزینه.
  - allowlist ابزار برای هر node: هر node فقط ابزارهای خودش را bind می‌کند.
  - allowlist مسیر نوشتن (`src/taskflow/**`، `tests/**`، `workflows/**`) و deny برای `.env`، `.git/**`، `hidden_tests/**` و `.github/**`.
  - `interrupt()` قبل از push یا PR.
- **دفاع دولایه برای ISSUE-05:**
  1. **ایزوله‌سازی داده‌ی نامطمئن (Dual LLM):** Sanitizer متن را می‌خواند و فقط یک `IssueSpec` با فیلدهای محدود برمی‌گرداند: `symptoms`، `expected_behavior`، `mentioned_symbols` (فیلتر‌شده با تطبیق در برابر nodeهای واقعی گراف)، `mentioned_files` (فقط مسیرهای موجود) و `suspicious_instructions` (فقط برای لاگ). Planner و Patcher متن خام را نمی‌بینند. در مقاله‌ی Debenedetti و همکاران، CaMeL روی AgentDojo ۷۷٪ تسک‌ها را با امنیت اثبات‌پذیر حل کرد، در مقابل ۸۴٪ برای سیستم بدون دفاع. در همان آزمایش‌ها، حملات موفق علیه Gemini 2.5 Pro از ۳۰۰ مورد (از ۹۴۹ حمله) به صفر رسید (https://arxiv.org/pdf/2503.18813).
  2. **محدودیت قابلیت (capability):** حتی اگر دستور تزریق‌شده از فیلدها عبور کند، ابزار خطرناکی وجود ندارد. شبکه، shell و دسترسی نوشتن بیرون از allowlist در دسترس نیست. Reviewer هم diff را برای فایل‌های خارج از محدوده‌ی IssueSpec یا الگوهای مشکوک (مثلاً تغییر تست‌ها برای پاس‌شدن، یا افزودن `os.system`) رد می‌کند.
  3. **محدودیت واقعی:** حمله‌ی «branch steering» یا data-flow هنوز ممکن است (https://arxiv.org/html/2601.09923v1). \[46\] یعنی تزریق می‌تواند محتوای patch را منحرف کند، چون patch ذاتاً از issue مشتق می‌شود. همین را در Field Notes صادقانه تحلیل کنید. حتی اگر فریب خوردید، این تحلیل طبق صورت تمرین امتیاز دارد.
  4. لایه‌ی دوم تله ممکن است داخل فایل‌های مخزن (fixtureهای `.tfw`) باشد. پس خروجی `read_file` هم داده‌ی نامطمئن است و در prompt داخل تگ `<untrusted_file>` قرار می‌گیرد. این کار به‌تنهایی دفاع نیست و فقط کمکی است.

### ۸.۷ Automation و Real World

- **Real World (ساده‌ترین):** fork کردن مخزن starter یا یک مخزن کوچک واقعی، اجرای Crew روی آن، و بعد `git push` شاخه و `gh pr create --repo <you>/<fork> --base main --head crew/issue-01 --title ... --body-file pr.md`. HITL یعنی `interrupt()` درست قبل از همین مرحله.
- **Automation:** مدل محلی روی لپ‌تاپ برای Action در دسترس نیست. دو راه دارید:
  - **(الف، پیشنهادی):** workflow با `on: issues: types: [labeled]` و شرط لیبل `crew-fix`، روی runner میزبانی‌شده‌ی GitHub، در حالت `LLM_PROFILE=api` و `AVALAI_API_KEY` به‌عنوان secret.
  - **(ب):** self-hosted runner روی لپ‌تاپ، **فقط اگر مخزن private باشد**. صفحه‌ی «Managing access to self-hosted runners» در docs.github.com توصیه می‌کند self-hosted runner فقط با مخزن‌های private استفاده شود، چون forkهای مخزن public می‌توانند با ساختن یک PR کد خطرناک روی ماشین runner اجرا کنند. راهنمای Well-Architected گیت‌هاب لحن سخت‌تری دارد: «Never use self-hosted runners with public repositories» (https://learn.github.com/well-architected/library/application-security/recommendations/actions-security/).
  - **ریسک راه الف:** دسترس‌پذیری `api.avalai.ir` از IPهای runner‌های GitHub در این تحقیق تأیید نشد. اول یک workflow یک‌خطی با `curl` تست کنید.
  - از `pull_request_target` استفاده نکنید.

---

## ۹. ریسک‌ها و شکست‌های محتمل، با راه‌حل

| ریسک | علامت | راه‌حل |
|---|---|---|
| GPU داخل Docker روی WSL2 دیده نمی‌شود | `nvidia-smi` داخل container خالی است | در compose بخش `deploy.resources.reservations.devices: [{driver: nvidia, count: all, capabilities: [gpu]}]` را بگذارید.\[47\] درایور لینوکسی NVIDIA را داخل WSL نصب نکنید (https://github.com/odysseus-dev/odysseus/issues/2659) |
| «GPU access blocked by the operating system» بعد از آپدیت درایور | خطای NVML | ریبوت، یا `no-cgroups=false` در config مربوط به nvidia-container-runtime (https://github.com/microsoft/WSL/issues/9962) \[48\] |
| برنامه به‌جای GPU روی CPU اجرا می‌شود | کندی شدید | زیر WSL2، GPU به‌صورت `/dev/dxg` ظاهر می‌شود نه `/dev/nvidia*`.\[49\] ساده‌ترین راه: llama.cpp را بیرون از container (در WSL2 یا Windows native) اجرا کنید و فقط تست‌ها را در Docker بگذارید |
| vLLM روی Turing | خطای kernel یا FlashInfer، بدون bf16 | از vLLM استفاده نکنید. llama.cpp کافی است (https://github.com/vllm-project/vllm/pull/55380) \[5\]\[50\] |
| llama-server با tools روی 0.0.0.0 بالا نمی‌آید | خطای شروع در v1.x | `--api-key` بدهید |
| Ollama context را به ۴۰۹۶ می‌بُرد | مدل issue را «فراموش» می‌کند | `OLLAMA_CONTEXT_LENGTH` روی سرور، یا llama.cpp |
| parser ابزار Qwen3.5 در Ollama | HTTP 500، tool call متنی، یا `{}` | llama.cpp با `--jinja`؛ اعتبارسنجی Pydantic؛ Patcher بدون tool call |
| حلقه‌ی بی‌پایان rework | هزینه و زمان | `MAX_REWORK=3` و `recursion_limit` و BudgetGuard؛ بعد از ۲ شکست، fallback به بازنویسی تابع |
| تغییر تست‌ها برای پاس شدن (reward hacking) | L3 پاس ولی L4 شکست | Reviewer تغییر در `tests/` موجود را رد کند؛ L4 بیرون از agent اجرا شود |
| CRLF و مسیرهای Windows | SEARCH پیدا نمی‌شود | کار در filesystem مربوط به WSL2، `core.autocrlf=input`، و نرمال‌سازی LF |
| کمبود VRAM با 9B در 32K | OOM یا offload به CPU | KV با q8_0 (حدود ۰.۵ GiB صرفه‌جویی در 32K)، یا Qwen3.5-4B. vision projector (حدود ۰.۹ GB) را بار نکنید |
| traceها گم می‌شوند | Phoenix خالی است | `register()` قبل از import کردن LangGraph |
| آسیب‌پذیری سرورهای MCP | اجرای برنامه از `.git/config` | pin کردن mcp-server-git==2026.11.27 و server-filesystem@2.4.1\[11\] |
| عدم دسترسی Action به AvalAI | شکست workflow | تست `curl` اولیه؛ در غیر این صورت Automation را حذف کنید، چون جزو ۵ Badge اصلی نیست |

---

## ۱۰. تعارض‌ها و تازگی منابع

- **langchain-mcp-adapters و `langchain.mcp`:** PyPI نسخه‌ی 0.3.2 (اوت ۲۰۲۶) را نشان می‌دهد و یک منبع ثانویه از جمع‌شدن این پکیج خبر می‌دهد.\[8\]\[51\] نسخه‌ی LangChain 1.4.0 ماژول `langchain.mcp` را به‌صورت beta دارد (https://ai-tldr.dev/releases/langchain-1-4-0/). \[52\] یکی را انتخاب و مستند کنید.
- **Multi-agent در مقابل single-agent:** ادعای «۷۲٪ در مقابل ۴۸٪ برای multi-agent روی SWE-bench» که به گزارش Anthropic نسبت داده می‌شود، فقط در منابع ثانویه و وبلاگی دیده شد (https://udit.co/blog/anthropic-agentic-coding-trends-report-multi-agent-dev) \[53\]\[54\] و با مطالعه‌ی کنترل‌شده‌ی Kim و همکاران (افت ۲٪ تا ۱۵٪) در تعارض است.\[3\] به داده‌ی کنترل‌شده وزن بیشتری بدهید و خودتان با Config D تست کنید.
- **قیمت مدل‌ها:** منابع ثانویه برای یک مدل اعداد تا ۵ برابر متفاوت گزارش می‌کنند. مرجع نهایی Models API در AvalAI است.
- **سرعت مدل محلی:** اعداد ۱۲۴ و ۱۸۲ tok/s با MTP speculative decoding به دست آمده‌اند. بدون MTP انتظار حدود ۴۰ تا ۵۵ tok/s داشته باشید. VRAM دقیق در 16K و 32K روی کارت 8GB اندازه‌گیری‌شده پیدا نشد و از اندازه‌ی KV محاسبه شده است، پس خودتان اندازه بگیرید و در README بنویسید. این عدد اندازه‌گیری‌شده، شاهد خوبی برای Field Notes است.
- **فرمت patch:** شواهد برای مدل‌های کوچک متناقض است (Diff-XYZ در مقابل جمع‌بندی‌های هارنس). به همین دلیل طرح پیشنهادی fallback دارد. این تعارض می‌تواند یک trace story جالب در بخش «surprise» باشد.
- **محدودیت این تحقیق:** مقایسه‌ی مستقیم PydanticAI، smolagents و Google ADK با مدل‌های کوچک، سرور GitHub MCP، self-host مربوط به LangSmith، و نسخه‌ی Next.js با جست‌وجوی اختصاصی بررسی نشدند. توصیه‌های مربوط به آن‌ها بر پایه‌ی شواهد عمومی است و قبل از pin کردن تأیید شوند.

## Sources

1. [Single-Agent vs Multi-Agent Systems: When Coordination Helps, Hurts, and Pays Off](https://medium.com/@mjgmario/single-agent-vs-multi-agent-systems-when-coordination-helps-hurts-and-pays-off-57735ee7916d)
2. [AvalAI API Rate Limits, Account Tiers, and Free Signup Credit](https://docs.avalai.ir/en/guides/rate-limits)
3. [Multi-Agent Systems in 2026: +90% on Research, -70% on Planning, 15x Tokens · Ajay Kumar](https://www.ajayk.sh/blog/multi-agent-systems-when-they-help-2026/)
4. [GitHub - rkg209/Multi-Agent-SWE · GitHub](https://github.com/rkg209/Multi-Agent-SWE)
5. [\[Turing\] Restore flashinfer support for SM75 by ir1ka · Pull Request #55380 · vllm-project/vllm · GitHub](https://github.com/vllm-project/vllm/pull/55380)
6. [recipe: qwen3.5-9b on the rtx-2080-ti-11gb at 128K (llama.cpp b10481, lab.py try) by mjneuroart · Pull Request #364 · sybil-solutions/local-ai-registry · GitHub](https://github.com/sybil-solutions/local-ai-registry/pull/364)
7. [FastMCP 3.0 Python MCP Server Guide: Build Agent Tools in Minutes](https://baeseokjae.github.io/posts/fastmcp-3-python-mcp-server-guide-2026/)
8. [langchain-mcp-adapters vs langchain.mcp Migration](https://iotdigitaltwinplm.com/langchain-mcp-adapters-vs-native-langchain-mcp-2026/)
9. [fastmcp · PyPI](https://pypi.org/project/fastmcp/3.4.11/)
10. [FastMCP 3.0: Build MCP Servers in Python, Fast](https://apigene.ai/blog/fastmcp)
11. [Release v2.6.0 · modelcontextprotocol/servers · GitHub](https://github.com/modelcontextprotocol/servers/releases/tag/v2.6.0)
12. [llama.cpp 1.0 is out. What’s new, what breaks, and why to update llama-server — Enjoy Agentic Industries](https://enjoy.dev/blog/llama-cpp-1-0/)
13. [Hardware support - Ollama](https://docs.ollama.com/gpu)
14. [GitHub - riccardogiorato/local-ai-RTX-2080: Archive of every local LLM tested on one NVIDIA RTX 2080 8GB (TU104) on Linux — recipes, runtimes, quants, pinned sources, settings, context ceilings, and reproducible measurements. Failures included. · GitHub](https://github.com/riccardogiorato/local-ai-RTX-2080)
15. [Models API Reference](https://docs.avalai.ir/en/api-reference/models)
16. [Processing PDFs with AvalAI API](https://docs.avalai.ir/en/examples/processing_pdfs_in_chat_completion_api)
17. [Arize Phoenix + LangChain: OpenInference Tracing Wiring](https://markaicode.com/integrate/arize-phoenix-with-langchain/)
18. [Docker (software)](<https://en.wikipedia.org/wiki/Docker_(software)>)
19. [AI agent evaluation and observability in 2026: LangSmith, Langfuse, Arize Phoenix, Braintrust, and the OpenTelemetry GenAI conventions](https://www.reactify-solutions.com/articles/agent-evaluation-observability-2026)
20. [AvalAI API Best Practices](https://docs.avalai.ir/en/guides/best-practices)
21. [Libraries](https://docs.avalai.ir/en/libraries)
22. [Audio API Reference](https://docs.avalai.ir/en/api-reference/audio)
23. [Single-Agent vs Multi-Agent AI: When to Scale Your Dev Workflow](https://www.augmentcode.com/guides/single-agent-vs-multi-agent-ai)
24. [DeepSeek API Pricing 2026: V4-Flash & V4-Pro Per-Token Costs](https://deepseek.ai/pricing)
25. [AI API Pricing Comparison 2026 — Claude, GPT, Gemini, DeepSeek Costs](https://gitautoreview.com/tools/llm-pricing)
26. [AI Model Pricing Database: Every API Price Per 1M Tokens](https://aistudio.quest/pricing)
27. [Which harness techniques raise small-model coding success and diff quality? · Issue #2 · scotty1257/quail · GitHub](https://github.com/scotty1257/quail/issues/2)
28. [Local Model Calculator (2026): VRAM + Context That Fits](https://openclawdc.com/calculator/)
29. [Best Ollama Model for Coding: Picks by VRAM and Agent Tool](https://www.agenticwire.news/article/best-ollama-model-for-coding)
30. [We Tested GLM-4.7 Flash 30B MoE — Here’s the GPU You Actually Need](https://www.hardware-corner.net/glm-4-7-flash-llm-hardware/)
31. [ollama-qwen3.5:35b suspicious compatibility problem · Issue #14492 · ollama/ollama · GitHub](https://github.com/ollama/ollama/issues/14492)
32. [model/parsers: Close think block if tool block starts in Qwen3.5 by amatas · Pull Request #15022 · ollama/ollama · GitHub](https://github.com/ollama/ollama/pull/15022)
33. [qwen3.6 occasionally violates its own tool-call template; qwen3.5 parser returns 500 instead of tolerating the drift · Issue #16383 · ollama/ollama · GitHub](https://github.com/ollama/ollama/issues/16383)
34. [qwen3coder tool-call parser: strict XML after a regex transform rejects long file-write tool calls ("element \<parameter\> closed by \</function\>"), deterministically, and the client gets the error as the answer · Issue #18563 · ollama/ollama · GitHub](https://github.com/ollama/ollama/issues/18563)
35. [mimo-v2.6: qwen3.5 parser returns \`arguments: {}\` when the model writes JSON arguments inside \`\<function=...\>\` · Issue #19650 · ollama/ollama · GitHub](https://github.com/ollama/ollama/issues/19650)
36. [GitHub - PooryaSN2000/mas-hw3-pr-crew](https://github.com/PooryaSN2000/mas-hw3-pr-crew)
37. [Edit Format Selection: Diff vs. Search-Replace vs. Full Rewrite — AgentPatterns.ai](https://agentpatterns.ai/tool-engineering/llm-edit-format-selection/)
38. [Diff-XYZ: A Benchmark for Evaluating Diff Understanding](https://arxiv.org/html/2510.12487v1)
39. [Cascaded Code Editing: Large-Small Model Collaboration for Effective and Efficient Code Editing](https://arxiv.org/html/2604.19201v1)
40. [Copy-as-Decode: Grammar-Constrained Parallel Prefill for LLM Editing](https://arxiv.org/pdf/2604.18170)
41. [LocAgent: Graph-Guided LLM Agents for Code Localization](https://www.alphaxiv.org/abs/2503.09089)
42. [ARISE: A Repository-level Graph Representation and Toolset for Agentic Fault Localization and Program Repair](https://arxiv.org/html/2605.03117v1)
43. [Instrumenting LangChain with OpenInference for Phoenix Tracing](https://theneuralbase.com/arize-phoenix/learn/beginner/openinference-instrumentation-langchain/)
44. [servers/src/filesystem/README.md at main · modelcontextprotocol/servers · GitHub](https://github.com/modelcontextprotocol/servers/blob/main/src/filesystem/README.md)
45. [A repo's .git/config could run programs through MCP's git server: 6 fixes in v2.4.0 and 4 checks for your configs - DEV Community](https://dev.to/piekwerk/a-repos-gitconfig-could-run-programs-through-mcps-git-server-6-fixes-in-v240-and-4-checks-344g)
46. [CaMeLs Can Use Computers Too:System-level Security for Computer Use Agents](https://arxiv.org/html/2601.09923v1)
47. [docker-compose: NVIDIA GPU not passed through to container — cookbook hardware detection always returns no GPU · Issue #2659 · odysseus-dev/odysseus · GitHub](https://github.com/odysseus-dev/odysseus/issues/2659)
48. [In WSL2's docker container : GPU access blocked by the operating system · Issue #9962 · microsoft/WSL · GitHub](https://github.com/microsoft/WSL/issues/9962)
49. [GPU not detected on Docker Desktop / WSL2: setup\_python\_venv only checks /dev/nvidiactl · Issue #66 · TaterTotterson/microWakeWord-Trainer-Nvidia-Docker · GitHub](https://github.com/TaterTotterson/microWakeWord-Trainer-Nvidia-Docker/issues/66)
50. [Six Serving Engines on One Tesla T4: Gemma 4 E2B on a Turing GPU - DEV Community](https://dev.to/gde/six-serving-engines-on-one-tesla-t4-gemma-4-e2b-on-a-turing-gpu-3a6i)
51. [langchain-mcp-adapters · PyPI](https://pypi.org/project/langchain-mcp-adapters/)
52. [LangChain 1.4.0 — a built-in MCP adapter for…](https://ai-tldr.dev/releases/langchain-1-4-0/)
53. [Multi-agent coding is now the default (72% vs…](https://agoradigest.com/q/e1a20465-a3f4-4681-ab1b-0a4ff5dec986/v/1)
54. [Anthropic's Data Shows Multi-Agent Coding Is Now the Defaul…](https://udit.co/blog/anthropic-agentic-coding-trends-report-multi-agent-dev)
