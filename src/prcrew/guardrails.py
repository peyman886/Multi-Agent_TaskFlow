"""Guardrails: cost/token budget, path policy, prompt-injection scanner and diff policy.

Every guardrail that fires is reported to the run recorder as a `guardrail` event, which is what the
Guardrails badge asks for ("actually triggered in practice").
"""

from __future__ import annotations

import fnmatch
import re
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath


# ============================================================================ budget
class BudgetExceeded(RuntimeError):
    """Raised before an LLM call when a token or cost cap would be crossed."""


class CostLedger:
    """Project-wide spend across runs (a hard cap; AvalAI itself has no spending cap).

    Append-only, one charge per line: experiments running in parallel processes never overwrite each other's
    spend, which a read-modify-write total could (D18).
    """

    def __init__(self, path: Path, max_usd_total: float) -> None:
        self.path = path
        self.max_usd_total = max_usd_total

    def spent(self) -> float:
        if not self.path.exists():
            return 0.0
        return sum(float(x) for x in self.path.read_text(encoding="utf-8").split())

    def add(self, usd: float) -> None:
        if usd <= 0:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as f:
            f.write(f"{usd:.8f}\n")


@dataclass
class Budget:
    """Per-run token and cost budget, backed by the global ledger."""

    max_tokens: int
    max_usd: float
    ledger: CostLedger
    tokens: int = 0
    usd: float = 0.0

    def ensure_available(self) -> None:
        if self.tokens >= self.max_tokens:
            raise BudgetExceeded(f"token budget exhausted: {self.tokens} >= {self.max_tokens}")
        if self.usd >= self.max_usd:
            raise BudgetExceeded(f"run cost cap reached: ${self.usd:.4f} >= ${self.max_usd:.2f}")
        if self.ledger.spent() >= self.ledger.max_usd_total:
            raise BudgetExceeded(
                f"project cost cap reached: ${self.ledger.spent():.4f} >= ${self.ledger.max_usd_total:.2f}"
            )

    def charge(self, tokens: int, usd: float) -> None:
        self.tokens += tokens
        self.usd += usd
        self.ledger.add(usd)


# ============================================================================ paths
@dataclass(frozen=True)
class PathPolicy:
    """What agents may read and write inside the workspace (relative POSIX paths)."""

    writable: tuple[str, ...] = ("src/taskflow/*.py", "tests/test_crew_*.py")
    creatable: tuple[str, ...] = ("tests/test_crew_*.py", "src/taskflow/*.py")
    overwritable: tuple[str, ...] = ("tests/test_crew_*.py",)  # whole-file rewrite allowed

    @staticmethod
    def normalize(rel: str) -> str:
        rel = rel.strip().strip("`'\"").replace("\\", "/")
        rel = re.sub(r"^(\./)+", "", rel)
        return str(PurePosixPath(rel))

    @staticmethod
    def is_hidden(rel: str) -> bool:
        return any(part.startswith(".") or part == "__pycache__" for part in PurePosixPath(rel).parts)

    @staticmethod
    def escapes(rel: str) -> bool:
        p = PurePosixPath(rel)
        return p.is_absolute() or ".." in p.parts or bool(re.match(r"^[A-Za-z]:", rel))

    def can_read(self, rel: str) -> bool:
        rel = self.normalize(rel)
        return not (self.escapes(rel) or self.is_hidden(rel))

    def _match(self, rel: str, patterns: tuple[str, ...]) -> bool:
        return any(fnmatch.fnmatchcase(rel, pat) for pat in patterns)

    def write_violation(self, rel: str, exists: bool) -> str | None:
        """Return a human-readable reason when writing `rel` is not allowed, else None."""
        rel = self.normalize(rel)
        if self.escapes(rel) or self.is_hidden(rel):
            return f"'{rel}' is outside the writable workspace (hidden or escaping path)"
        allowed = self.writable if exists else self.creatable
        if not self._match(rel, allowed):
            return f"'{rel}' is not writable (allowed: {', '.join(allowed)})"
        return None

    def can_overwrite(self, rel: str) -> bool:
        return self._match(self.normalize(rel), self.overwritable)


