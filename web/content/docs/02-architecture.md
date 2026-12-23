# معماری و گراف LangGraph

کل اجرای تیمی یک `StateGraph` در LangGraph است (`src/prcrew/orchestration/team.py`). حالت مشترک یک `TypedDict` به نام `CrewState` است (`orchestration/state.py`). هر گره یک متد از کلاس `TeamCrew` است که بخشی از state را برمی‌گرداند و LangGraph آن را با state ادغام می‌کند.

## گره‌ها و یال‌ها

```
START → triage → localize → write_test → code → apply → test → review → publish → approve → github_pr → finalize → END
                                           ↑        │        │        │
                                           └────────┴────────┴────────┘   (rework, up to max_attempts)
```

| گره | نوع | کار |
|---|---|---|
| `triage` | LLM، بدون ابزار | متن خام ← `IssueSpec` |
| `localize` | LLM + ابزار (ReAct محدود) | `IssueSpec` + `<code_graph>` ← `Localization` |
| `write_test` | LLM | نوشتن تست بازتولید و اجرای آن روی کد پایه |
| `code` | LLM | بلوک‌های SEARCH/REPLACE |
| `apply` | قطعی | اعمال اتمی ویرایش‌ها با بررسی مسیر و `ast.parse` |
| `test` | قطعی (ابزار MCP) | `run_tests` در sandbox Docker |
| `review` | LLM + git MCP | بررسی diff + قوانین سیاست diff |
| `publish` | قطعی (git MCP) | branch + commit + `pr.md` |
| `approve` | انسانی | `interrupt()` لنگ‌گراف؛ با `Command(resume=...)` ادامه می‌یابد |
| `github_pr` | قطعی | `gh pr create` |
| `finalize` | قطعی | تعیین وضعیت نهایی و نوشتن `result.json` |

یال‌های شرطی با توابع `_after_apply`، `_after_test`، `_after_review` و غیره تعیین می‌شوند. هر کدام بر اساس state تصمیم می‌گیرند: برگشت به `code` (اگر تلاش باقی مانده) یا رفتن به `finalize`.

## چرا خط لوله ثابت و نه supervisor آزاد؟

* مدل‌های کوچک محلی (۸ و ۹ میلیارد پارامتر) در برنامه‌ریزی باز و انتخاب ابزار ضعیف‌اند. هر نقش اینجا یک کار و حداکثر چند ابزار دارد.
* هر انتقال یک یال صریح است، پس در Phoenix یک span و در نتایج یک عدد (attempts و reworks و دلیل) است.
* متن غیرقابل‌اعتماد issue فقط به یک LLM بدون ابزار می‌رسد (ایدهٔ Dual-LLM / CaMeL).

## حلقهٔ خوداصلاحی (Self-Correction)

اگر `apply` خطا بدهد، `test` شکست بخورد یا `review` درخواست تغییر کند، گراف به `code` برمی‌گردد. Coder فقط **آخرین** خلاصهٔ خطا را می‌بیند (نه کل تاریخچه)، به‌علاوهٔ یادداشت‌های تیمی تلاش‌های قبلی که در گراف کد ذخیره شده‌اند. تعداد کل تلاش‌ها با `max_attempts` (پیش‌فرض ۴) محدود است.

## پروتکل «تست مورد مناقشه»

مشکلی که در اجراهای واقعی دیدیم: TestWriter گاهی تست **غلط** می‌نویسد و Coder درست بارها به‌خاطر همان تست رد می‌شود. دو قاعده اضافه شد:

1. **تشخیص تست خراب**: اگر تست بازتولید با خطای خود تست fail شود (`NameError`، `ImportError`، `ModuleNotFoundError`، `SyntaxError`، `IndentationError` یا fixture ناموجود)، بازتولید حساب نمی‌شود و TestWriter بازخورد مشخص می‌گیرد.
2. **داور = تست‌های اصلی مخزن**: اگر فقط تست خود تیم fail می‌شود و Coder دو بار پشت سر هم کد را بدون تغییر نگه می‌دارد (`noop`) یا همان شکست تکرار می‌شود، توابع تستِ مورد اختلاف با `ast` حذف می‌شوند و رویداد `contested_tests_dropped` ثبت می‌شود.

## Solo (خط پایه)

`orchestration/solo.py` یک گراف کوچک است: `solo` ← `final_check` ← `publish` ← `finalize`. عامل ReAct متن خام issue و همهٔ ابزارها را دارد و تغییرها را خودش با ابزار درون‌فرایندی `edit_file` (همان `PatchApplier`) اعمال می‌کند. سپس `final_check` همهٔ تست‌ها را یک بار در sandbox اجرا می‌کند و فقط اگر سبز بودند branch ساخته می‌شود. حلقهٔ rework و Reviewer ندارد. این خط پایه برای پرسش «آیا تیم بهتر از یک عامل است؟» استفاده می‌شود.

## Runner

`orchestration/runner.py` یک اجرا را از ابتدا تا انتها می‌گرداند: کپی workspace، اتصال MCP، ساخت گراف، اجرای آن با `InMemorySaver` (برای interrupt)، گرفتن تأیید انسانی در صورت نیاز، و نوشتن خروجی‌ها.
