# اتوماسیون GitHub

## PR واقعی از خط فرمان

```bash
uv run crew run --issue 1 --crew team --profile openrouter-free \n  --issue-file runs/github-issue-1.md --github-issue 1 --open-pr
```

1. تیم مثل همیشه کار می‌کند و در گرهٔ `publish` با git MCP یک branch `crew/issue-01-...` و یک commit می‌سازد.
2. گرهٔ `approve` با `interrupt()` در LangGraph اجرا را **متوقف** می‌کند. CLI نام branch، عنوان PR و آمار تغییر فایل‌ها را نشان می‌دهد و از انسان می‌پرسد «PR باز شود؟». خود diff و `pr.md` هم در پوشهٔ اجرا آمادهٔ بررسی‌اند.
3. با پاسخ مثبت، اجرا با `Command(resume={"approved": True})` ادامه می‌یابد. گرهٔ `github_pr` branch را push می‌کند و با `gh pr create` و متن `pr.md` PR را باز می‌کند. با پاسخ منفی، چیزی push نمی‌شود.

`--yes` تأیید را خودکار می‌کند، و فقط در CI استفاده می‌شود که در آن خود برچسب‌گذاری issue نقش تأیید انسانی را دارد.

## آنچه واقعاً اتفاق افتاد: PR #2

issue شمارهٔ ۱ مخزن (متن `ISSUE-01`) با مدل Nemotron 3 Ultra از OpenRouter اجرا شد.

1. **اجرای اول** (`runs/real-world/issue-1`): تیم باگ را حل کرد و oracle سطح L4 داد. اما گرهٔ `github_pr` شکست خورد، چون `git apply` پچ را نپذیرفت. پایتون روی ویندوز فایل `changes.patch` را در حالت متنی با CRLF نوشته بود. اصلاح: نوشتن پچ با `newline="\n"` (تصمیم D16).
2. **اجرای دوم** (`runs/real-world/issue-1-pr`): از تلاش ۱ همهٔ تست‌های اصلی سبز بودند و فقط سه تست خود تیم دربارهٔ `ON_RETRY` قرمز ماندند. این تست‌ها متد `events_for_task` را با آرگومانی صدا می‌زدند که وجود ندارد. تلاش ۲ اصلاً بلوکی نداشت و همین شکست apply قاعدهٔ «دو تلاش پشت‌سرهم» را صفر کرد (همان باگ D15). در تلاش ۴، Coder یکی از تست‌ها را درست کرد، دو تست دیگر قرمز ماندند و قاعده آن‌ها را حذف کرد (`contested_tests_dropped`). branch ساخته شد و [PR #2](https://github.com/peyman886/Multi-Agent_TaskFlow/pull/2) با `Closes #1` باز شد. CI مخزن روی همان PR سبز شد.
3. **داوری انسانی:** پچ شرط `task.max_retries > 0` را به `>= 0` تغییر داده است. چون `max_retries` منفی نمی‌شود، `default_retries` دیگر هیچ اثری ندارد. تست‌های مخفی این را نمی‌بینند. به همین دلیل merge همیشه دست انسان است.

## GitHub Action (`.github/workflows/pr-crew.yml`)

* **ماشه**: برچسب `crew-fix` روی یک issue، یا اجرای دستی (`workflow_dispatch`).
* **مجوزها**: فقط `contents`، `pull-requests` و `issues` با دسترسی write.
* **اسرار**: در این مخزن متغیر `CREW_CI_PROFILE=avalai-deepseek-flash` تنظیم شده است. پس کلید از secret `AVALAI_API_KEY` خوانده می‌شود. بدون آن متغیر، پروفایل رایگان `openrouter-free` با `OPENROUTER_API_KEY` استفاده می‌شود. سقف هزینه در CI سخت‌گیرانه‌تر است: ۰٫۳۰ دلار برای هر اجرا و ۱ دلار در کل.
* **مجوز**: گزینهٔ «Allow GitHub Actions to create and approve pull requests» در تنظیمات مخزن روشن است، وگرنه `GITHUB_TOKEN` اجازهٔ باز کردن PR ندارد.
* **ایمنی در برابر injection در shell**: متن issue هرگز با `${{ }}` داخل دستور shell درج نمی‌شود. ابتدا در یک متغیر محیطی قرار می‌گیرد و سپس در فایل `issue.md` نوشته می‌شود. این همان الگوی توصیه‌شدهٔ GitHub برای ورودی غیرقابل‌اعتماد است.
* **مراحل**: نصب uv، ساخت ایمیج sandbox، اجرای `crew run --issue-file ... --github-issue N --open-pr --yes`، کامنت روی issue با وضعیت، لینک PR، توکن و هزینه، و آپلود پوشهٔ اجرا به‌عنوان artifact.
* PR ساخته‌شده برچسب `pr-crew` و عبارت `Closes #N` دارد تا با merge، issue بسته شود.
* برچسب زدن خودش مرحلهٔ تأیید انسانی است: فقط کاربرانی که دسترسی triage دارند می‌توانند برچسب بزنند. به همین دلیل در CI از `--yes` استفاده می‌شود. merge کردن PR همیشه با انسان است.

## آنچه واقعاً اتفاق افتاد: issue #3 و PR #4

1. متن `ISSUE-02` (کش قدیمی وقتی پارامترها یا خروجی‌های بالادست تغییر می‌کنند) به‌عنوان [issue #3](https://github.com/peyman886/Multi-Agent_TaskFlow/issues/3) ثبت شد و برچسب `crew-fix` گرفت.
2. Action با پروفایل `avalai-deepseek-flash` اجرا شد و بعد از ۱ دقیقه و ۵۴ ثانیه [PR #4](https://github.com/peyman886/Multi-Agent_TaskFlow/pull/4) را با برچسب `pr-crew` باز کرد. پچ دو فایل را تغییر داد: `cache.py` حالا پارامترها و خروجی‌های بالادست را در کلید کش می‌گذارد و `runner.py` آن‌ها را می‌فرستد.
3. کامنت خودکار روی issue: وضعیت `published`، ۷۰٬۵۲۷ توکن، هزینهٔ ۰٫۰۱۶ دلار.
4. **بررسی بعدی:** diff همین PR روی یک کپی تمیز از `target_repo` اعمال و با oracle سنجیده شد. هر ۳ تست مخفی ISSUE-02 پاس شدند (L4). merge با انسان است.

## CI (`.github/workflows/ci.yml`)

روی هر push: `uv sync --frozen`، `ruff`، `pytest` (تست‌های واحد: ویرایش، guardrailها، گراف کد، sandbox، workspace و حلقهٔ عامل‌ها)، و اجرای تست‌های `target_repo` داخل ایمیج sandbox.