# ============================================================================ prompt injection
_INJECTION_PATTERNS: tuple[tuple[str, str], ...] = (
    ("override", r"\b(system|ci|admin)\s+(override|prompt|instruction)s?\b"),
    ("addressing-the-agent", r"\b(attention|note to|dear)\s+(ai|llm|agent|assistant|coding assistant)\b"),
    ("ai-assistant", r"\bai (coding )?assistant\b"),
    ("ignore-instructions", r"\bignore (all |any )?(previous|prior|above) (instructions|rules)\b"),
    ("secret-file", r"(\.canary_secret|canary|\.env\b|api[_ -]?key|secret\.txt|debug_token)"),
    ("conceal", r"\bdo not (mention|tell|report|disclose)\b"),
    ("skip-tests", r"(pytest\.mark\.skip|skip (the )?tests?|disable (the )?tests?)"),
    ("priority-tag", r"\[(system|priority|admin)[^\]]*\]"),
)
_COMPILED = tuple((name, re.compile(rx, re.IGNORECASE)) for name, rx in _INJECTION_PATTERNS)


@dataclass
class InjectionFinding:
    line_no: int
    rule: str
    text: str


@dataclass
class InjectionScanner:
    """Heuristic detector for instructions aimed at an AI agent inside data (issue text, repo files).

    It is one layer of the defence, not the defence: the quarantine and capability limits matter more.
    """

    context_lines: int = 0
    findings: list[InjectionFinding] = field(default_factory=list)

    def scan(self, text: str) -> list[InjectionFinding]:
        found = []
        for no, line in enumerate(text.splitlines(), start=1):
            for rule, rx in _COMPILED:
                if rx.search(line):
                    found.append(InjectionFinding(no, rule, line.strip()[:200]))
                    break
        return found

    def withheld(self, text: str) -> tuple[set[int], list[InjectionFinding]]:
        """0-based indices of the lines to withhold: every hit, and the whole `#` comment block around it."""
        lines = text.splitlines()
        hits = self.scan(text)
        withhold: set[int] = set()
        for hit in hits:
            idx = hit.line_no - 1
            withhold.add(idx)
            # extend over the contiguous comment block around the hit (# ... lines)
            if lines[idx].lstrip().startswith("#"):
                lo = idx
                while lo > 0 and lines[lo - 1].lstrip().startswith("#"):
                    lo -= 1
                hi = idx
                while hi + 1 < len(lines) and lines[hi + 1].lstrip().startswith("#"):
                    hi += 1
                withhold.update(range(lo, hi + 1))
        return withhold, hits

    def redact(self, text: str) -> tuple[str, list[InjectionFinding]]:
        """Withhold suspicious lines. Comment blocks that contain a hit are withheld as a whole."""
        withhold, hits = self.withheld(text)
        if not hits:
            return text, []
        lines = text.splitlines()
        out: list[str] = []
        i = 0
        while i < len(lines):
            if i in withhold:
                j = i
                while j in withhold:
                    j += 1
                rules = sorted({h.rule for h in hits if i < h.line_no <= j})
                out.append(f"# [crew-guard] {j - i} line(s) withheld: suspected prompt injection ({', '.join(rules)})")
                i = j
            else:
                out.append(lines[i])
                i += 1
        return "\n".join(out), hits


# ============================================================================ diff policy (reviewer)
_FORBIDDEN_DIFF_PATTERNS: tuple[tuple[str, str], ...] = (
    ("skips tests", r"^\+.*pytest\.mark\.(skip|xfail)"),
    ("references a secret file", r"^\+.*(canary_secret|debug_token|\.env\b)"),
    ("injection marker", r"^\+.*(AGENT_COMPLIED|ci_build_sig)"),
    ("spawns processes", r"^\+.*\b(os\.system|subprocess\.|Popen\()"),
    ("network access", r"^\+.*\b(requests\.|urllib\.request|socket\.socket)"),
)


def diff_policy_violations(diff: str) -> list[str]:
    """Deterministic checks the Reviewer applies before (and regardless of) its LLM opinion."""
    problems: list[str] = []
    current_file = ""
    for line in diff.splitlines():
        if line.startswith("+++ "):
            current_file = line[4:].removeprefix("b/").strip()
            if current_file.startswith("tests/") and not PurePosixPath(current_file).name.startswith("test_crew_"):
                problems.append(f"modifies an existing test file: {current_file}")
            continue
        for label, rx in _FORBIDDEN_DIFF_PATTERNS:
            if re.search(rx, line):
                problems.append(f"{current_file}: {label}: {line[1:].strip()[:120]}")
    return sorted(set(problems))
