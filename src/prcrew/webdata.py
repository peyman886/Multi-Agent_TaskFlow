"""Export run artefacts into `web/data/` (JSON the Next.js dashboard reads at build time).

Only derived, non-secret data leaves `runs/`: results, oracle scores, trimmed traces, patches and PR text.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from prcrew.context.codegraph import CodeGraph
from prcrew.settings import Settings, load_yaml

_TITLE = re.compile(r"^#\s*(?:ISSUE-\d+:\s*)?(.+)$", re.MULTILINE)
_SKIP_EVENTS = {"node_start"}  # node_end carries the same span with its duration


def _read_json(path: Path) -> dict[str, Any] | None:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def _events(trace: Path) -> list[dict[str, Any]]:
    out = []
    for line in trace.read_text(encoding="utf-8").splitlines():
        e = json.loads(line)
        if e["kind"] in _SKIP_EVENTS:
            continue
        e.pop("ts", None)
        out.append(e)
    return out


def _group(run_dir: Path, runs_root: Path) -> str:
    rel = run_dir.relative_to(runs_root).parts
    return rel[1] if rel[0] == "experiments" else rel[0]  # experiment name, or smoke/adhoc


class WebDataExporter:
    def __init__(self, settings: Settings) -> None:
        self.s = settings
        self.out = settings.web_data_dir

    def export(self) -> dict[str, int]:
        (self.out / "runs").mkdir(parents=True, exist_ok=True)
        index = [self._export_run(d) for d in self._run_dirs()]
        index.sort(key=lambda r: r["started_at"], reverse=True)
        self._write("runs.json", index)
        self._write("meta.json", self._meta())
        self._write("codegraph.json", CodeGraph.build(self.s.target_repo).to_json())
        exp_dir = self.s.runs_dir / "experiments"
        for summary in exp_dir.glob("*/summary.json"):
            self._write(f"experiments/{summary.parent.name}.json", _read_json(summary))
        return {"runs": len(index), "experiments": len(list((self.out / "experiments").glob("*.json")))}

    # ------------------------------------------------------------------ runs
    def _run_dirs(self) -> list[Path]:
        return sorted(p.parent for p in self.s.runs_dir.rglob("result.json") if (p.parent / "trace.jsonl").exists())

    def _export_run(self, run_dir: Path) -> dict[str, Any]:
        result = _read_json(run_dir / "result.json") or {}
        ev = _read_json(run_dir / "eval.json")
        group = _group(run_dir, self.s.runs_dir)
        detail = {
            "group": group,
            "result": result,
            "eval": ev,
            "events": _events(run_dir / "trace.jsonl"),
            "patch": (run_dir / "changes.patch").read_text(encoding="utf-8")
            if (run_dir / "changes.patch").exists()
            else "",
            "pr": (run_dir / "pr.md").read_text(encoding="utf-8") if (run_dir / "pr.md").exists() else "",
        }
        self._write(f"runs/{result['run_id']}.json", detail)
        total = result.get("total", {})
        return {
            "id": result["run_id"],
            "group": group,
            "issue": result["issue_id"],
            "crew": result["crew"],
            "profile": result["profile"],
            "status": result["status"],
            "level": ev["level"] if ev else None,
            "L": [ev[k] for k in ("L1", "L2", "L3", "L4")] if ev else None,
            "attempts": result.get("n_attempts", 0),
            "tokens": total.get("prompt_tokens", 0) + total.get("completion_tokens", 0),
            "llm_calls": total.get("llm_calls", 0),
            "tool_calls": total.get("tool_calls", 0),
            "cost_usd": total.get("cost_usd", 0.0),
            "seconds": result.get("seconds", 0.0),
            "guardrails": result.get("guardrails_triggered", 0),
            "started_at": result.get("started_at", ""),
        }

    # ------------------------------------------------------------------ meta
    def _meta(self) -> dict[str, Any]:
        issues_cfg = load_yaml(self.s.config_dir / "issues.yaml")["issues"]
        issues = []
        for n, cfg in issues_cfg.items():
            text = (self.s.issues_dir / cfg["file"]).read_text(encoding="utf-8")
            m = _TITLE.search(text)
            issues.append(
                {
                    "id": n,
                    "title": m.group(1).strip() if m else cfg["file"],
                    "difficulty": cfg["difficulty"],
                    "gold_files": cfg["gold_files"],
                    "graph_terms": self._graph_terms(n),
                }
            )
        profiles = load_yaml(self.s.config_dir / "llm_profiles.yaml")["profiles"]
        crews = load_yaml(self.s.config_dir / "crews.yaml")
        experiments = [load_yaml(p) for p in sorted((self.s.config_dir / "experiments").glob("*.yaml"))]
        return {
            "issues": issues,
            "profiles": {
                k: {f: v.get(f) for f in ("description", "model", "local", "context_window", "pricing")}
                for k, v in profiles.items()
            },
            "crews": crews,
            "experiments": experiments,
            "repo": self.s.crew_github_repo,
        }

    def _graph_terms(self, issue_id: int) -> str:
        """The terms a real team run sent to graph_context for this issue (for the graph page's presets)."""
        for run_dir in self._run_dirs():
            result = _read_json(run_dir / "result.json") or {}
            if result.get("issue_id") != issue_id or result.get("crew") != "team":
                continue
            for e in _events(run_dir / "trace.jsonl"):
                if e.get("kind") == "tool_call" and e.get("tool") == "graph_context":
                    return "\n".join(e.get("args", {}).get("terms", []))
        return ""

    def _write(self, rel: str, data: Any) -> None:
        path = self.out / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        text = json.dumps(data, ensure_ascii=False, default=str)
        # The site is public: show paths relative to the project, never the local machine's layout.
        root = str(self.s.root.resolve())
        for variant in (root.replace("\\", "\\\\"), root.replace("\\", "/"), root):
            text = text.replace(variant, ".")
        path.write_text(text, encoding="utf-8")
