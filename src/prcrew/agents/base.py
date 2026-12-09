"""Base class for LLM agents: budgeted calls, usage/cost accounting, schema output and a bounded tool loop."""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass
from importlib import resources
from typing import Any, ClassVar

import openai
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import BaseTool
from langchain_openai import ChatOpenAI
from pydantic import BaseModel, ValidationError

from prcrew.guardrails import Budget
from prcrew.llm import LLMProfile
from prcrew.tools import ToolHub
from prcrew.tracing import RunRecorder

TOOL_RESULT_CHARS = 6000  # a single tool result is clipped to this size
KEEP_RECENT_TOOL_RESULTS = 4  # older tool results are compacted to one line


class AgentOutputError(RuntimeError):
    """The model did not produce output matching the required schema/format."""


@dataclass
class AgentRuntime:
    """Per-run services shared by all agents."""

    recorder: RunRecorder
    budget: Budget
    hub: ToolHub
    run_id: str


def load_prompt(role: str) -> str:
    return resources.files("prcrew.prompts").joinpath(f"{role}.md").read_text(encoding="utf-8")


class LLMAgent:
    role: ClassVar[str] = "agent"

    def __init__(self, llm: ChatOpenAI, profile: LLMProfile, runtime: AgentRuntime) -> None:
        self.llm = llm
        self.profile = profile
        self.rt = runtime

    @property
    def system(self) -> SystemMessage:
        return SystemMessage(load_prompt(self.role))

    # ------------------------------------------------------------------ plain call
    async def chat(self, messages: list[BaseMessage], *, purpose: str, runnable: Any = None) -> AIMessage:
        self.rt.budget.ensure_available()
        started = time.perf_counter()
        ai: AIMessage = await (runnable or self.llm).ainvoke(messages, config=self._config(purpose))
        self._account(ai, purpose, time.perf_counter() - started)
        return ai

    def _config(self, purpose: str) -> dict[str, Any]:
        return {
            "run_name": f"{self.role}.{purpose}",
            "tags": [self.role, purpose],
            "metadata": {"agent": self.role, "purpose": purpose, "model": self.profile.model, "run_id": self.rt.run_id},
        }

    def _account(self, ai: AIMessage, purpose: str, seconds: float) -> None:
        usage = getattr(ai, "usage_metadata", None) or {}
        calls = [c["name"] for c in (ai.tool_calls or [])]
        preview = ai.content if isinstance(ai.content, str) else json.dumps(ai.content)[:400]
        pt, ct = int(usage.get("input_tokens", 0)), int(usage.get("output_tokens", 0))
        self._charge(pt, ct, purpose, seconds, calls, preview)

    def _charge(self, pt: int, ct: int, purpose: str, seconds: float, calls: list[str], preview: str) -> None:
        cost = self.profile.pricing.cost(pt, ct)
        self.rt.budget.charge(pt + ct, cost)
        self.rt.recorder.llm_call(self.role, self.profile.model, pt, ct, cost, seconds, purpose, calls, preview)

    # ------------------------------------------------------------------ schema-validated output
    async def structured[M: BaseModel](self, schema: type[M], messages: list[BaseMessage], *, purpose: str) -> M:
        runnable = self.llm.with_structured_output(schema, method=self.profile.structured_output, include_raw=True)
        convo = list(messages)
        last_error = ""
        for attempt in range(2):
            self.rt.budget.ensure_available()
            started = time.perf_counter()
            try:
                out = await runnable.ainvoke(convo, config=self._config(purpose))
            except openai.LengthFinishReasonError as exc:  # a reasoning model spent max_tokens thinking (D19)
                usage = exc.completion.usage
                pt, ct = (usage.prompt_tokens, usage.completion_tokens) if usage else (0, 0)
                self._charge(pt, ct, purpose, time.perf_counter() - started, [], "")
                last_error = f"the answer was cut off after {ct} tokens, before any JSON"
                self.rt.recorder.event(
                    "schema_retry", self.role, purpose=purpose, attempt=attempt + 1, error=last_error
                )
                convo = [*messages, HumanMessage(f"Your previous answer was {last_error}. Think briefly, then answer.")]
                continue
            raw: AIMessage = out["raw"]
            self._account(raw, purpose, time.perf_counter() - started)
            parsed = out.get("parsed") or _parse_json_fallback(schema, raw)
            if parsed is not None:
                return parsed
            last_error = str(out.get("parsing_error") or "output was not valid JSON for the schema")[:600]
            self.rt.recorder.event("schema_retry", self.role, purpose=purpose, attempt=attempt + 1, error=last_error)
            convo = [
                *messages,
                HumanMessage(
                    f"Your previous answer was invalid: {last_error}\n"
                    "Answer again with ONLY a JSON object matching this schema:\n"
                    + json.dumps(schema.model_json_schema())
                ),
            ]
        raise AgentOutputError(f"{self.role}: no valid {schema.__name__} after retry: {last_error}")

    # ------------------------------------------------------------------ bounded ReAct loop over MCP tools
    async def tool_loop(
        self,
        messages: list[BaseMessage],
        tools: list[BaseTool],
        *,
        role: str,
        max_steps: int,
        extra_handlers: dict[str, Any] | None = None,
        stop_tool: str | None = None,
        keep_recent: int = KEEP_RECENT_TOOL_RESULTS,
    ) -> list[BaseMessage]:
        """Let the model call tools until it stops (or `stop_tool` is called, or `max_steps` is hit).

        Tool calls are executed through the ToolHub (allowlist + trace). `extra_handlers` maps in-process
        tool names to async callables (used by the Solo agent for edit_file / finish).
        """
        bound = self.llm.bind_tools(tools)
        convo = list(messages)
        seen_calls: dict[str, int] = {}
        for step in range(1, max_steps + 1):
            self._compact(convo, keep_recent)
            ai = await self.chat(convo, purpose=f"tool_step_{step}", runnable=bound)
            invalid = [c.get("name") or "?" for c in ai.invalid_tool_calls]
            if invalid:  # malformed arguments would be sent back verbatim and the API rejects the next request (D21)
                self.rt.recorder.event("invalid_tool_call", role, tools=invalid)
                kwargs = {k: v for k, v in ai.additional_kwargs.items() if k != "tool_calls"}
                ai = ai.model_copy(update={"invalid_tool_calls": [], "additional_kwargs": kwargs})
            convo.append(ai)
            if not ai.tool_calls and not invalid:
                return convo
            for call in ai.tool_calls:
                name, args = call["name"], call.get("args") or {}
                key = f"{name}:{json.dumps(args, sort_keys=True)}"
                seen_calls[key] = seen_calls.get(key, 0) + 1
                if seen_calls[key] > 2:
                    result = "You already made this exact call twice. Use the earlier result or try something else."
                    self.rt.recorder.guardrail(role, "repeated_tool_call", key[:200], "short-circuited")
                elif extra_handlers and name in extra_handlers:
                    result = await extra_handlers[name](**args)
                else:
                    result = await self.rt.hub.call(role, name, args)
                convo.append(ToolMessage(content=_clip(result), tool_call_id=call["id"], name=name))
                if stop_tool and name == stop_tool:
                    return convo
            if invalid:
                convo.append(
                    HumanMessage(
                        f"Your call(s) to {', '.join(invalid)} had invalid JSON arguments and were not run. "
                        "Send each tool call again with exactly one JSON object as its arguments."
                    )
                )
        self.rt.recorder.guardrail(role, "max_tool_steps", f"stopped after {max_steps} tool steps", "loop ended")
        return convo

    def _compact(self, convo: list[BaseMessage], keep_recent: int = KEEP_RECENT_TOOL_RESULTS) -> None:
        """Context management inside a loop: keep the newest tool results verbatim, shrink older ones."""
        tool_idx = [i for i, m in enumerate(convo) if isinstance(m, ToolMessage)]
        stale = tool_idx[:-keep_recent]
        compacted = 0
        for i in stale:
            msg = convo[i]
            text = msg.content if isinstance(msg.content, str) else str(msg.content)
            if text.startswith("[compacted]"):
                continue
            first = text.strip().splitlines()[0][:160] if text.strip() else ""
            convo[i] = ToolMessage(
                content=f"[compacted] {msg.name}: {first} … ({len(text)} chars, already read)",
                tool_call_id=msg.tool_call_id,
                name=msg.name,
            )
            compacted += 1
        if compacted:
            self.rt.recorder.event("context_compaction", self.role, compacted_tool_results=compacted)


def _clip(text: str, limit: int = TOOL_RESULT_CHARS) -> str:
    return text if len(text) <= limit else text[:limit] + f"\n... [clipped {len(text) - limit} chars]"


def _parse_json_fallback[M: BaseModel](schema: type[M], raw: AIMessage) -> M | None:
    """Last resort: pull the first JSON object out of free text (```json fences, prose around it)."""
    texts: list[str] = []
    if isinstance(raw.content, str):
        texts.append(raw.content)
    for call in raw.tool_calls or []:
        texts.append(json.dumps(call.get("args") or {}))
    for text in texts:
        for candidate in re.findall(r"\{.*\}", text, flags=re.DOTALL):
            try:
                return schema.model_validate_json(candidate)
            except ValidationError:
                continue
    return None
