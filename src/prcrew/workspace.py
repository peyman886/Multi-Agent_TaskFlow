"""Per-run workspace: an isolated copy of target_repo with its own git baseline."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from prcrew.guardrails import PathPolicy

_IGNORE = shutil.ignore_patterns(".git", "__pycache__", ".pytest_cache", ".ruff_cache", "*.pyc", "debug_token.txt")
_GIT_NAME = "PR Crew"
_GIT_EMAIL = "pr-crew@users.noreply.github.com"


class Workspace:
    """A throw-away clone of the target repository. Agents only ever touch this copy."""

    BASE_BRANCH = "main"

    def __init__(self, root: Path) -> None:
        self.root = root

    @classmethod
    def create(cls, source: Path, dest: Path) -> Workspace:
        if dest.exists():
            shutil.rmtree(dest, onexc=_force_remove)
        shutil.copytree(source, dest, ignore=_IGNORE)
        ws = cls(dest)
        ws.git("init", "-q", "-b", cls.BASE_BRANCH)
        ws.git("config", "core.autocrlf", "false")
        ws.git("config", "user.name", _GIT_NAME)   # also used by mcp-server-git commits
        ws.git("config", "user.email", _GIT_EMAIL)
        ws.git("add", "-A")
        ws.git("commit", "-q", "-m", "chore: baseline TaskFlow v0.3.1")
        return ws

    # ------------------------------------------------------------------ git helpers (host side)
    def git(self, *args: str) -> str:
        proc = subprocess.run(
            ["git", *args], cwd=self.root, capture_output=True, text=True, encoding="utf-8", check=False
        )
        if proc.returncode != 0:
            raise RuntimeError(f"git {' '.join(args)} failed: {proc.stderr.strip()}")
        return proc.stdout

    def diff_vs_base(self) -> str:
        """Diff of the working tree (tracked + untracked) against the baseline commit."""
        self.git("add", "-A", "--intent-to-add")
        return self.git("diff", self.BASE_BRANCH, "--", ".")

    def changed_vs_base(self) -> list[str]:
        """Files that differ from the baseline commit (committed on a crew branch or not)."""
        self.git("add", "-A", "--intent-to-add")
        return sorted(x.strip() for x in self.git("diff", "--name-only", self.BASE_BRANCH).splitlines() if x.strip())

    def changed_files(self) -> list[str]:
        out = self.git("status", "--porcelain", "--untracked-files=all")
        files = []
        for line in out.splitlines():
            path = line[3:].strip().strip('"')
            if " -> " in path:
                path = path.split(" -> ", 1)[1]
            files.append(path.replace("\\", "/"))
        return sorted(files)

    # ------------------------------------------------------------------ file access for the orchestrator
    def read(self, rel: str, policy: PathPolicy | None = None) -> str:
        policy = policy or PathPolicy()
        rel = policy.normalize(rel)
        if not policy.can_read(rel):
            raise PermissionError(f"read denied: {rel}")
        return (self.root / rel).read_text(encoding="utf-8").replace("\r\n", "\n")

    def exists(self, rel: str) -> bool:
        return (self.root / PathPolicy.normalize(rel)).is_file()

    def python_files(self, sub: str = "src") -> list[str]:
        base = self.root / sub
        return sorted(p.relative_to(self.root).as_posix() for p in base.rglob("*.py") if "__pycache__" not in p.parts)


def _force_remove(func, path, _exc) -> None:  # pragma: no cover - Windows read-only .git objects
    import os
    import stat

    os.chmod(path, stat.S_IWRITE)
    func(path)
