# تابع، داده و کلاس (از پایین ۱): از جواب Coder تا فایل عوض‌شده

دور دوم از اینجا شروع می‌شود. در دور اول از بالا نگاه کردیم. حالا از پایین شروع می‌کنیم و یک مسیر واقعی را آجر به آجر بالا می‌رویم: جواب متنی Coder چطور به یک فایل عوض‌شده تبدیل می‌شود، و آن قدم چطور داخل یک عامل، یک گره، یک گراف، یک اجرا و یک آزمایش قرار می‌گیرد.

{{figure:zoom}}

شکل ۱۰ — هشت پله از پایین به بالا. هر جعبه داخل جعبهٔ بیرونی‌اش صدا زده می‌شود. سمت راست هر پله، مفهوم پایتونی است که آن پله با خودش می‌آورد.

این صفحه سه پلهٔ پایینی را پوشش می‌دهد: **تابع**، **مدل داده** و **کلاس**. صفحهٔ ۷ پلهٔ چهارم (عامل) و صفحهٔ ۸ پله‌های پنجم تا هشتم را.

## پلهٔ ۱: یک تابع ساده، `parse_edit_blocks`

Coder کد نمی‌نویسد که مستقیم اجرا شود. یک **متن** برمی‌گرداند با یک قالب قراردادی که از ابزار Aider گرفته شده است. در اجرای ISSUE-01، بخشی از جوابش این بود:

```text
src/taskflow/runner.py
<<<<<<< SEARCH
        max_attempts = max(1, retries)
=======
        # `retries` counts retries *after* the initial attempt, so the total
        # number of attempts is one initial attempt plus up to `retries` retries.
        max_attempts = max(1, retries + 1)
>>>>>>> REPLACE
```

یعنی: «در فایل `runner.py`، دقیقاً این خط(ها) را پیدا کن و با این‌ها جایگزین کن.»

تابع `parse_edit_blocks` در `editing.py` این متن را می‌خواند و یک **لیست** برمی‌گرداند که هر عضوش یک تغییر است. ایده‌اش با پایتون پایه قابل‌فهم است:

```python
def parse_edit_blocks(text):
    lines = text.split("\n")
    edits = []
    i = 0
    while i < len(lines):
        if not _SEARCH.match(lines[i]):        # دنبال خط <<<<<<< SEARCH بگرد
            i += 1
            continue
        path = ...                              # نزدیک‌ترین خط غیرخالی قبلش، اسم فایل است
        search, replace = [], []
        k = i + 1
        while not _DIVIDER.match(lines[k]):     # تا ======= خط‌ها مال SEARCH هستند
            search.append(lines[k]); k += 1
        k += 1
        while not _REPLACE.match(lines[k]):     # تا >>>>>>> REPLACE مال REPLACE هستند
            replace.append(lines[k]); k += 1
        edits.append(FileEdit(path=path, search="\n".join(search), replace="\n".join(replace)))
        i = k + 1
    return edits
```

(`_SEARCH` و بقیه چند **عبارت منظم** یا regex هستند که خط‌هایی مثل `<<<<<<< SEARCH` را تشخیص می‌دهند، حتی اگر مدل تعداد `<` را کمی اشتباه بنویسد.)

<div class="box why">

**چرا SEARCH/REPLACE، و نه اینکه LLM کل فایل را دوباره بنویسد یا یک diff استاندارد بدهد؟**

- **کل فایل:** هزینهٔ توکن زیاد دارد، و مدل‌های کوچک وسط یک فایل ۲۰۰ خطی چیزی را جا می‌اندازند.
- **diff استاندارد** (`@@ -55,7 +55,9 @@`): شماره‌خط‌ها باید دقیق باشند و مدل‌ها مدام اشتباهشان می‌کنند.
- **کد داخل آرگومان JSON یک ابزار:** مدل‌های کوچک در escape کردن `"` و `\n` خراب می‌کنند.
- **SEARCH/REPLACE:** مدل فقط باید چند خط موجود را دقیقاً تکرار کند و نسخهٔ جدید را بنویسد. اگر اشتباه کند، خطا مشخص و قابل‌توضیح است: «این متن پیدا نشد» یا «در دو جا پیدا شد». همین خطا بازخورد خوبی برای تلاش بعد است (تصمیم D5).

