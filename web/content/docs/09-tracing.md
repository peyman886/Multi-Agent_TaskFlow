# ردیابی و مشاهده‌پذیری

دو مسیر موازی داریم: یکی استاندارد (OpenTelemetry و Phoenix) و یکی سبک و مخصوص خودمان (`trace.jsonl`).

## Arize Phoenix

* سرور: `arizephoenix/phoenix:version-22.1.0` در `docker-compose.yml`، با UI روی `localhost:6006` و OTLP gRPC روی `4317`.
* اتصال: `tracing.setup_phoenix()` با `openinference-instrumentation-langchain`. هر گرهٔ LangGraph، هر فراخوانی LLM (با پرامپت، پاسخ و توکن) و هر فراخوانی ابزار یک span است.
* شناسهٔ session برابر run id است، پس همهٔ spanهای یک اجرا کنار هم دیده می‌شوند.
* خروجی برای تحویل: `crew export-traces` spanها را از Phoenix می‌خواند و در `traces/phoenix_spans.jsonl.gz` می‌نویسد (فشرده؛ خواندن: `gzip -dc`). همهٔ spanها می‌مانند، اما رشته‌های بلندتر از ۲۰۰۰ نویسه کوتاه می‌شوند، جز خروجی خود مدل: هر فراخوانی LLM کل گفت‌وگو را دوباره می‌فرستد (۴۴۰ مگابایت به‌صورت کامل) و نتیجهٔ کامل هر ابزار در `traces/runs/` هست.

## `trace.jsonl` خودمان (`tracing.RunRecorder`)

هر اجرا در `runs/<run_id>/trace.jsonl` یک خط به ازای هر رویداد دارد، با زمان نسبی `t` از شروع اجرا:

| رویداد | محتوا |
|---|---|
| `run_start` / `run_end` | issue، crew، پروفایل، مدل‌ها |
| `node_start` / `node_end` | گرهٔ LangGraph و مدت آن |
| `llm_call` | عامل، هدف، توکن ورودی و خروجی، هزینه، ثانیه، پیش‌نمایش پاسخ |
| `tool_call` | سرور، ابزار، آرگومان‌ها، رد شدن (`refused`) |
| `test_report` | تعداد pass، fail و error، و تست‌های شکست‌خورده |
| `reproduction_check` | آیا تست بازتولید روی کد پایه fail شد؟ |
| `apply` / `rework` | نتیجهٔ اعمال ویرایش و دلیل برگشت |
| `guardrail` | قاعده، جزئیات، اقدام |
| `contested_tests_dropped` | حذف تست مورد مناقشه |
| `finalize` | وضعیت نهایی |

چرا هر دو؟ Phoenix برای کاوش عمیق یک span (پرامپت کامل) عالی است، اما برای مقایسهٔ ۶۳ اجرا و ساخت داشبورد ایستا، یک فایل JSONL ساده و قابل commit بهتر است. `result.json` جمع‌بندی همان رویدادهاست: هزینه و توکن هر عامل، تلاش‌ها و guardrailها.

## این داشبورد

`crew web-data` (`webdata.py`) همهٔ اجراها، `eval.json`ها، گراف کد و خلاصهٔ آزمایش‌ها را در `web/data/` می‌نویسد. سپس Next.js آن‌ها را هنگام build می‌خواند و یک سایت ایستا (`output: "export"`) می‌سازد. صفحهٔ هر اجرا timeline عامل‌ها، لاگ رویدادها، patch، متن PR و هزینهٔ هر عامل را نشان می‌دهد.
