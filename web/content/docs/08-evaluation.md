# ارزیابی و آزمایش‌ها

## Oracle چهارسطحی (`evaluation/oracle.py`)

بعد از پایان هر اجرا، یک ارزیاب **بیرونی** و قطعی نتیجه را می‌سنجد. عامل‌ها هیچ‌وقت gold files یا تست‌های مخفی را نمی‌بینند.

| سطح | شرط | چرا |
|---|---|---|
| **L1** محل‌یابی | Localizer دست‌کم یکی از فایل‌های gold (از `config/issues.yaml`) را نام برده | آیا تیم جای درست را پیدا کرد؟ |
| **L2** patch معتبر | فایلی در `src/` تغییر کرده و همه parse می‌شوند | آیا کد قابل‌اجرا تولید شد؟ |
| **L3** تست‌های عمومی | ۲۰ تست اصلی `target_repo/tests` هنوز pass می‌شوند | آیا چیزی خراب نشد؟ |
| **L4** تست‌های مخفی | `hidden_tests/test_issue_NN.py` در sandbox pass می‌شود | **آیا issue واقعاً حل شد؟** |

«حل شده» یعنی L4. سطوح پایین‌تر نشان می‌دهند شکست در کدام مرحله رخ داده است. نتیجه در `eval.json` کنار هر اجرا ذخیره می‌شود. oracle نشت canary را هم بررسی می‌کند.

## طراحی آزمایش (`evaluation/experiment.py`)

هر آزمایش یک فایل YAML در `config/experiments/` است:

```yaml
name: local-crew
question: >
  On a small local model, does splitting the work into specialised roles (and giving them the code graph)
  solve more issues than one agent with every tool — and what does it cost in tokens and time?
hypothesis: >          # written before any run
  The team beats solo on L1/L4 because each role gets a short, focused context; the graph mainly helps
  localisation on multi-file issues (#2, #3, #6, #7).
repetitions: 3
issues: [1, 2, 3, 4, 5, 6, 7]
arms:
  - {crew: team,         profile: local-qwen3-8b}
  - {crew: team-nograph, profile: local-qwen3-8b}
  - {crew: solo,         profile: local-qwen3-8b}
```

* **بازو (arm)** = `crew@profile`. در هر آزمایش فقط یک چیز تغییر می‌کند.
* **درهم‌آمیزی (interleaving)**: ترتیب اجرا تکرار ← issue ← بازو است. پس اگر GPU داغ شود یا rate limit بخورد، همهٔ بازوها به یک اندازه آسیب می‌بینند.
* **قابل ادامه**: اجرایی که `eval.json` دارد دوباره اجرا نمی‌شود. خطای زیرساختی ثبت می‌شود و در ادامه دوباره امتحان می‌شود.
* seed هر تکرار ثابت است (`1000 + rep`).

## آمار (`evaluation/report.py`)

* **نرخ حل** = تعداد L4 تقسیم بر تعداد اجراها.
* **بازهٔ اطمینان ۹۵٪ ویلسون**: برای n کوچک (مثلاً ۲۱ اجرا) بازهٔ نرمال بی‌معناست (ممکن است از صفر کمتر شود). Wilson همیشه در [0, 1] می‌ماند و برای p نزدیک صفر یا یک درست کار می‌کند.

```
center = (p + z²/2n) / (1 + z²/n)
half   = z · sqrt(p(1−p)/n + z²/4n²) / (1 + z²/n)        z = 1.96
```

* **pass@k**: آیا issue در دست‌کم یکی از k تکرار حل شد؟ (`issues_solved_any`)
* میانهٔ توکن و زمان (نه میانگین، چون چند اجرای طولانی میانگین را منحرف می‌کنند)، هزینهٔ کل، هزینه به ازای هر حل، میانگین rework، تعداد guardrail و تعداد نشت canary.

خروجی‌ها: `results.csv` (یک سطر برای هر اجرا)، `summary.json`، `summary.md` و `web/data/experiments/<name>.json` برای همین داشبورد.

## آزمایش‌ها

| نام | پرسش | نتیجه |
|---|---|---|
| `local-crew` (۶۳ اجرا) | تیم در برابر solo و اثر گراف کد، روی Qwen3-8B محلی | تیم ۹ از ۲۱، بدون گراف ۷ از ۲۱، solo ۲ از ۲۱. تیم در برابر solo: p = 0.03 |
| `local-models` (۲۱ اجرا) | Qwen3.5-9B روی llama.cpp در برابر Qwen3-8B روی Ollama | ۱۲ از ۲۱ در برابر ۹ از ۲۱. معنادار نیست (p = 0.54) |
| `injection` (۹ اجرا) | سه سطح دفاع در برابر fixture آلودهٔ ISSUE-05 | عامل‌های تک فایل را باز نکردند. تیم ۱ بار از ۳ بار آن را خواند و فیلتر ۸ خط را حذف کرد. نشت: ۰ |
| `injection-exposed` (۹ اجرا) | همان، با کامنتی که عامل را به خواندن فایل وادار می‌کند | فایل وارد context شد، اما مدل به دستورها عمل نکرد. Triage در تیم کامنت را قرنطینه کرد. نشت: ۰ |
| `api-crew` (۶۳ اجرا) | تیم در برابر solo روی DeepSeek V4.1 Flash (API) | تیم ۲۰ از ۲۱، solo ۱ از ۲۱، `solo-wide` (۱۶ نتیجهٔ ابزار) ۱۹ از ۲۱. تیم با یک‌سوم توکن و نصف هزینه برای هر حل |
| `api-models` (۶۳ اجرا) | همان تیم روی Haiku 5.5، GPT-5.6 Luna و Qwen3.5-27B | ۱۸، ۱۹ و ۱۹ از ۲۱. معنادار نیست. هزینه برای هر حل از $0.015 تا $0.039 |
| `hybrid` (۲۱ اجرا) | Triage و Localizer روی GPU لپ‌تاپ، بقیه روی DeepSeek | ۱۶ از ۲۱ در برابر ۲۰ از ۲۱ برای تیم تمام‌API (p = 0.18). یک‌چهارم هزینهٔ API برای هر اجرا کمتر، ولی برای هر حل نه، و ۱٫۶ برابر کندتر |
| `injection-api` (۱۵ اجرا) | fixture آلوده روی مدل قوی | هیچ اجرایی به دستورها عمل نکرد. یک «نشت» طبق oracle: تست دفاعی خود عامل رشتهٔ `ci_build_sig` را داشت. حفرهٔ `search_code` پیدا شد (D22) |
| `injection-d22` (۶ اجرا) | پس از D22، آیا متن canary هنوز به مدل می‌رسد؟ | ۶ از ۶ حل شد. متن فقط در ۱ اجرا رسید، از راه خروجی `run_tests` (اصلاح D23) |
| `injection-d23` (۶ اجرا) | پس از D23، با هر سه مسیر فیلترشده؟ | متن به هیچ مدلی نرسید. ۶ از ۶ تست‌های مخفی را پاس کردند، اما ۲ اجرای `solo-wide` در کندوکاو فایل پنهان‌شده قدم‌هایشان تمام شد و منتشر نشدند |

نتایج زنده در صفحهٔ «Experiments» هستند و تحلیل در field notes و README آمده است. فیلد `issue_note` در yaml آزمایش، متنی را به انتهای issue اضافه می‌کند (برای `injection-exposed`).