**چرا یک تابع «خالص»؟** `parse_edit_blocks` فقط متن می‌گیرد و لیست برمی‌گرداند. به فایل، شبکه یا LLM دست نمی‌زند. پس می‌شود با چند خط تستش کرد، بدون Docker و بدون هزینه. `tests/test_editing.py` دقیقاً همین کار را می‌کند.

</div>

## پلهٔ ۲: یک مدل داده، `FileEdit`

تابع بالا یک لیست از `FileEdit` برمی‌گرداند. `FileEdit` چیست؟

```python
class FileEdit(BaseModel):
    """One SEARCH/REPLACE block. An empty `search` creates a new file."""
    path: str
    search: str
    replace: str
```

<div class="box py">

**کلاس (class) و شیء (object).** یک **کلاس** مثل یک فرم خالی است: می‌گوید چه خانه‌هایی دارد. یک **شیء** یک فرم پر شده است. از یک فرم می‌شود هزار نسخهٔ پر شده داشت.

```python
e = FileEdit(path="src/taskflow/runner.py", search="old", replace="new")   # یک شیء می‌سازیم
e.path        # → "src/taskflow/runner.py"
e.replace     # → "new"
```

اگر فقط پایتون پایه بلد باشید، شاید بپرسید چرا یک دیکشنری ساده نه: `{"path": ..., "search": ..., "replace": ...}`. جواب در کلمهٔ `BaseModel` است.

</div>

<div class="box py">

**Pydantic و `BaseModel`.** کتابخانهٔ Pydantic به کلاس‌هایی که از `BaseModel` ساخته می‌شوند سه توانایی می‌دهد:

1. **چک کردن نوع.** `FileEdit(path=12)` خطا می‌دهد، چون `path` باید `str` باشد. اگر فیلدی جا بیفتد هم خطا می‌دهد. با دیکشنری، این اشتباه‌ها بی‌صدا رد می‌شوند و سه قدم بعد جای دیگری منفجر می‌شوند.
2. **تبدیل به JSON و برعکس.** `e.model_dump()` یک دیکشنری می‌دهد و `FileEdit.model_validate(d)` از دیکشنری یک شیء می‌سازد. trace و `result.json` با همین ساخته می‌شوند.
3. **تولید schema برای LLM.** `IssueSpec.model_json_schema()` شکل JSON مورد انتظار را تولید می‌کند. متد `structured` (صفحهٔ بعد) همین را به مدل می‌دهد و می‌گوید «دقیقاً در این شکل جواب بده».

نوشتن `path: str` یک **type hint** است: به خواننده و به ابزارها می‌گوید این فیلد چه نوعی دارد. پایتون معمولی آن را اجرا نمی‌کند، ولی Pydantic اجرا می‌کند.

</div>

در `domain.py` چند نوع فیلد دیگر هم می‌بینید:

| نوشته | معنی |
|---|---|
| `kind: Literal["bug", "feature"]` | فقط یکی از همین دو رشته قبول است |
| `targets: list[CodeTarget]` | لیستی از شیءهای یک مدل دیگر (مدل‌ها تو در تو می‌شوند) |
| `tests: TestReport \| None = None` | یا یک `TestReport`، یا `None`؛ پیش‌فرض `None` |
| `comments: list[str] = Field(default_factory=list, description="...")` | پیش‌فرض یک لیست خالیِ **تازه** برای هر شیء، به‌علاوهٔ توضیحی که LLM می‌بیند |

<div class="box ex">

**یک property.** `TestReport` یک «فیلد محاسبه‌شده» دارد:

```python
class TestReport(BaseModel):
    passed: int = 0
    failed: int = 0
    errors: int = 0
    exit_code: int = -1
    timed_out: bool = False

    @property
    def ok(self) -> bool:
        return self.exit_code == 0 and self.failed == 0 and self.errors == 0 and not self.timed_out
```

`@property` یعنی این متد بدون پرانتز صدا زده می‌شود: `report.ok`، نه `report.ok()`. «سبز بودن» در **یک** جا تعریف شده است. اگر روزی تعریفش عوض شود (مثلاً timeout هم شکست حساب شود، که حالا می‌شود)، فقط همین چند خط عوض می‌شوند. گراف (`_after_test`)، عامل solo و گزارش همه از همین `ok` استفاده می‌کنند.

