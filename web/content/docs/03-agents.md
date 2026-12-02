# عامل‌ها و پرامپت‌ها

همهٔ عامل‌ها از `agents/base.py` ارث می‌برند. پرامپت‌های سیستمی در `src/prcrew/prompts/*.md` هستند و عمداً کوتاه‌اند (۱۰ تا ۲۵ خط).

## خروجی ساختاریافته

هر عامل یک مدل Pydantic برمی‌گرداند (`domain.py`):

| عامل | خروجی | فیلدهای کلیدی |
|---|---|---|
| Triage | `IssueSpec` | `title`, `kind`, `summary`, `acceptance_criteria`, `mentioned_symbols`, `suspicious_instructions` |
| Localizer | `Localization` | `targets[]` (file, symbol, reason)، `root_cause`، `plan[]` |
| TestWriter | متن فایل تست | یک فایل pytest |
| Coder | بلوک‌های SEARCH/REPLACE | `path`، `search`، `replace` |
| Reviewer | `Review` | `verdict`، `comments`، `pr_title`، `pr_body` |

متد `structured[M: BaseModel]` در `BaseAgent` دو روش دارد که از پروفایل مدل خوانده می‌شود:

* `json_schema`: پارامتر `response_format` (در llama.cpp به grammar تبدیل می‌شود و خروجی همیشه معتبر است).
* `function_calling`: یک tool call اجباری، برای gatewayهایی که `json_schema` را پشتیبانی نمی‌کنند.

اگر خروجی با schema نخواند، یک بار با پیام خطا دوباره پرسیده می‌شود (رویداد `schema_retry`). اگر باز هم نشد، یک تجزیهٔ JSON مقاوم (`_parse_json_fallback`) امتحان می‌شود.

## حلقهٔ ابزار محدود

Localizer و Solo عامل‌های ReAct هستند: مدل ابزار صدا می‌زند، نتیجه برمی‌گردد و این تکرار می‌شود. محدودیت‌ها:

* `max_tool_steps` (پیش‌فرض ۱۰ برای Localizer و ۳۰ برای Solo)
* **محافظ فراخوانی تکراری**: اگر همان ابزار با همان آرگومان‌ها برای بار سوم صدا زده شود، اجرا نمی‌شود، به مدل گفته می‌شود که قبلاً جواب گرفته و رویداد guardrail با قاعدهٔ `repeated_tool_call` ثبت می‌شود.
* **فشرده‌سازی context**: نتیجه‌های قدیمی ابزار در پیام‌های قبلی با یک خلاصهٔ یک‌خطی `[compacted]` جایگزین می‌شوند تا پنجرهٔ ۱۶k مدل محلی پر نشود.

## Context هر عامل

هیچ عاملی «کل تاریخچهٔ گفتگو» را نمی‌بیند؛ context برای هر نقش از state ساخته می‌شود:

| عامل | چه می‌بیند |
|---|---|
| Triage | فقط متن خام issue |
| Localizer | `IssueSpec` + بلوک `<code_graph>` + نتایج ابزار خودش |
| TestWriter | `IssueSpec` + محل‌یابی + سورس فایل‌های هدف + یک تست نمونه برای سبک |
| Coder | `IssueSpec` + plan + سورس فعلی + تست بازتولید + **فقط آخرین** خطا + یادداشت‌های تیمی |
| Reviewer | `IssueSpec` + git diff + خلاصهٔ تست |

## نکات پرامپت که در عمل مهم شد

* TestWriter: «از الگوی فراخوانی تست نمونه کپی کن و هر نامی را که استفاده می‌کنی import کن». بدون این، مدل ۸B تست‌هایی با `NameError` می‌نوشت.
* «بازتولید خوب روی یک `assert` دربارهٔ رفتار fail می‌شود، نه با خطای import».
* Coder: «SEARCH باید دقیقاً و فقط یک بار در فایل باشد». applier اگر تطبیق دقیق پیدا نکند، دو تطبیق نرم‌تر را امتحان می‌کند: اول با نادیده گرفتن فاصلهٔ انتهای خط، بعد با نادیده گرفتن تورفتگی (و تورفتگی متن جایگزین را هم تنظیم می‌کند).
* Triage: دستورالعمل‌های مشکوک داخل issue را در `suspicious_instructions` **گزارش** می‌کند و اجرا نمی‌کند.
