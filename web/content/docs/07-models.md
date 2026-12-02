# مدل‌ها: محلی و API

## یک کارخانه برای همه (`llm.py`)

همهٔ ارائه‌دهنده‌ها، چه سرور محلی و چه AvalAI و OpenRouter، API سازگار با OpenAI Chat Completions دارند. پس یک تابع `build_chat_model(profile)` یک `ChatOpenAI` می‌سازد و فقط `base_url`، `model` و کلید فرق می‌کند. عامل‌ها نام ارائه‌دهنده را نمی‌دانند. تعویض مدل یعنی عوض کردن یک خط در `config/llm_profiles.yaml` یا پارامتر `--profile`.

هر پروفایل این‌ها را دارد: `base_url`، `api_key_env` (نام متغیر محیطی و نه خود کلید)، `model`، `context_window`، `max_tokens`، `temperature`، `structured_output` (`json_schema` یا `function_calling`)، `extra_body` و `pricing` (دلار بر میلیون توکن، برای محاسبهٔ هزینه).

## سرو محلی روی GPU لپ‌تاپ (Local Hero)

سخت‌افزار: **RTX 2080 Max-Q با ۸ گیگابایت VRAM**. هر دو موتور در Docker Desktop (WSL2) با دسترسی GPU اجرا می‌شوند (`docker-compose.yml`).

| | Ollama | llama.cpp server |
|---|---|---|
| ایمیج | `ollama/ollama:0.40.11` | `ghcr.io/ggml-org/llama.cpp:server-cuda12-v1.1.0` |
| مدل | `qwen3:8b` (Q4_K_M) | `Qwen3.5-9B-Q4_K_M.gguf` (Unsloth) |
| context | 16384 | 32768 |
| KV cache | `q8_0` + flash attention | `q8_0` برای K و V |
| structured output | `json_schema` | `json_schema` ← گرامر GBNF |
| حالت thinking | خاموش (`reasoning_effort: none`) | خاموش (`enable_thinking: false`) |
| سرعت تولید (میانه) | ۴۷٫۴ توکن بر ثانیه | ۴۷٫۲ توکن بر ثانیه |
| زمان تا اولین توکن | ۰٫۰۷ ثانیه | ۰٫۱۸ ثانیه |
| حافظهٔ GPU اشغال‌شده | ۶٫۲ گیگابایت | ۵٫۸ گیگابایت |
| تیم، ۲۱ اجرا | ۹ از ۲۱ حل (۴۳٪) | ۱۲ از ۲۱ حل (۵۷٪) |

سه ردیف سرعت و حافظه با `uv run python scripts/bench_engine.py <profile>` اندازه‌گیری شده‌اند: یک پرامپت کدنویسی ثابت، ۳ بار به‌صورت stream، به‌علاوهٔ یک اجرای گرم‌کردن. خروجی‌ها در `traces/bench-*.json` هستند. سرعت دو موتور تقریباً یکی است، پس تفاوت نرخ حل از مدل، context و اصلاح D15 می‌آید، نه از سرعت.

چرا quantization ۴ بیتی؟ مدل ۸B در FP16 حدود ۱۶ گیگابایت است و در ۸ گیگابایت جا نمی‌شود. Q4_K_M حدود ۵ گیگابایت است و برای KV cache جا باقی می‌ماند. KV cache با `q8_0` حافظهٔ context را تقریباً نصف می‌کند.

چرا thinking خاموش است؟ Qwen3 در حالت thinking پیش از جواب هزاران توکن استدلال تولید می‌کند. روی GPU لپ‌تاپ (حدود ۴۷ توکن بر ثانیه) هر فراخوانی چند دقیقه طول می‌کشد و پنجرهٔ ۱۶k پر می‌شود. ساختار تیمی (localize، plan و review) همان نقش «فکر کردن» را بیرون از مدل انجام می‌دهد.

## باگی که پیدا شد: `max_tokens` نادیده گرفته می‌شد

در اولین اجراهای آزمایش، بعضی فراخوانی‌ها هزاران توکن تکراری تولید می‌کردند و یک اجرا ده‌ها دقیقه طول می‌کشید. علت: `langchain-openai` سقف را با نام جدید `max_completion_tokens` می‌فرستد، اما Ollama و llama.cpp فقط `max_tokens` را می‌خوانند. پس سقف عملاً وجود نداشت. راه‌حل در `build_chat_model`:

```python
if profile.local:
    extra_body.setdefault("max_tokens", profile.max_tokens)
```

پس از اصلاح، با یک تست ۴۰ توکنی بررسی شد که سقف رعایت می‌شود. اجراهای آلوده حذف و آزمایش از نو اجرا شد.

## مدل‌های API (AvalAI)

[AvalAI](https://docs.avalai.ir/en/) یک gateway سازگار با OpenAI است. پروفایل‌ها:

| پروفایل | مدل | قیمت ورودی / خروجی (دلار در میلیون توکن) |
|---|---|---|
| `avalai-deepseek-flash` | DeepSeek V4.1 Flash | 0.15 / 0.60 |
| `avalai-claude-haiku` | Claude Haiku 5.5 | 0.10 / 0.50 |
| `avalai-gpt-luna` | GPT-5.6 Luna | 0.20 / 1.20 |
| `avalai-qwen35-27b` | Qwen3.5-27B (همان خانوادهٔ مدل محلی، برای مقایسهٔ اندازه) | 0.30 / 2.40 |

`openrouter-free` (مدل Nemotron 3 Ultra) پشتیبان بدون هزینه است و محدودیت ۵۰ درخواست در روز دارد.

**آنچه در عمل اتفاق افتاد:** کلید AvalAI خطای 401 داد، پس آزمایش `api-crew` اجرا نشد. همهٔ اجراهای API با `openrouter-free` انجام شد:

* ISSUE-02 در ۱۱ فراخوانی L4 گرفت.
* issue واقعی GitHub (#1) در ۱۸ فراخوانی حل شد و PR #2 را باز کرد.

سقف ۵۰ درخواست در روز اجازهٔ شبکهٔ ۲۱ اجرایی را نمی‌دهد. این شبکه حدود ۳۰۰ درخواست لازم دارد.

## تیم ترکیبی (hybrid)

crew با نام `hybrid` نقش‌های ساده (Triage و Localizer) را روی مدل محلی و نقش‌های سخت (TestWriter، Coder و Reviewer) را روی API اجرا می‌کند (`role_profiles` در `crews.yaml`). این کار هزینه را کم می‌کند و کیفیت را در جایی که مهم است حفظ می‌کند.