</div>

## پلهٔ ۳: کلاسی با رفتار، `PatchApplier`

`FileEdit` فقط داده است. حالا کسی لازم است که آن را **اعمال** کند. این کار `PatchApplier` است:

```python
class PatchApplier:
    """Applies edits atomically: all blocks of one response succeed, or nothing changes."""

    def __init__(self, root, policy=None):
        self.root = root                       # پوشهٔ workspace
        self.policy = policy or PathPolicy()   # قانون مسیرها

    def apply(self, edits):
        ...
```

<div class="box py">

**`__init__` و `self`.**

- `__init__` تابعی است که موقع ساختن شیء خودکار صدا زده می‌شود: `applier = PatchApplier(ws.root)`. کارش پر کردن «خانه‌های» شیء است.
- `self` یعنی «همین شیء». `self.root = root` یعنی «root را در این شیء نگه دار تا متدهای دیگرش هم ببینند».
- متد `apply` بعداً `self.root` را می‌خواند، بدون اینکه کسی دوباره آن را بدهد.

پس یک کلاس **داده** (root، policy) و **رفتار** (apply) را کنار هم می‌گذارد. به این کار **کپسوله‌سازی** (encapsulation) می‌گویند.

**قرارداد `_`.** متدهایی مثل `_apply_one` و `_syntax_errors` با `_` شروع می‌شوند. پایتون جلوی صدا زدنشان را نمی‌گیرد، ولی این یک قرارداد است: «این جزئیات داخلی است؛ از بیرون فقط `apply` را صدا بزن».

</div>

مهم‌ترین ویژگی `apply` در توضیح خود کلاس آمده: **اتمی** (atomic) است. یعنی یا همه‌چیز، یا هیچ‌چیز:

```python
def apply(self, edits):
    originals, contents, errors = {}, {}, []
    for n, edit in enumerate(edits, start=1):
        rel = self.policy.normalize(edit.path)
        violation = self.policy.write_violation(rel, exists=...)   # ۱. اجازهٔ نوشتن هست؟
        if violation:
            errors.append(f"block {n}: {violation}")
            continue
        contents[rel] = self._apply_one(rel, contents[rel], ..., edit)  # ۲. در حافظه، نه روی دیسک
    if not errors:
        errors.extend(self._syntax_errors(contents))                # ۳. همه parse می‌شوند؟
    if errors:
        return ApplyResult(ok=False, errors=errors)                 # هیچ فایلی عوض نشده
    for rel, new_text in contents.items():                          # ۴. فقط حالا روی دیسک
        (self.root / rel).write_text(new_text)
    return ApplyResult(ok=True, changed_files=...)
```

<div class="box why">

**چرا اتمی؟** فکر کنید Coder سه بلوک فرستاده: دو تای اول درست‌اند و سومی پیدا نمی‌شود. اگر دو تای اول روی دیسک نوشته شده باشند، کد در یک حالت **نیمه‌کاره** است که نه نسخهٔ قبلی است و نه نسخهٔ مورد نظر Coder. تلاش بعد روی کدی کار می‌کند که هیچ‌کس آن را عمداً ننوشته است. با اعمال اتمی، شکست یعنی «هیچ اتفاقی نیفتاد» و تلاش بعد از یک نقطهٔ تمیز شروع می‌شود. همان کاری که بانک با انتقال پول می‌کند: یا از یک حساب کم و به دیگری اضافه می‌شود، یا هیچ‌کدام.

**چرا `ApplyResult` برمی‌گرداند، نه اینکه خطا (exception) پرتاب کند؟** چون شکستِ اعمال یک اتفاق **عادی** در این سیستم است، نه یک باگ. نتیجه یک داده است که گراف می‌خواند (`_after_apply`) و متن `errors` مستقیم بازخورد Coder می‌شود: «block 2 (src/taskflow/runner.py): SEARCH text matches 2 places; add surrounding lines to make it unique». exceptionها برای چیزهای واقعاً غیرعادی نگه داشته شده‌اند، مثل تمام شدن بودجه.

</div>

`_apply_one` هم ارزش دیدن دارد، چون سخت‌گیری‌اش عمدی است:

