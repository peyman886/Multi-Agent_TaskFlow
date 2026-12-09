"""Single-agent baseline: one ReAct loop with every tool and the raw issue (for the team-vs-solo experiment)."""

from __future__ import annotations

import time
from dataclasses import dataclass, field

from langchain_core.messages import HumanMessage
from langchain_core.tools import StructuredTool
from pydantic import BaseModel, Field

from prcrew.agents.base import KEEP_RECENT_TOOL_RESULTS, LLMAgent
from prcrew.domain import FileEdit
from prcrew.editing import PatchApplier


class EditFileArgs(BaseModel):
    path: str = Field(description="File to edit, e.g. src/taskflow/runner.py")
    search: str = Field(description="Exact, unique lines copied from the current file ('' to create a new file)")
    replace: str = Field(description="Replacement lines")


class FinishArgs(BaseModel):
    summary: str = Field(description="Short summary of the change and test results")


@dataclass
class SoloResult:
    summary: str = ""
    finished: bool = False
    edited_files: list[str] = field(default_factory=list)
    edit_errors: int = 0


class SoloAgent(LLMAgent):
    role = "solo"

    async def run(
        self, issue_text: str, applier: PatchApplier, max_steps: int, keep_recent: int = KEEP_RECENT_TOOL_RESULTS
    ) -> SoloResult:
        result = SoloResult()

        async def edit_file(path: str, search: str, replace: str) -> str:
            started = time.perf_counter()
            outcome = applier.apply([FileEdit(path=path, search=search, replace=replace)])
            if outcome.ok:
                result.edited_files = sorted({*result.edited_files, *outcome.changed_files})
                text = f"OK: edited {', '.join(outcome.changed_files)}"
            else:
                result.edit_errors += 1
                text = "EDIT FAILED:\n" + "\n".join(outcome.errors)
                if any("not writable" in e or "outside the writable" in e for e in outcome.errors):
                    self.rt.recorder.guardrail(self.role, "path_policy", f"edit_file({path})", "refused")
            self.rt.recorder.tool_call(
                self.role, "in-process", "edit_file", {"path": path}, text, time.perf_counter() - started, outcome.ok
            )
            return text

        async def finish(summary: str) -> str:
            result.summary, result.finished = summary, True
            self.rt.recorder.tool_call(self.role, "in-process", "finish", {}, summary, 0.0, True)
            return "Finished."

        local_tools = [
            StructuredTool.from_function(
                coroutine=edit_file,
                name="edit_file",
                args_schema=EditFileArgs,
                description="Replace an exact, unique snippet in a file (SEARCH/REPLACE).",
            ),
            StructuredTool.from_function(
                coroutine=finish,
                name="finish",
                args_schema=FinishArgs,
                description="Call once when the issue is resolved and tests pass.",
            ),
        ]
        tools = self.rt.hub.tools_for("solo") + local_tools
        messages = [self.system, HumanMessage(f"<issue>\n{issue_text}\n</issue>\n\nResolve this issue.")]
        await self.tool_loop(
            messages,
            tools,
            role="solo",
            max_steps=max_steps,
            extra_handlers={"edit_file": edit_file, "finish": finish},
            stop_tool="finish",
            keep_recent=keep_recent,
        )
        return result
