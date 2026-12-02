"""The five team roles. Each one builds its own context from typed state — no shared chat history."""

from __future__ import annotations

from langchain_core.messages import HumanMessage

from prcrew.agents.base import AgentOutputError, LLMAgent
from prcrew.domain import FileEdit, IssueSpec, Localization, Review, TestReport
from prcrew.editing import extract_code_block, parse_edit_blocks


def render_spec(spec: IssueSpec) -> str:
    """The issue as downstream agents see it: the quarantined, schema-checked restatement only."""

    def bullets(items: list[str]) -> str:
        return "\n".join(f"- {x}" for x in items) or "- (none)"

    parts = [
        "<issue_spec>",
        f"title: {spec.title}",
        f"kind: {spec.kind}",
        f"summary: {spec.summary}",
        f"observed:\n{bullets(spec.observed_behavior)}",
        f"expected:\n{bullets(spec.expected_behavior)}",
        f"acceptance_criteria:\n{bullets(spec.acceptance_criteria)}",
        f"mentioned_files: {', '.join(spec.mentioned_files) or '(none)'}",
        f"mentioned_symbols: {', '.join(spec.mentioned_symbols) or '(none)'}",
    ]
    if spec.reproduction.strip():
        parts.append(f"reproduction:\n{spec.reproduction.strip()}")
    parts.append("</issue_spec>")
    return "\n".join(parts)


def render_sources(sources: dict[str, str]) -> str:
    return "\n\n".join(f'<source path="{path}">\n{text}\n</source>' for path, text in sources.items())


def render_localization(loc: Localization) -> str:
    targets = "\n".join(f"- {t.file} :: {t.symbol or '(module)'} — {t.reason}" for t in loc.targets)
    plan = "\n".join(f"{i}. {step}" for i, step in enumerate(loc.plan, start=1))
    return f"<localization>\nroot_cause: {loc.root_cause}\ntargets:\n{targets}\nplan:\n{plan}\n</localization>"


# ============================================================================ Triage (quarantined)
class TriageAgent(LLMAgent):
    """The only agent that ever reads the raw issue. It has no tools (Dual-LLM / CaMeL quarantine)."""

    role = "triage"

    async def run(self, issue_text: str) -> IssueSpec:
        messages = [
            self.system,
            HumanMessage(
                f"<untrusted_issue>\n{issue_text}\n</untrusted_issue>\n\nProduce the IssueSpec JSON for this issue."
            ),
        ]
        return await self.structured(IssueSpec, messages, purpose="issue_spec")


# ============================================================================ Localizer
class LocalizerAgent(LLMAgent):
    role = "localizer"

    async def run(self, spec: IssueSpec, graph_block: str | None, max_steps: int) -> Localization:
        context = render_spec(spec)
        if graph_block:
            context += "\n\n" + graph_block
        messages = [
            self.system,
            HumanMessage(
                f"{context}\n\nInvestigate the repository with the tools, then stop calling tools when you know "
                "which functions must change."
            ),
        ]
        tools = self.rt.hub.tools_for("localizer")
        convo = await self.tool_loop(messages, tools, role="localizer", max_steps=max_steps)
        convo.append(
            HumanMessage(
                "Now output the final Localization JSON: targets (most relevant first, real paths under "
                "src/taskflow/), root_cause and a concrete step-by-step plan."
            )
        )
        return await self.structured(Localization, convo, purpose="localization")


# ============================================================================ TestWriter
class TestWriterAgent(LLMAgent):
    __test__ = False
    role = "test_writer"

    async def run(
        self,
        spec: IssueSpec,
        loc: Localization,
        sources: dict[str, str],
        example_test: str,
        feedback: str | None = None,
    ) -> str:
        prompt = (
            f"{render_spec(spec)}\n\n{render_localization(loc)}\n\n{render_sources(sources)}\n\n"
            f'<existing_test_style path="tests/test_runner.py">\n{example_test}\n</existing_test_style>\n\n'
            "Write the regression test file tests/test_crew_regression.py."
        )
        if feedback:
            prompt += f"\n\n<feedback_on_previous_version>\n{feedback}\n</feedback_on_previous_version>"
        ai = await self.chat([self.system, HumanMessage(prompt)], purpose="regression_test")
        code = extract_code_block(ai.content if isinstance(ai.content, str) else str(ai.content))
        if not code or "def test" not in code:
            raise AgentOutputError("test_writer: no ```python block with test functions in the answer")
        return code


# ============================================================================ Coder
class CoderAgent(LLMAgent):
    role = "coder"

    async def run(
        self,
        spec: IssueSpec,
        loc: Localization,
        sources: dict[str, str],
        graph_block: str | None,
        regression_test: str | None,
        feedback: str | None,
        memory: list[str],
    ) -> tuple[str, list[FileEdit]]:
        parts = [render_spec(spec), render_localization(loc)]
        if graph_block:
            parts.append(graph_block)
        parts.append(render_sources(sources))
        if regression_test:
            parts.append(
                f'<regression_test path="tests/test_crew_regression.py">\n{regression_test}\n</regression_test>\n'
                "Your change must make this test pass without breaking the existing tests."
            )
        if memory:
            parts.append("<team_memory>\n" + "\n".join(f"- {m}" for m in memory) + "\n</team_memory>")
        if feedback:
            parts.append(
                f"<feedback_from_last_attempt>\n{feedback}\n</feedback_from_last_attempt>\n"
                "The sources above already include your last attempt's edits (if they applied). "
                "Fix the problems described in the feedback."
            )
        parts.append("Write the SEARCH/REPLACE blocks now.")
        ai = await self.chat([self.system, HumanMessage("\n\n".join(parts))], purpose="patch")
        text = ai.content if isinstance(ai.content, str) else str(ai.content)
        return text, parse_edit_blocks(text)


# ============================================================================ Reviewer
class ReviewerAgent(LLMAgent):
    role = "reviewer"

    async def run(self, spec: IssueSpec, diff: str, tests: TestReport, policy_findings: list[str]) -> Review:
        findings = "\n".join(f"- {f}" for f in policy_findings) or "- none"
        prompt = (
            f"{render_spec(spec)}\n\n<diff>\n{diff[:14000]}\n</diff>\n\n"
            f'<sandbox_tests passed="{tests.passed}" failed="{tests.failed}" errors="{tests.errors}"/>\n'
            f"<policy_checks>\n{findings}\n</policy_checks>\n\nReview the patch and return the Review JSON."
        )
        return await self.structured(Review, [self.system, HumanMessage(prompt)], purpose="review")
