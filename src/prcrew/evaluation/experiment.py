"""Experiment runner (Little Scientist): arms × issues × repetitions, interleaved, resumable."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from prcrew.evaluation.oracle import Oracle
from prcrew.orchestration.runner import CrewRunner, RunRequest
from prcrew.settings import Settings, load_yaml


class Arm(BaseModel):
    crew: str
    profile: str

    @property
    def id(self) -> str:
        return f"{self.crew}@{self.profile}"


class Experiment(BaseModel):
    name: str
    description: str = ""
    question: str = ""
    hypothesis: str = ""  # written down BEFORE running (Little Scientist)
    arms: list[Arm]
    issues: list[int]
    repetitions: int = 3
    issue_note: str = ""  # appended to every issue text (e.g. a reporter's comment in an exposure test)

    @classmethod
    def load(cls, path: Path) -> Experiment:
        return cls.model_validate(load_yaml(path))

    def plan(self) -> list[tuple[int, int, Arm]]:
        """Interleave (rep → issue → arm) so drift (GPU heat, API load) does not hit one arm only."""
        return [
            (rep, issue, arm) for rep in range(1, self.repetitions + 1) for issue in self.issues for arm in self.arms
        ]


class ExperimentRunner:
    def __init__(
        self, settings: Settings, runner: CrewRunner, oracle: Oracle, log: Callable[[str], None] = print
    ) -> None:
        self.settings = settings
        self.runner = runner
        self.oracle = oracle
        self.log = log

    def run_dir(self, exp: Experiment, arm: Arm, issue: int, rep: int) -> Path:
        return self.settings.runs_dir / "experiments" / exp.name / arm.id / f"issue-{issue:02d}" / f"rep-{rep}"

    async def run(self, exp: Experiment, only_arm: str | None = None) -> list[dict[str, Any]]:
        evaluations = []
        plan = [p for p in exp.plan() if only_arm in (None, p[2].id)]
        for i, (rep, issue, arm) in enumerate(plan, start=1):
            rdir = self.run_dir(exp, arm, issue, rep)
            if (rdir / "eval.json").exists():
                evaluations.append(json.loads((rdir / "eval.json").read_text(encoding="utf-8")))
                continue
            self.log(f"[{i}/{len(plan)}] {arm.id} ISSUE-{issue:02d} rep {rep} ...")
            try:
                result = await self.runner.run(
                    RunRequest(
                        issue_id=issue,
                        crew=arm.crew,
                        profile=arm.profile,
                        run_dir=rdir,
                        issue_text=self.runner.issue_text(issue) + exp.issue_note if exp.issue_note else None,
                        seed=1000 + rep,
                        tags=[exp.name, arm.id, f"rep-{rep}"],
                    )
                )
                ev = self.oracle.evaluate(rdir)
            except Exception as exc:  # noqa: BLE001 - infrastructure failure: no eval.json, retried on resume
                self.log(f"    infrastructure error, will retry on resume: {type(exc).__name__}: {exc}")
                continue
            evaluations.append(ev)
            self.log(
                f"    status={result['status']} L1..L4={ev['L1']},{ev['L2']},{ev['L3']},{ev['L4']} "
                f"tokens={result['total']['prompt_tokens'] + result['total']['completion_tokens']} "
                f"cost=${result['total']['cost_usd']:.4f} {result['seconds']}s"
            )
        return evaluations
