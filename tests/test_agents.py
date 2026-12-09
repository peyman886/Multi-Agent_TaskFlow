"""Agent base class: the compaction window, and the retry when a reasoning model spends max_tokens thinking."""

import asyncio

import openai
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from openai.types.chat import ChatCompletion
from openai.types.completion_usage import CompletionUsage
from pydantic import BaseModel

from prcrew.agents.base import AgentRuntime, LLMAgent
from prcrew.guardrails import Budget, CostLedger
from prcrew.llm import LLMProfile, Pricing


class Verdict(BaseModel):
    ok: bool


class FakeRecorder:
    def __init__(self) -> None:
        self.events: list[tuple] = []

    def event(self, kind, agent=None, **data):
        self.events.append((kind, data))

    def llm_call(self, *args):
        self.events.append(("llm_call", args))


class FakeRunnable:
    """Plays back a fixed list of outcomes: an exception is raised, anything else is returned."""

    def __init__(self, outcomes) -> None:
        self.outcomes = list(outcomes)

    async def ainvoke(self, convo, config=None):
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


class FakeLLM:
    def __init__(self, runnable: FakeRunnable) -> None:
        self.runnable = runnable

    def with_structured_output(self, *args, **kwargs):
        return self.runnable


def make_agent(tmp_path, runnable=None) -> tuple[LLMAgent, Budget, FakeRecorder]:
    profile = LLMProfile(
        name="p", base_url="http://x", api_key_env="X", model="m", pricing=Pricing(input=1.0, output=1.0)
    )
    budget = Budget(max_tokens=10**6, max_usd=1.0, ledger=CostLedger(tmp_path / "ledger", 10.0))
    recorder = FakeRecorder()
    rt = AgentRuntime(recorder=recorder, budget=budget, hub=None, run_id="r")
    return LLMAgent(FakeLLM(runnable), profile, rt), budget, recorder


def test_compaction_keeps_the_newest_tool_results(tmp_path):
    agent, _, _ = make_agent(tmp_path)
    convo = [HumanMessage("go")] + [
        ToolMessage(content=f"file {i}\n" + "x" * 100, tool_call_id=str(i), name="read_file") for i in range(6)
    ]
    agent._compact(convo, keep_recent=4)
    assert [m.content.startswith("[compacted]") for m in convo[1:]] == [True, True, False, False, False, False]
    agent._compact(convo, keep_recent=16)  # a wider window never brings anything back, it only compacts less
    assert sum(m.content.startswith("[compacted]") for m in convo[1:]) == 2


def test_cut_off_reasoning_is_charged_and_retried(tmp_path):
    cut_off = ChatCompletion(
        id="c",
        choices=[],
        created=0,
        model="m",
        object="chat.completion",
        usage=CompletionUsage(prompt_tokens=2540, completion_tokens=8192, total_tokens=10732),
    )
    good = {"raw": AIMessage(content='{"ok": true}'), "parsed": Verdict(ok=True)}
    runnable = FakeRunnable([openai.LengthFinishReasonError(completion=cut_off), good])
    agent, budget, recorder = make_agent(tmp_path, runnable)

    assert asyncio.run(agent.structured(Verdict, [HumanMessage("review")], purpose="review")) == Verdict(ok=True)
    assert budget.tokens == 10732  # the cut-off call is paid for, even though it produced nothing
    assert [e[0] for e in recorder.events] == ["llm_call", "schema_retry", "llm_call"]


class FakeToolLLM:
    """bind_tools() returns a runnable that plays back fixed AI messages."""

    def __init__(self, replies) -> None:
        self.runnable = FakeRunnable(replies)

    def bind_tools(self, tools):
        return self.runnable


def test_malformed_tool_arguments_are_not_sent_back(tmp_path):
    from langchain_openai.chat_models.base import _convert_message_to_dict

    bad = AIMessage(
        content="",
        invalid_tool_calls=[{"name": "read_file", "args": '{"path": "a"}{"path": "b"}', "id": "c1", "error": "json"}],
        additional_kwargs={"tool_calls": [{"id": "c1", "type": "function", "function": {"name": "read_file"}}]},
    )
    agent, _, recorder = make_agent(tmp_path)
    agent.llm = FakeToolLLM([bad, AIMessage(content="done")])

    convo = asyncio.run(agent.tool_loop([HumanMessage("go")], [], role="solo", max_steps=3))

    sent = _convert_message_to_dict(convo[1])
    assert "tool_calls" not in sent  # nothing malformed is replayed to the API
    assert "invalid JSON" in convo[2].content  # the model is told, and the loop goes on
    assert convo[-1].content == "done"
    assert ("invalid_tool_call", {"tools": ["read_file"]}) in [(e[0], e[1]) for e in recorder.events]
