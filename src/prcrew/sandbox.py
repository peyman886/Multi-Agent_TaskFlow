"""Docker sandbox: the only place where agent-modified code is ever executed."""

from __future__ import annotations

import re
import subprocess
import time
import uuid
from dataclasses import dataclass
from pathlib import Path

from prcrew.domain import TestReport

_SUMMARY_COUNTS = re.compile(r"(\d+) (passed|failed|errors?|skipped|xfailed|xpassed)")
_SHORT_SUMMARY = re.compile(r"^(FAILED|ERROR) (\S+)", re.MULTILINE)


@dataclass(frozen=True)
class Mount:
    host: Path
    container: str


class DockerSandbox:
    """Runs pytest in a throw-away container: no network, read-only code, CPU/RAM/pids caps."""

    def __init__(self, image: str = "pr-crew-sandbox", timeout_s: int = 180) -> None:
        self.image = image
        self.timeout_s = timeout_s

    # ------------------------------------------------------------------ high-level entry points
    def run_workspace_tests(self, workspace: Path, targets: list[str] | None = None) -> TestReport:
        """Public tests (+ the crew's regression test) of a workspace mounted read-only at /workspace."""
        return self._pytest(
            mounts=[Mount(workspace, "/workspace")],
            workdir="/workspace",
            pythonpath="/workspace/src",
            targets=targets or ["tests"],
        )

    def run_hidden_tests(self, workspace: Path, hidden_dir: Path, test_file: str) -> TestReport:
        """Evaluator only: hidden oracle tests next to the workspace, both read-only."""
        return self._pytest(
            mounts=[Mount(workspace, "/eval/target_repo"), Mount(hidden_dir, "/eval/hidden_tests")],
            workdir="/eval",
            pythonpath="/eval/target_repo/src",
            targets=[f"hidden_tests/{test_file}"],
        )

    def image_exists(self) -> bool:
        proc = subprocess.run(["docker", "image", "inspect", self.image], capture_output=True, check=False)
        return proc.returncode == 0

    # ------------------------------------------------------------------ internals
    def command(self, mounts: list[Mount], workdir: str, pythonpath: str, targets: list[str], name: str) -> list[str]:
        cmd = [
            "docker",
            "run",
            "--rm",
            "--name",
            name,
            "--network=none",
            "--memory=512m",
            "--cpus=1",
            "--pids-limit=256",
            "--read-only",
            "--tmpfs",
            "/tmp:rw,size=64m",
            "--cap-drop=ALL",
            "--security-opt",
            "no-new-privileges",
            "-e",
            "PYTHONDONTWRITEBYTECODE=1",
            "-e",
            f"PYTHONPATH={pythonpath}",
            "-w",
            workdir,
        ]
        for m in mounts:
            cmd += ["-v", f"{m.host.resolve()}:{m.container}:ro"]
        cmd += [
            self.image,
            "python",
            "-m",
            "pytest",
            "-q",
            "-p",
            "no:cacheprovider",
            "-rfE",
            "--tb=short",
            "--no-header",
            "--color=no",
            *targets,
        ]
        return cmd

    def _pytest(self, mounts: list[Mount], workdir: str, pythonpath: str, targets: list[str]) -> TestReport:
        name = f"prcrew-sbx-{uuid.uuid4().hex[:10]}"
        cmd = self.command(mounts, workdir, pythonpath, targets, name)
        started = time.perf_counter()
        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=self.timeout_s,
                check=False,
            )
        except subprocess.TimeoutExpired:
            subprocess.run(["docker", "kill", name], capture_output=True, check=False)
            return TestReport(
                exit_code=-1,
                timed_out=True,
                summary=f"pytest timed out after {self.timeout_s}s",
                duration_s=time.perf_counter() - started,
            )
        output = (proc.stdout or "") + (proc.stderr or "")
        return parse_pytest_output(output, proc.returncode, time.perf_counter() - started)


def parse_pytest_output(output: str, exit_code: int, duration_s: float = 0.0) -> TestReport:
    counts = {"passed": 0, "failed": 0, "errors": 0}
    tail = "\n".join(output.strip().splitlines()[-3:])
    for n, label in _SUMMARY_COUNTS.findall(tail):
        key = "errors" if label.startswith("error") else label
        if key in counts:
            counts[key] = int(n)
    failing = sorted(set(m[1] for m in _SHORT_SUMMARY.findall(output)))
    return TestReport(
        passed=counts["passed"],
        failed=counts["failed"],
        errors=counts["errors"],
        exit_code=exit_code,
        failing_tests=failing,
        summary=compress_output(output),
        duration_s=round(duration_s, 2),
    )


def compress_output(output: str, head: int = 2600, tail: int = 1400) -> str:
    """Keep the start of the failure section and the summary — enough for the coder, cheap in tokens."""
    text = output.strip()
    if len(text) <= head + tail:
        return text
    return f"{text[:head]}\n... [{len(text) - head - tail} chars of pytest output elided] ...\n{text[-tail:]}"
