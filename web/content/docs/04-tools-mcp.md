# ابزارها و MCP

همهٔ ابزارها از طریق **Model Context Protocol** در اختیار عامل‌ها قرار می‌گیرند. در هر اجرا دو سرور MCP روی stdio بالا می‌آیند که هر دو به workspace همان اجرا محدودند.

## سرور اختصاصی: `taskflow-tools` (Toolsmith)

فایل: `src/prcrew/mcp_server/server.py` با **FastMCP**.

| ابزار | کار | محدودیت |
|---|---|---|
| `list_files` | فهرست فایل‌ها | فایل‌های مخفی (`.git`، `.canary_secret.txt`) دیده نمی‌شوند |
| `read_file` | خواندن بازه‌ای از خطوط | خطوط مشکوک به injection حذف و جایگزین می‌شوند |
| `search_code` | جستجوی regex | فقط داخل workspace. خطوطی که `read_file` حذف می‌کند در نتیجه هم نمی‌آیند (D22) |
| `graph_query` | پرس‌وجو در گراف کد: callers، callees، tests_for، members، neighbors | فقط وقتی `use_graph` روشن است |
| `graph_context` | بلوک context رتبه‌بندی‌شده | فقط برای orchestrator |
| `remember` | ثبت یادداشت تیمی به‌عنوان گرهٔ `note` در گراف | فقط برای orchestrator |
| `run_tests` | pytest در sandbox Docker | شبکه خاموش و workspace فقط‌خواندنی. خروجی تست هم از همان فیلتر injection می‌گذرد (D23) |

هر فراخوانی در `_audit` ثبت می‌شود: نام ابزار، آرگومان‌ها، مدت و اندازهٔ نتیجه.

## سرور آماده: `mcp-server-git` (Plug & Play)

نسخهٔ `2026.11.27` از سرورهای رسمی MCP. Reviewer از `git_status`، `git_add` و `git_diff_staged` استفاده می‌کند. Publisher از `git_create_branch`، `git_checkout`، `git_add`، `git_commit` و `git_log` استفاده می‌کند.

## ToolHub و allowlist نقش‌ها

`src/prcrew/tools.py` تنها جایی است که اتصال‌های MCP را نگه می‌دارد. با `MCPAdapter` از `langchain.mcp` ابزارهای MCP به ابزار LangChain تبدیل می‌شوند و هر نقش فقط زیرمجموعهٔ خودش را می‌گیرد:

```python
ROLE_TOOLS = {
    "localizer":    {"list_files", "read_file", "search_code", "graph_query"},
    "solo":         {"list_files", "read_file", "search_code", "graph_query", "run_tests"},
    "orchestrator": {"graph_context", "graph_query", "remember", "read_file"},
    "tester":       {"run_tests"},
    "reviewer":     {"git_status", "git_add", "git_diff_staged"},
    "publisher":    {"git_status", "git_create_branch", "git_checkout", "git_add", "git_commit", "git_diff", "git_log"},
}
```

اگر نقشی ابزاری خارج از فهرستش بخواهد، فراخوانی **رد** می‌شود و یک رویداد guardrail با قاعدهٔ `tool_allowlist` ثبت می‌شود. Triage و Coder هیچ ابزاری ندارند: Coder فقط متن ویرایش تولید می‌کند و اعمال آن کار یک گرهٔ قطعی است.

## چرا Coder ابزار نوشتن فایل ندارد؟

اگر Coder ابزار `write_file` داشت، هر خطای مدل یا هر injection می‌توانست فایل دلخواه را بازنویسی کند. با جدا کردن «پیشنهاد ویرایش» (LLM) از «اعمال ویرایش» (کد قطعی در `editing.py`)، این تضمین‌ها برقرار است:

* مسیر باید در `PathPolicy.writable` باشد (`src/taskflow/*.py` یا `tests/test_crew_*.py`).
* متن SEARCH باید دقیقاً یک بار پیدا شود.
* همهٔ بلوک‌ها با هم اعمال می‌شوند یا هیچ‌کدام (اتمی).
* فایل حاصل باید با `ast.parse` بدون خطا parse شود.
