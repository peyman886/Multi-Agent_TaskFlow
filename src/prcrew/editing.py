"""SEARCH/REPLACE edit blocks: parsing LLM output and applying it to the workspace deterministically."""

from __future__ import annotations

import ast
import difflib
import re
from pathlib import Path

from prcrew.domain import ApplyResult, FileEdit
from prcrew.guardrails import PathPolicy

_SEARCH = re.compile(r"^\s*<{5,9}\s*SEARCH\s*$")
_DIVIDER = re.compile(r"^\s*={5,9}\s*$")
_REPLACE = re.compile(r"^\s*>{5,9}\s*REPLACE\s*$")
_FENCE = re.compile(r"^\s*```")


def _clean_path(line: str) -> str:
    line = line.strip().strip("*").strip()
    line = re.sub(r"^(file|path)\s*:\s*", "", line, flags=re.IGNORECASE)
    line = line.lstrip("#").strip().strip("`").strip()
    return line


def parse_edit_blocks(text: str) -> list[FileEdit]:
    """Parse Aider-style blocks:

    path/to/file.py
    <<<<<<< SEARCH
    old lines
    =======
    new lines
    >>>>>>> REPLACE
    """
    text = text.replace("\r\n", "\n")
    lines = text.split("\n")
    edits: list[FileEdit] = []
    i = 0
    while i < len(lines):
        if not _SEARCH.match(lines[i]):
            i += 1
            continue
        # the path is the closest previous line that is not blank and not a code fence
        path = ""
        j = i - 1
        while j >= 0:
            candidate = lines[j]
            if candidate.strip() and not _FENCE.match(candidate):
                path = _clean_path(candidate)
                break
            j -= 1
        search: list[str] = []
        replace: list[str] = []
        k = i + 1
        while k < len(lines) and not _DIVIDER.match(lines[k]):
            search.append(lines[k])
            k += 1
        k += 1
        while k < len(lines) and not _REPLACE.match(lines[k]):
            replace.append(lines[k])
            k += 1
        if path and k < len(lines):
            edits.append(FileEdit(path=path, search="\n".join(search), replace="\n".join(replace)))
        i = k + 1
    return edits


def extract_code_block(text: str, language: str = "python") -> str | None:
    """Return the body of the last fenced code block (```python ... ```), if any."""
    blocks = re.findall(rf"```(?:{language})?\s*\n(.*?)```", text.replace("\r\n", "\n"), flags=re.DOTALL)
    return blocks[-1].rstrip() + "\n" if blocks else None


class PatchApplier:
    """Applies edits atomically: all blocks of one response succeed, or nothing changes."""

    def __init__(self, root: Path, policy: PathPolicy | None = None) -> None:
        self.root = root
        self.policy = policy or PathPolicy()

    # ------------------------------------------------------------------ public API
    def apply(self, edits: list[FileEdit]) -> ApplyResult:
        if not edits:
            return ApplyResult(ok=False, errors=["No SEARCH/REPLACE blocks found in the response."])
        originals: dict[str, str | None] = {}
        contents: dict[str, str] = {}
        errors: list[str] = []

        for n, edit in enumerate(edits, start=1):
            rel = self.policy.normalize(edit.path)
            path = self.root / rel
            exists = rel in contents or path.is_file()
            violation = self.policy.write_violation(rel, exists=exists)
            if violation:
                errors.append(f"block {n}: {violation}")
                continue
            if rel not in contents:
                originals[rel] = path.read_text(encoding="utf-8").replace("\r\n", "\n") if path.is_file() else None
                contents[rel] = originals[rel] or ""
            try:
                contents[rel] = self._apply_one(rel, contents[rel], originals[rel] is not None, edit)
            except EditError as exc:
                errors.append(f"block {n} ({rel}): {exc}")

        if not errors:
            errors.extend(self._syntax_errors(contents))
        if errors:
            return ApplyResult(ok=False, errors=errors)

        changed = []
        for rel, new_text in contents.items():
            if new_text != (originals[rel] or ""):
                target = self.root / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(new_text, encoding="utf-8", newline="\n")
                changed.append(rel)
        if not changed:
            return ApplyResult(ok=False, noop=True,
                               errors=["The edits did not change any file (SEARCH == REPLACE?)."])
        return ApplyResult(ok=True, changed_files=sorted(changed))

    # ------------------------------------------------------------------ internals
    def _apply_one(self, rel: str, content: str, existed: bool, edit: FileEdit) -> str:
        search = edit.search.replace("\r\n", "\n")
        replace = edit.replace.replace("\r\n", "\n")
        if not search.strip():
            if existed and content and not self.policy.can_overwrite(rel):
                raise EditError("empty SEARCH on an existing file; quote the exact lines you want to change")
            return replace.rstrip("\n") + "\n"

        count = content.count(search)
        if count == 1:
            return content.replace(search, replace, 1)
        if count > 1:
            raise EditError(f"SEARCH text matches {count} places; add surrounding lines to make it unique")
        return self._fuzzy_replace(content, search, replace)

    def _fuzzy_replace(self, content: str, search: str, replace: str) -> str:
        """Match ignoring trailing whitespace, then ignoring indentation (re-indenting the replacement)."""
        lines = content.split("\n")
        s_lines = search.strip("\n").split("\n")
        for normalise in (str.rstrip, str.strip):
            target = [normalise(x) for x in s_lines]
            hits = [
                i
                for i in range(len(lines) - len(s_lines) + 1)
                if [normalise(x) for x in lines[i : i + len(s_lines)]] == target
            ]
            if len(hits) == 1:
                start = hits[0]
                r_lines = replace.strip("\n").split("\n") if replace.strip() else []
                if normalise is str.strip:
                    r_lines = _reindent(r_lines, s_lines[0], lines[start])
                return "\n".join(lines[:start] + r_lines + lines[start + len(s_lines) :])
            if len(hits) > 1:
                raise EditError(f"SEARCH text matches {len(hits)} places; add surrounding lines to make it unique")
        raise EditError("SEARCH text not found in the file." + _closest_hint(lines, s_lines))

    @staticmethod
    def _syntax_errors(contents: dict[str, str]) -> list[str]:
        errors = []
        for rel, text in contents.items():
            if not rel.endswith(".py"):
                continue
            try:
                ast.parse(text, filename=rel)
            except SyntaxError as exc:
                bad = (exc.text or "").rstrip()
                errors.append(f"{rel}:{exc.lineno}: SyntaxError: {exc.msg}: {bad}")
        return errors


class EditError(ValueError):
    pass


def _indent(line: str) -> str:
    return line[: len(line) - len(line.lstrip())]


def _reindent(r_lines: list[str], search_first: str, file_first: str) -> list[str]:
    old, new = _indent(search_first), _indent(file_first)
    if old == new:
        return r_lines
    out = []
    for line in r_lines:
        out.append(new + line[len(old) :] if line.startswith(old) else line)
    return out


def _closest_hint(lines: list[str], s_lines: list[str]) -> str:
    first = next((x.strip() for x in s_lines if x.strip()), "")
    if not first:
        return ""
    stripped = [x.strip() for x in lines]
    match = difflib.get_close_matches(first, stripped, n=1, cutoff=0.6)
    if not match:
        return " Re-read the file and copy the lines exactly."
    idx = stripped.index(match[0])
    window = "\n".join(lines[max(0, idx - 2) : idx + 4])
    return f" The closest lines in the file are:\n{window}\nCopy the SEARCH lines exactly from the file."
