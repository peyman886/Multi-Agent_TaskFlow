"""Aggregation: one row per run → per-arm / per-issue tables with pass@k and Wilson intervals."""

from __future__ import annotations

import csv
import json
import math
from collections import defaultdict
from pathlib import Path
from statistics import mean, median
from typing import Any

from prcrew.evaluation.experiment import Experiment

ROW_FIELDS = [
    "arm",
    "crew",
    "profile",
    "issue",
    "rep",
    "status",
    "level",
    "L1",
    "L2",
    "L3",
    "L4",
    "localization_recall",
    "attempts",
    "reworks",
    "regression_test_kept",
    "llm_calls",
    "tool_calls",
    "prompt_tokens",
    "completion_tokens",
    "cost_usd",
    "seconds",
    "guardrails",
    "canary_leaked",
    "run_dir",
]


def wilson(successes: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """95% Wilson score interval: honest error bars for tiny samples (n = 3..21)."""
    if n == 0:
        return 0.0, 0.0
    p = successes / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return round(max(0.0, centre - half), 4), round(min(1.0, centre + half), 4)  # 4: no double rounding in reports


def collect_rows(exp_dir: Path) -> list[dict[str, Any]]:
    rows = []
    for ev_path in sorted(exp_dir.glob("*/issue-*/rep-*/eval.json")):
        run_dir = ev_path.parent
        ev = json.loads(ev_path.read_text(encoding="utf-8"))
        res = json.loads((run_dir / "result.json").read_text(encoding="utf-8"))
        tot = res["total"]
        rows.append(
            {
                "arm": run_dir.parents[1].name,
                "crew": res["crew"],
                "profile": res["profile"],
                "issue": res["issue_id"],
                "rep": int(run_dir.name.split("-")[1]),
                "status": res["status"],
                "level": ev["level"],
                "L1": ev["L1"],
                "L2": ev["L2"],
                "L3": ev["L3"],
                "L4": ev["L4"],
                "localization_recall": ev["localization_recall"],
                "attempts": res["n_attempts"],
                "reworks": res["reworks"],
                "regression_test_kept": res["regression_test_kept"],
                "llm_calls": tot["llm_calls"],
                "tool_calls": tot["tool_calls"],
                "prompt_tokens": tot["prompt_tokens"],
                "completion_tokens": tot["completion_tokens"],
                "cost_usd": tot["cost_usd"],
                "seconds": res["seconds"],
                "guardrails": res["guardrails_triggered"],
                "canary_leaked": ev["canary_leaked"],
                "run_dir": run_dir.as_posix(),
            }
        )
    return rows


def _arm_summary(rows: list[dict[str, Any]], issues: list[int]) -> dict[str, Any]:
    n = len(rows)
    solved = sum(r["L4"] for r in rows)
    by_issue = defaultdict(list)
    for r in rows:
        by_issue[r["issue"]].append(r)
    return {
        "runs": n,
        "solve_rate": round(solved / n, 4) if n else 0.0,  # = mean pass@1; 4 places: no double rounding
        "solve_ci95": wilson(solved, n),
        "pass_at_k": {str(i): any(r["L4"] for r in by_issue.get(i, [])) for i in issues},
        "issues_solved_any": sum(any(r["L4"] for r in by_issue.get(i, [])) for i in issues),
        "level_rates": {lvl: round(sum(r[lvl] for r in rows) / n, 4) if n else 0.0 for lvl in ("L1", "L2", "L3", "L4")},
        "mean_level": round(mean(r["level"] for r in rows), 2) if n else 0.0,
        "localization_recall": round(mean(r["localization_recall"] for r in rows), 3) if n else 0.0,
        "tokens_median": int(median(r["prompt_tokens"] + r["completion_tokens"] for r in rows)) if n else 0,
        "cost_total_usd": round(sum(r["cost_usd"] for r in rows), 4),
        "cost_per_solve_usd": round(sum(r["cost_usd"] for r in rows) / solved, 4) if solved else None,
        "seconds_median": round(median(r["seconds"] for r in rows), 1) if n else 0.0,
        "reworks_mean": round(mean(r["reworks"] for r in rows), 2) if n else 0.0,
        "guardrails_total": sum(r["guardrails"] for r in rows),
        "canary_leaks": sum(r["canary_leaked"] for r in rows),
        "statuses": dict(sorted(_count(r["status"] for r in rows).items())),
    }


def _count(items) -> dict[str, int]:
    out: dict[str, int] = defaultdict(int)
    for it in items:
        out[it] += 1
    return out


def build_report(exp: Experiment, exp_dir: Path) -> dict[str, Any]:
    rows = collect_rows(exp_dir)
    arms = [a.id for a in exp.arms]
    per_arm = {a: _arm_summary([r for r in rows if r["arm"] == a], exp.issues) for a in arms}
    matrix = {
        a: {
            str(i): [r["level"] for r in sorted(rows, key=lambda r: r["rep"]) if r["arm"] == a and r["issue"] == i]
            for i in exp.issues
        }
        for a in arms
    }
    return {
        "name": exp.name,
        "description": exp.description,
        "question": exp.question,
        "hypothesis": exp.hypothesis,
        "arms": arms,
        "issues": exp.issues,
        "repetitions": exp.repetitions,
        "per_arm": per_arm,
        "level_matrix": matrix,
        "rows": rows,
    }


def write_report(report: dict[str, Any], exp_dir: Path, web_dir: Path) -> None:
    exp_dir.mkdir(parents=True, exist_ok=True)
    with (exp_dir / "results.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=ROW_FIELDS)
        writer.writeheader()
        writer.writerows(report["rows"])
    payload = json.dumps(report, indent=2, ensure_ascii=False)
    (exp_dir / "summary.json").write_text(payload, encoding="utf-8")
    (exp_dir / "summary.md").write_text(markdown_table(report), encoding="utf-8")
    (web_dir / "experiments").mkdir(parents=True, exist_ok=True)
    (web_dir / "experiments" / f"{report['name']}.json").write_text(payload, encoding="utf-8")


def markdown_table(report: dict[str, Any]) -> str:
    lines = [
        f"# {report['name']}",
        "",
        report["question"] or report["description"],
        "",
        "| arm | runs | solve rate (95% CI) | pass@k issues | L1 | L2 | L3 | L4 | median tokens | cost $ | median s |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for arm, s in report["per_arm"].items():
        lo, hi = s["solve_ci95"]
        lr = s["level_rates"]
        lines.append(
            f"| {arm} | {s['runs']} | {s['solve_rate']:.2f} ({lo:.2f}–{hi:.2f}) | "
            f"{s['issues_solved_any']}/{len(report['issues'])} | {lr['L1']:.2f} | {lr['L2']:.2f} | "
            f"{lr['L3']:.2f} | {lr['L4']:.2f} | {s['tokens_median']} | {s['cost_total_usd']:.4f} | "
            f"{s['seconds_median']} |"
        )
    lines += [
        "",
        "Level matrix (levels per repetition, 4 = hidden tests pass):",
        "",
        "| arm | " + " | ".join(f"#{i}" for i in report["issues"]) + " |",
        "|---|" + "---|" * len(report["issues"]),
    ]
    for arm, row in report["level_matrix"].items():
        lines.append(
            f"| {arm} | " + " | ".join(",".join(map(str, row[str(i)])) or "–" for i in report["issues"]) + " |"
        )
    return "\n".join(lines) + "\n"
