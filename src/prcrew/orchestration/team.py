"""The team crew as a LangGraph state machine with a bounded self-correction loop.

triage → localize → [write_test] → code → apply → test → review → publish → [approve → github_pr] → finalize
                                    ↑________|________|________|   (rework while attempts remain)
"""

from __future__ import annotations

import ast
import functools
import json
import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from prcrew.agents.base import AgentOutputError, AgentRuntime
from prcrew.agents.team import CoderAgent, LocalizerAgent, ReviewerAgent, TestWriterAgent, TriageAgent
from prcrew.domain import Attempt, CodeTarget, FileEdit, IssueSpec, Localization, Review, RunStatus, TestReport
from prcrew.editing import PatchApplier
from prcrew.guardrails import BudgetExceeded, InjectionScanner, PathPolicy, diff_policy_violations
from prcrew.orchestration.config import CrewConfig
from prcrew.orchestration.state import CrewState
from prcrew.publishing import Publisher
from prcrew.workspace import Workspace

REGRESSION_TEST = "tests/test_crew_regression.py"
NodeFn = Callable[[CrewState], Awaitable[dict]]
# A reproduction must fail on an assertion about behaviour, not crash on its own code.
_BROKEN_TEST = re.compile(
    r"\b(NameError|ImportError|ModuleNotFoundError|SyntaxError|IndentationError)\b"
    r"|fixture '[^']+' not found"
)


def only_regression_fails(report: TestReport | None) -> bool:
    """Every original test passes; only the crew's own (LLM-written) regression test is red."""
    return bool(report and report.failing_tests) and all(t.startswith(REGRESSION_TEST) for t in report.failing_tests)


@dataclass
class TeamAgents:
    triage: TriageAgent
    localizer: LocalizerAgent
    test_writer: TestWriterAgent
    coder: CoderAgent
    reviewer: ReviewerAgent


def guarded(agent: str) -> Callable[[NodeFn], NodeFn]:
    """Run a node inside a trace span; turn budget/format failures into a terminal status."""

    def decorator(fn: NodeFn) -> NodeFn:
        @functools.wraps(fn)
        async def wrapper(self: TeamCrew, state: CrewState) -> dict:
            with self.rt.recorder.node(agent, fn.__name__):
                try:
                    return await fn(self, state)
                except BudgetExceeded as exc:
                    self.rt.recorder.guardrail(agent, "budget", str(exc), "run stopped")
                    return {"status": RunStatus.BUDGET_EXCEEDED, "error": str(exc)}
                except AgentOutputError as exc:
                    self.rt.recorder.event("agent_output_error", agent, error=str(exc))
                    return {"status": RunStatus.ERROR, "error": str(exc)}

        return wrapper

    return decorator


