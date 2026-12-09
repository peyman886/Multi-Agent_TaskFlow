"""Single-agent baseline as a (tiny) LangGraph: solo → final_check → publish → finalize."""

from __future__ import annotations

import json

from langgraph.graph import END, START, StateGraph

from prcrew.agents.base import AgentOutputError, AgentRuntime
from prcrew.agents.solo import SoloAgent
from prcrew.domain import Attempt, IssueSpec, RunStatus, TestReport
from prcrew.editing import PatchApplier
from prcrew.guardrails import BudgetExceeded, PathPolicy
from prcrew.orchestration.config import CrewConfig
from prcrew.orchestration.state import CrewState
from prcrew.publishing import Publisher
from prcrew.workspace import Workspace


class SoloCrew:
    def __init__(
        self,
        cfg: CrewConfig,
        agent: SoloAgent,
        runtime: AgentRuntime,
        workspace: Workspace,
        publisher: Publisher,
        issue_id: int,
    ) -> None:
        self.cfg = cfg
        self.agent = agent
        self.rt = runtime
        self.ws = workspace
        self.publisher = publisher
        self.issue_id = issue_id

    def build(self) -> StateGraph:
        g = StateGraph(CrewState)
        g.add_node("solo", self.solo)
        g.add_node("final_check", self.final_check)
        g.add_node("publish", self.publish)
        g.add_node("finalize", self.finalize)
        g.add_edge(START, "solo")
        g.add_conditional_edges(
            "solo", lambda s: "finalize" if s.get("status") else "final_check", ["final_check", "finalize"]
        )
        g.add_conditional_edges(
            "final_check",
            lambda s: "publish" if s["last_tests"].ok and s.get("edited_files") else "finalize",
            ["publish", "finalize"],
        )
        g.add_edge("publish", "finalize")
        g.add_edge("finalize", END)
        return g

    async def solo(self, s: CrewState) -> dict:
        with self.rt.recorder.node("solo", "solo"):
            try:
                result = await self.agent.run(
                    s["issue_text"],
                    PatchApplier(self.ws.root, PathPolicy()),
                    self.cfg.solo_max_steps,
                    self.cfg.keep_tool_results,
                )
            except BudgetExceeded as exc:
                self.rt.recorder.guardrail("solo", "budget", str(exc), "run stopped")
                return {"status": RunStatus.BUDGET_EXCEEDED, "error": str(exc), "edited_files": self.ws.changed_files()}
            except AgentOutputError as exc:
                return {"status": RunStatus.ERROR, "error": str(exc)}
            return {
                "solo_summary": result.summary,
                "edited_files": result.edited_files,
                "attempts": [
                    Attempt(
                        number=1,
                        changed_files=result.edited_files,
                        outcome="accepted" if result.edited_files else "apply_failed",
                    )
                ],
            }

    async def final_check(self, s: CrewState) -> dict:
        with self.rt.recorder.node("tester", "final_check"):
            raw = await self.rt.hub.call("tester", "run_tests", {"targets": ["tests"]})
            try:
                report = TestReport.model_validate(json.loads(raw))
            except ValueError:
                report = TestReport(exit_code=-1, summary=raw[:1000])
            self.rt.recorder.event(
                "test_report",
                "tester",
                targets=["tests"],
                ok=report.ok,
                passed=report.passed,
                failed=report.failed,
                errors=report.errors,
                failing=report.failing_tests[:10],
            )
            return {"last_tests": report}

    async def publish(self, s: CrewState) -> dict:
        with self.rt.recorder.node("publisher", "publish"):
            spec = IssueSpec(
                title=f"ISSUE-{self.issue_id:02d}",
                kind="bug",
                summary=s.get("solo_summary") or "Fix by the solo agent.",
            )
            return {"branch": await self.publisher.commit_branch(self.issue_id, spec, None)}

    async def finalize(self, s: CrewState) -> dict:
        if s.get("status"):
            status = s["status"]
        elif s.get("branch"):
            status = RunStatus.PUBLISHED
        elif not s.get("edited_files"):
            status = RunStatus.NO_PATCH
        else:
            status = RunStatus.TESTS_FAILING
        self.rt.recorder.event("finalize", "orchestrator", status=str(status), error=s.get("error", ""))
        return {"status": status}
