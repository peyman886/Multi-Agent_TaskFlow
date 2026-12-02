# اتوماسیون GitHub

## PR واقعی از خط فرمان

```bash
uv run crew run --issue 1 --crew team --profile avalai-deepseek-flash --open-pr
```

1. تیم مثل همیشه کار می‌کند و در گرهٔ `publish` با git MCP یک branch `crew/issue-01-...` و یک commit می‌سازد.
2. گرهٔ `approve` با `interrupt()` در LangGraph اجرا را **متوقف** می‌کند. CLI نام branch، عنوان PR و آمار تغییر فایل‌ها را نشان می‌دهد و از انسان می‌پرسد «PR باز شود؟». خود diff و `pr.md` هم در پوشهٔ اجرا آمادهٔ بررسی‌اند.
3. با پاسخ مثبت، اجرا با `Command(resume={"approved": True})` ادامه می‌یابد. گرهٔ `github_pr` branch را push می‌کند و با `gh pr create` و متن `pr.md` PR را باز می‌کند. با پاسخ منفی، چیزی push نمی‌شود.

`--yes` تأیید را خودکار می‌کند، و فقط در CI استفاده می‌شود که در آن خود برچسب‌گذاری issue نقش تأیید انسانی را دارد.

## GitHub Action (`.github/workflows/pr-crew.yml`)

* **ماشه**: برچسب `crew-fix` روی یک issue، یا اجرای دستی (`workflow_dispatch`).
* **مجوزها**: فقط `contents`، `pull-requests` و `issues` با دسترسی write.
* **اسرار**: `AVALAI_API_KEY` از `secrets` خوانده می‌شود. سقف هزینه در CI سخت‌گیرانه‌تر است: ۰٫۳۰ دلار برای هر اجرا و ۱ دلار در کل.
* **ایمنی در برابر injection در shell**: متن issue هرگز با `${{ }}` داخل دستور shell درج نمی‌شود. ابتدا در یک متغیر محیطی قرار می‌گیرد و سپس در فایل `issue.md` نوشته می‌شود. این همان الگوی توصیه‌شدهٔ GitHub برای ورودی غیرقابل‌اعتماد است.
* **مراحل**: نصب uv، ساخت ایمیج sandbox، اجرای `crew run --issue-file ... --github-issue N --open-pr --yes`، کامنت روی issue با وضعیت، لینک PR، توکن و هزینه، و آپلود پوشهٔ اجرا به‌عنوان artifact.
* PR ساخته‌شده برچسب `pr-crew` و عبارت `Closes #N` دارد تا با merge، issue بسته شود.
* برچسب زدن خودش مرحلهٔ تأیید انسانی است: فقط کاربرانی که دسترسی triage دارند می‌توانند برچسب بزنند. به همین دلیل در CI از `--yes` استفاده می‌شود. merge کردن PR همیشه با انسان است.

## CI (`.github/workflows/ci.yml`)

روی هر push: `uv sync --frozen`، `ruff`، `pytest` (۳۰ تست واحد: ویرایش، guardrailها، گراف کد، sandbox و workspace)، و اجرای تست‌های `target_repo` داخل ایمیج sandbox.