- متن SEARCH باید **دقیقاً یک بار** در فایل باشد. اگر صفر بار باشد، یک تطبیق با فاصله‌های متفاوت (whitespace-tolerant) امتحان می‌شود. اگر باز پیدا نشد، نزدیک‌ترین خط‌های فایل به‌عنوان راهنما در پیام خطا می‌آیند.
- اگر بیش از یک بار باشد، خطا. حدس زدن اینکه کدام منظور بوده، کار کد قطعی نیست.
- SEARCH خالی یعنی «فایل جدید بساز»، که فقط برای فایل‌های تست تیم (`tests/test_crew_*.py`) یا فایل‌های جدید مجاز است.

## قانون مسیرها: `PathPolicy`

`PatchApplier` خودش تصمیم نمی‌گیرد کجا را می‌شود نوشت. از یک شیء دیگر می‌پرسد:

```python
@dataclass(frozen=True)
class PathPolicy:
    writable: tuple[str, ...] = ("src/taskflow/*.py", "tests/test_crew_*.py")
    creatable: tuple[str, ...] = ("tests/test_crew_*.py", "src/taskflow/*.py")
    overwritable: tuple[str, ...] = ("tests/test_crew_*.py",)

    @staticmethod
    def escapes(rel: str) -> bool:
        p = PurePosixPath(rel)
        return p.is_absolute() or ".." in p.parts or bool(re.match(r"^[A-Za-z]:", rel))

    def can_read(self, rel: str) -> bool:
        rel = self.normalize(rel)
        return not (self.escapes(rel) or self.is_hidden(rel))
```

<div class="box py">

**سه ابزار پایتون در همین چند خط:**

- **`@dataclass`**: یک decorator است (در صفحهٔ ۸ می‌بینیم decorator چیست) که برای کلاس خودکار یک `__init__` می‌سازد. فیلدها را می‌نویسید و پایتون بقیه را انجام می‌دهد.
- **`frozen=True`**: بعد از ساخته شدن، هیچ فیلدی عوض نمی‌شود. `policy.writable = ("**",)` خطا می‌دهد. برای یک قانون امنیتی دقیقاً همین را می‌خواهیم: هیچ تکه‌ای از کد نتواند وسط اجرا قانون را شل کند.
- **`@staticmethod`**: متدی که `self` نمی‌گیرد، چون به داده‌های شیء نیازی ندارد. `escapes` فقط به خود مسیر نگاه می‌کند. داخل کلاس است چون از نظر معنا مال همین قانون است.

`fnmatch` هم الگوهایی مثل `src/taskflow/*.py` را با مسیرها مقایسه می‌کند. `*` یعنی «هر چیزی».

</div>

<div class="box why">

**چرا قانون مسیرها یک کلاس جداست و داخل `PatchApplier` نیست؟** چون **دو** جا استفاده می‌شود که در **دو فرایند** جدا اجرا می‌شوند:

- `PatchApplier` در فرایند crew، برای نوشتن.
- سرور MCP در فرایند خودش، برای خواندن.

اگر قانون در دو جا جداگانه نوشته شده بود، دیر یا زود با هم فرق می‌کردند. حالا یک تعریف هست که هر دو import می‌کنند. چون در لایهٔ «پایه» است، هر دو می‌توانند بدون ساختن دور import کنند.

</div>

<div class="box check">

**خودت امتحان کن.**

1. Coder دو بلوک فرستاده: اولی `runner.py` را درست عوض می‌کند و دومی `.github/workflows/ci.yml` را. بعد از `apply`، `runner.py` عوض شده؟ (نه. بلوک دوم `write_violation` دارد، پس کل جواب رد می‌شود و هیچ فایلی تغییر نمی‌کند.)
2. فرق `report.ok` و `report.ok()` چیست؟ (`ok` یک property است، پس بدون پرانتز صدا زده می‌شود. `report.ok()` خطا می‌دهد، چون نتیجهٔ `report.ok` یک `bool` است و قابل صدا زدن نیست.)
3. چرا `PathPolicy` باید frozen باشد ولی `PatchApplier` نه؟ (قانون نباید وسط اجرا عوض شود. `PatchApplier` هم در عمل عوض نمی‌شود، ولی خودش قانون نیست؛ فقط از قانون می‌پرسد.)

</div>
