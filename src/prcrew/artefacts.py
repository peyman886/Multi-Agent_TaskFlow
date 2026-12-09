"""Submission artefacts: copy every run's trace, result, evaluation, patch and MCP audit log into traces/.

Workspaces (full repo copies) are left out. Absolute local paths are replaced by "." because the folder is
committed to a public repository.
"""

from __future__ import annotations

import shutil
from pathlib import Path

from prcrew.settings import Settings

RUN_FILES = ("trace.jsonl", "result.json", "eval.json", "changes.patch", "pr.md", "mcp_audit.jsonl")
EXPERIMENT_FILES = ("results.csv", "summary.json", "summary.md")


def scrub(text: str, root: Path) -> str:
    """Replace the project path with "." and the home folder (tracebacks name the Python install) with "~"."""
    # 4, 2 or 1 backslashes: JSON inside JSON (Phoenix span attributes), JSON, or plain text.
    for path, short in ((root.resolve(), "."), (Path.home(), "~")):
        for sep in ("\\\\\\\\", "\\\\", "/", "\\"):
            text = text.replace(str(path).replace("\\", sep), short)
    return text


def published_runs(runs_dir: Path) -> list[Path]:
    """Run folders that have a result and a trace, except anything under a folder starting with "_" (set aside)."""
    return sorted(
        p.parent
        for p in runs_dir.rglob("result.json")
        if (p.parent / "trace.jsonl").exists()
        and not any(part.startswith("_") for part in p.parent.relative_to(runs_dir).parts)
    )


def collect_run_artefacts(settings: Settings) -> int:
    """Mirror runs/<group>/.../<run> → traces/runs/<group>/.../<run> (small files only). Returns runs copied."""
    out_root = settings.traces_dir / "runs"
    if out_root.exists():
        shutil.rmtree(out_root)
    copied = 0
    for run_dir in published_runs(settings.runs_dir):
        dest = out_root / run_dir.relative_to(settings.runs_dir)
        dest.mkdir(parents=True, exist_ok=True)
        for name in RUN_FILES:
            src = run_dir / name
            if src.exists():
                (dest / name).write_text(scrub(src.read_text(encoding="utf-8"), settings.root), encoding="utf-8")
        copied += 1
    for summary in (settings.runs_dir / "experiments").glob("*/summary.json"):
        dest = settings.traces_dir / "experiments" / summary.parent.name
        dest.mkdir(parents=True, exist_ok=True)
        for name in EXPERIMENT_FILES:
            src = summary.parent / name
            if src.exists():
                (dest / name).write_text(scrub(src.read_text(encoding="utf-8"), settings.root), encoding="utf-8")
    for bench in settings.runs_dir.glob("bench-*.json"):  # scripts/bench_engine.py output (speed, VRAM)
        (settings.traces_dir / bench.name).write_text(bench.read_text(encoding="utf-8"), encoding="utf-8")
    return copied