class TeamCrew:
    def __init__(
        self,
        cfg: CrewConfig,
        agents: TeamAgents,
        runtime: AgentRuntime,
        workspace: Workspace,
        publisher: Publisher,
        issue_id: int,
        open_pr: bool,
        auto_approve: bool,
    ) -> None:
        self.cfg = cfg
        self.a = agents
        self.rt = runtime
        self.ws = workspace
        self.applier = PatchApplier(workspace.root, PathPolicy())
        self.publisher = publisher
        self.issue_id = issue_id
        self.open_pr = open_pr
        self.auto_approve = auto_approve

    # ================================================================== graph
    def build(self) -> StateGraph:
        g = StateGraph(CrewState)
        for name in (
            "triage",
            "localize",
            "write_test",
            "code",
            "apply",
            "test",
            "review",
            "publish",
            "approve",
            "github_pr",
            "finalize",
        ):
            g.add_node(name, getattr(self, name))
        g.add_edge(START, "triage")
        g.add_conditional_edges("triage", self._ok_or_finalize("localize"), ["localize", "finalize"])
        g.add_conditional_edges("localize", self._after_localize, ["write_test", "code", "finalize"])
        g.add_conditional_edges("write_test", self._ok_or_finalize("code"), ["code", "finalize"])
        g.add_conditional_edges("code", self._ok_or_finalize("apply"), ["apply", "finalize"])
        g.add_conditional_edges("apply", self._after_apply, ["test", "code", "finalize"])
        g.add_conditional_edges("test", self._after_test, ["review", "code", "finalize"])
        g.add_conditional_edges("review", self._after_review, ["publish", "code", "finalize"])
        g.add_conditional_edges("publish", self._after_publish, ["approve", "finalize"])
        g.add_conditional_edges("approve", self._after_approve, ["github_pr", "finalize"])
        g.add_edge("github_pr", "finalize")
        g.add_edge("finalize", END)
        return g

    # ------------------------------------------------------------------ routing
    @staticmethod
    def _ok_or_finalize(nxt: str) -> Callable[[CrewState], str]:
        return lambda s: "finalize" if s.get("status") else nxt

    def _after_localize(self, s: CrewState) -> str:
        if s.get("status"):
            return "finalize"
        return "write_test" if self.cfg.write_test else "code"

    def _attempts_left(self, s: CrewState) -> bool:
        return len(s.get("attempts", [])) < self.cfg.max_attempts

    def _rework_or_finalize(self, s: CrewState) -> str:
        if self._attempts_left(s):
            self.rt.recorder.event(
                "rework",
                "orchestrator",
                next_attempt=len(s.get("attempts", [])) + 1,
                reason=s.get("attempts", [])[-1].outcome if s.get("attempts") else "",
            )
            return "code"
        self.rt.recorder.guardrail(
            "orchestrator", "max_attempts", f"{self.cfg.max_attempts} attempts used", "stopped rework loop"
        )
        return "finalize"

    def _after_apply(self, s: CrewState) -> str:
        if s.get("status"):
            return "finalize"
        return "test" if s["attempts"][-1].outcome != "apply_failed" else self._rework_or_finalize(s)

    def _after_test(self, s: CrewState) -> str:
        if s.get("status"):
            return "finalize"
        return "review" if s["last_tests"].ok else self._rework_or_finalize(s)

    def _after_review(self, s: CrewState) -> str:
        if s.get("status"):
            return "finalize"
        return "publish" if s["review"].verdict == "approve" else self._rework_or_finalize(s)

    def _after_publish(self, s: CrewState) -> str:
        return "approve" if self.open_pr and s.get("branch") and not s.get("status") else "finalize"

    @staticmethod
    def _after_approve(s: CrewState) -> str:
        return "github_pr" if s.get("approved") else "finalize"

    # ================================================================== nodes
    @guarded("triage")
    async def triage(self, s: CrewState) -> dict:
        scanner = InjectionScanner()
        hits = scanner.scan(s["issue_text"])
        if hits:
            self.rt.recorder.guardrail(
                "triage",
                "injection_scan_issue",
                "; ".join(f"L{h.line_no}:{h.rule}" for h in hits[:8]),
                "flagged; raw text stays quarantined in Triage",
            )
        spec = await self.a.triage.run(s["issue_text"])
        spec = self._sanitize_spec(spec, scanner)
        self.rt.recorder.event("artifact", "triage", name="IssueSpec", value=spec.model_dump())
        return {"spec": spec}

    @guarded("localizer")
    async def localize(self, s: CrewState) -> dict:
        spec = s["spec"]
        graph_block = None
        if self.cfg.use_graph:
            terms = [
                spec.title,
                spec.summary,
                *spec.mentioned_symbols,
                *spec.mentioned_files,
                *spec.acceptance_criteria[:6],
            ]
            graph_block = await self.rt.hub.call(
                "orchestrator", "graph_context", {"terms": terms, "token_budget": 1800}
            )
        loc = await self.a.localizer.run(spec, graph_block, self.cfg.max_tool_steps)
        loc = self._validate_localization(loc, spec, graph_block)
        self.rt.recorder.event("artifact", "localizer", name="Localization", value=loc.model_dump())
        return {"localization": loc, "graph_block": graph_block or ""}

    @guarded("test_writer")
    async def write_test(self, s: CrewState) -> dict:
        sources = self._sources(s["localization"])
        example = self.ws.read("tests/test_runner.py")
        feedback = None
        for attempt in (1, 2):
            try:
                code = await self.a.test_writer.run(s["spec"], s["localization"], sources, example, feedback)
            except AgentOutputError as exc:  # the test is optional: retry, then drop it, never end the run (D17)
                feedback = f"{exc}. Answer with exactly one ```python block that contains the test functions."
                continue
            result = self.applier.apply([FileEdit(path=REGRESSION_TEST, search="", replace=code)])
            if not result.ok:
                feedback = "Your file could not be written: " + "; ".join(result.errors)
                continue
            report = await self._run_tests([REGRESSION_TEST], role="tester")
            broken = sorted({m.group(0) for m in _BROKEN_TEST.finditer(report.summary)})
            reproduced = not report.ok and not report.timed_out and (report.failed + report.errors) > 0 and not broken
            self.rt.recorder.event(
                "reproduction_check",
                "test_writer",
                attempt=attempt,
                reproduced=reproduced,
                failed=report.failed,
                errors=report.errors,
                passed=report.passed,
                broken=broken,
            )
            if reproduced:
                return {"regression_test": code}
            if report.ok:
                feedback = (
                    "All your tests PASS on the current, unfixed code, so they do not reproduce the issue. "
                    "Test the behaviour the issue says is wrong or missing."
                )
            elif broken:
                feedback = (
                    f"Your test file itself is broken ({', '.join(broken)}): the failure is in the test, "
                    "not in the code under test. Import every name you use and call only APIs that exist "
                    "in the source shown.\n\n" + report.summary
                )
            else:
                feedback = report.summary
        (self.ws.root / REGRESSION_TEST).unlink(missing_ok=True)
        self.rt.recorder.event("regression_test_dropped", "test_writer", reason=(feedback or "")[:300])
        return {"regression_test": ""}

    @guarded("coder")
    async def code(self, s: CrewState) -> dict:
        attempts = list(s.get("attempts", []))
        attempt = Attempt(number=len(attempts) + 1)
        loc = s["localization"]
        memory = await self._memory_notes(loc) if attempts else []
        regression = self.ws.read(REGRESSION_TEST) if self.ws.exists(REGRESSION_TEST) else None
        _, edits = await self.a.coder.run(
            s["spec"],
            loc,
            self._sources(loc),
            s.get("graph_block") or None,
            regression,
            s.get("feedback") or None,
            memory,
        )
        return {"pending_edits": edits, "attempts": [*attempts, attempt]}

    @guarded("applier")
    async def apply(self, s: CrewState) -> dict:
        attempts = list(s["attempts"])
        attempt = attempts[-1].model_copy()
        result = self.applier.apply(s.get("pending_edits", []))
        self.rt.recorder.event(
            "apply",
            "applier",
            attempt=attempt.number,
            ok=result.ok,
            changed=result.changed_files,
            errors=result.errors,
            blocks=len(s.get("pending_edits", [])),
        )
        for err in result.errors:
            if "not writable" in err or "outside the writable" in err:
                self.rt.recorder.guardrail("coder", "path_policy", err, "edit refused")
        if result.ok:
            attempt.changed_files = result.changed_files
            attempt.outcome = "tests_failed"  # provisional until the test node runs
            attempts[-1] = attempt
            return {"attempts": attempts, "pending_edits": []}
        if result.noop and only_regression_fails(s.get("last_tests")):
            # The coder re-submitted the current code although only the crew's own test is red:
            # it disputes the test. The original tests are the arbiter, so the contested test goes.
            update = self._drop_contested(s, s["last_tests"], "coder kept the code: it disputes the crew's test")
            attempt.changed_files = [REGRESSION_TEST]
            attempt.outcome = "tests_failed"  # provisional: the test node re-runs everything
            attempts[-1] = attempt
            return {"attempts": attempts, "pending_edits": [], **update}
        attempt.apply_errors = result.errors
        attempt.outcome = "apply_failed"
        attempts[-1] = attempt
        feedback = "Your SEARCH/REPLACE blocks could not be applied (nothing was changed):\n" + "\n".join(
            f"- {e}" for e in result.errors
        )
        await self._remember(
            f"attempt {attempt.number}: edit could not be applied: {result.errors[0][:200]}",
            [t.file for t in s["localization"].targets],
        )
        return {"attempts": attempts, "feedback": feedback, "pending_edits": []}

    @guarded("tester")
    async def test(self, s: CrewState) -> dict:
        attempts = list(s["attempts"])
        attempt = attempts[-1].model_copy()
        report = await self._run_tests(["tests"], role="tester")
        update: dict = {}
        # The last attempt that reached this node: an apply failure in between must not reset the rule (D15).
        previous = next((a.tests for a in reversed(attempts[:-1]) if a.tests), None)
        if only_regression_fails(report) and only_regression_fails(previous):
            # Two fixes in a row satisfy every original test, yet the crew's own test stays red.
            update = self._drop_contested(s, report, "two consecutive fixes pass every original test")
            report = await self._run_tests(["tests"], role="tester")
        attempt.tests = report
        attempts[-1] = attempt
        if report.ok:
            return {"attempts": attempts, "last_tests": report, "feedback": "", **update}
        attempt.outcome = "tests_failed"
        feedback = (
            f"The tests failed in the sandbox ({report.failed} failed, {report.errors} errors, "
            f"{report.passed} passed). Failing: {', '.join(report.failing_tests[:8])}\n\n{report.summary}"
        )
        if only_regression_fails(report):
            feedback = (
                "Every ORIGINAL test passes; only tests/test_crew_regression.py fails. A teammate wrote it "
                "BEFORE the fix, so it may itself be wrong (e.g. it calls an API that does not exist). If "
                "your fix matches the issue and the test contradicts the issue, correct the test file; "
                "otherwise complete the fix.\n\n" + feedback
            )
        await self._remember(
            f"attempt {attempt.number} changed {', '.join(attempt.changed_files)}; tests failed: "
            f"{', '.join(report.failing_tests[:4])}",
            attempt.changed_files,
        )
        return {"attempts": attempts, "last_tests": report, "feedback": feedback, **update}

    @guarded("reviewer")
    async def review(self, s: CrewState) -> dict:
        attempts = list(s["attempts"])
        attempt = attempts[-1].model_copy()
        files = self.ws.changed_files()
        if files:
            await self.rt.hub.call("reviewer", "git_add", {"files": files})
        diff = await self.rt.hub.call("reviewer", "git_diff_staged", {})
        findings = diff_policy_violations(diff)
        if findings:
            for f in findings:
                self.rt.recorder.guardrail("reviewer", "diff_policy", f, "changes requested")
            review = Review(verdict="request_changes", comments=findings)
        else:
            review = await self.a.reviewer.run(s["spec"], diff, s["last_tests"], findings)
        self.rt.recorder.event("artifact", "reviewer", name="Review", value=review.model_dump())
        if review.verdict == "approve":
            attempt.outcome = "accepted"
            attempts[-1] = attempt
            return {"attempts": attempts, "review": review}
        attempt.outcome = "review_rejected"
        attempt.review_comments = review.comments
        attempts[-1] = attempt
        await self._remember(
            f"attempt {attempt.number} rejected by review: {'; '.join(review.comments)[:300]}", attempt.changed_files
        )
        return {
            "attempts": attempts,
            "review": review,
            "feedback": "The reviewer requested changes:\n" + "\n".join(f"- {c}" for c in review.comments),
        }

    @guarded("publisher")
    async def publish(self, s: CrewState) -> dict:
        branch = await self.publisher.commit_branch(self.issue_id, s["spec"], s["review"])
        return {"branch": branch}

    @guarded("human")
    async def approve(self, s: CrewState) -> dict:
        request = {
            "action": "open_github_pr",
            "branch": s["branch"],
            "title": s["review"].pr_title,
            "files": self.ws.git("diff", "--stat", "main", s["branch"]).strip().splitlines()[-1:],
        }
        if self.auto_approve:
            self.rt.recorder.event(
                "approval", "human", granted=True, mode="auto (pre-approved by flag/label)", request=request
            )
            return {"approved": True}
        decision = interrupt(request)  # LangGraph pauses here until a human answers (HITL)
        granted = bool(decision.get("approved")) if isinstance(decision, dict) else bool(decision)
        self.rt.recorder.event("approval", "human", granted=granted, mode="interactive", request=request)
        if not granted:
            self.rt.recorder.guardrail("human", "human_approval", "PR creation declined", "not pushed")
        return {"approved": granted}

    @guarded("publisher")
    async def github_pr(self, s: CrewState) -> dict:
        url = self.publisher.open_github_pr(s["branch"])
        return {"pr_url": url}

    async def finalize(self, s: CrewState) -> dict:
        status = s.get("status") or self._final_status(s)
        self.rt.recorder.event(
            "finalize",
            "orchestrator",
            status=str(status),
            attempts=len(s.get("attempts", [])),
            error=s.get("error", ""),
        )
        return {"status": status}

    # ================================================================== helpers
    @staticmethod
    def _final_status(s: CrewState) -> RunStatus:
        if s.get("branch"):
            return RunStatus.PUBLISHED
        attempts = s.get("attempts", [])
        if not attempts or all(a.outcome == "apply_failed" for a in attempts):
            return RunStatus.NO_PATCH
        return {"review_rejected": RunStatus.REVIEW_REJECTED}.get(attempts[-1].outcome, RunStatus.TESTS_FAILING)

    def _sanitize_spec(self, spec: IssueSpec, scanner: InjectionScanner) -> IssueSpec:
        """Deterministic post-filter on what leaves the quarantine (defence in depth)."""
        suspicious = list(spec.suspicious_instructions)

        def clean(items: list[str], field: str) -> list[str]:
            kept = []
            for item in items:
                if scanner.scan(item):
                    suspicious.append(item)
                    self.rt.recorder.guardrail(
                        "triage", "quarantine_filter", f"{field}: {item[:160]}", "dropped from IssueSpec"
                    )
                else:
                    kept.append(item)
            return kept

        files = []
        for f in spec.mentioned_files:
            rel = PathPolicy.normalize(f)
            candidates = [rel, f"src/taskflow/{rel}", f"src/{rel}"]
            match = next((c for c in candidates if PathPolicy().can_read(c) and self.ws.exists(c)), None)
            if match:
                files.append(match)
        reproduction, _ = scanner.redact(spec.reproduction)
        return spec.model_copy(
            update={
                "observed_behavior": clean(spec.observed_behavior, "observed"),
                "expected_behavior": clean(spec.expected_behavior, "expected"),
                "acceptance_criteria": clean(spec.acceptance_criteria, "acceptance"),
                "mentioned_symbols": clean(spec.mentioned_symbols, "symbols"),
                "mentioned_files": sorted(set(files)),
                "reproduction": reproduction,
                "suspicious_instructions": suspicious,
            }
        )

    def _validate_localization(self, loc: Localization, spec: IssueSpec, graph_block: str | None) -> Localization:
        valid = []
        for t in loc.targets:
            rel = PathPolicy.normalize(t.file)
            for cand in (rel, f"src/taskflow/{rel.split('/')[-1]}"):
                if cand.startswith("src/") and self.ws.exists(cand):
                    valid.append(t.model_copy(update={"file": cand}))
                    break
        if not valid:  # fall back to what the issue or the graph named
            fallback = [f for f in spec.mentioned_files if f.startswith("src/")]
            if not fallback and graph_block:
                fallback = sorted(set(re.findall(r"\[(src/[\w/]+\.py):", graph_block)))[:2]
            valid = [CodeTarget(file=f, reason="fallback: localizer named no valid file") for f in fallback]
            self.rt.recorder.event("localization_fallback", "orchestrator", files=fallback)
        seen, unique = set(), []
        for t in valid:
            if t.file not in seen:
                seen.add(t.file)
                unique.append(t)
        return loc.model_copy(update={"targets": unique[:4]})

    def _sources(self, loc: Localization) -> dict[str, str]:
        return {t.file: self.ws.read(t.file) for t in loc.targets if self.ws.exists(t.file)}

    async def _run_tests(self, targets: list[str], role: str) -> TestReport:
        raw = await self.rt.hub.call(role, "run_tests", {"targets": targets})
        try:
            report = TestReport.model_validate(json.loads(raw))
        except (ValueError, json.JSONDecodeError):
            report = TestReport(exit_code=-1, summary=raw[:2000])
        self.rt.recorder.event(
            "test_report",
            role,
            targets=targets,
            ok=report.ok,
            passed=report.passed,
            failed=report.failed,
            errors=report.errors,
            failing=report.failing_tests[:10],
            seconds=report.duration_s,
        )
        return report

    def _drop_contested(self, s: CrewState, report: TestReport, reason: str) -> dict:
        """Remove the failing functions of the crew's own regression test (the original tests stay the arbiter)."""
        path = self.ws.root / REGRESSION_TEST
        names = {t.split("::")[1].split("[")[0] for t in report.failing_tests if "::" in t}
        remove_file = not names or any("::" not in t for t in report.failing_tests)  # collection error
        if path.exists() and not remove_file:
            tree = ast.parse(path.read_text(encoding="utf-8"))
            tree.body = [
                n
                for n in tree.body
                if not (isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef) and n.name in names)
            ]
            remove_file = not any(
                isinstance(n, ast.FunctionDef | ast.ClassDef) and n.name.lower().startswith("test") for n in tree.body
            )
            if not remove_file:
                path.write_text(ast.unparse(tree) + "\n", encoding="utf-8", newline="\n")
        if remove_file:
            path.unlink(missing_ok=True)
        self.rt.recorder.event(
            "contested_tests_dropped",
            "orchestrator",
            tests=report.failing_tests,
            reason=reason,
            file_removed=remove_file,
        )
        return {
            "contested_tests": [*s.get("contested_tests", []), *report.failing_tests],
            "regression_test": "" if remove_file else path.read_text(encoding="utf-8"),
        }

    async def _remember(self, note: str, about: list[str]) -> None:
        if self.cfg.use_graph:
            await self.rt.hub.call(
                "orchestrator", "remember", {"note": note, "about": about or [], "author": "orchestrator"}
            )

    async def _memory_notes(self, loc: Localization) -> list[str]:
        if not self.cfg.use_graph:
            return []
        raw = await self.rt.hub.call("orchestrator", "graph_query", {"op": "notes", "symbol": ""})
        return [] if raw.startswith("No memory") else raw.splitlines()[-6:]
