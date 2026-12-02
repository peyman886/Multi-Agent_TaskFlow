"""Observability: OpenTelemetry → Arize Phoenix, plus a readable per-run JSONL timeline.

Phoenix gets the span tree (LangGraph nodes, LLM calls, tool calls) via OpenInference.
`trace.jsonl` gets the crew's own view: which agent did what, when, with how many tokens and dollars —
including local models, which Phoenix cannot price.
"""

from __future__ import annotations

import contextlib
import json
import socket
import threading
import time
from collections import defaultdict
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

_PHOENIX_READY = False


def setup_phoenix(endpoint: str, project: str) -> bool:
    """Register the OTel tracer provider and instrument LangChain/LangGraph. Safe to call twice."""
    global _PHOENIX_READY
    if _PHOENIX_READY:
        return True
    url = urlparse(endpoint)
    try:
        with socket.create_connection((url.hostname or "localhost", url.port or 6006), timeout=0.5):
            pass
    except OSError:
        return False
    from openinference.instrumentation.langchain import LangChainInstrumentor
    from phoenix.otel import register

    provider = register(endpoint=endpoint.rstrip("/") + "/v1/traces", project_name=project, batch=True, verbose=False)
    LangChainInstrumentor().instrument(tracer_provider=provider)
    _PHOENIX_READY = True
    return True


def flush_phoenix() -> None:
    if not _PHOENIX_READY:
        return
    from opentelemetry import trace

    provider = trace.get_tracer_provider()
    if hasattr(provider, "force_flush"):
        provider.force_flush()


@contextlib.contextmanager
def phoenix_session(run_id: str, metadata: dict[str, Any], tags: list[str]) -> Iterator[None]:
    """Group every span of a run under one Phoenix session and attach run metadata."""
    if not _PHOENIX_READY:
        yield
        return
    from openinference.instrumentation import using_attributes

    with using_attributes(session_id=run_id, metadata=metadata, tags=tags):
        yield


def _clip(value: Any, limit: int = 1500) -> Any:
    if isinstance(value, str) and len(value) > limit:
        return value[:limit] + f"... [+{len(value) - limit} chars]"
    if isinstance(value, dict):
        return {k: _clip(v, limit) for k, v in value.items()}
    if isinstance(value, list):
        return [_clip(v, limit) for v in value[:50]]
    return value


class RunRecorder:
    """Append-only event log for one crew run (`runs/<run>/trace.jsonl`) with running totals."""

    def __init__(self, path: Path, run_id: str) -> None:
        self.path = path
        self.run_id = run_id
        self.t0 = time.time()
        self._lock = threading.Lock()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text("", encoding="utf-8")
        self.per_agent: dict[str, dict[str, float]] = defaultdict(
            lambda: {
                "llm_calls": 0,
                "prompt_tokens": 0,
                "completion_tokens": 0,
                "cost_usd": 0.0,
                "tool_calls": 0,
                "seconds": 0.0,
            }
        )
        self.guardrails: list[dict[str, Any]] = []

    # ------------------------------------------------------------------ core
    def event(self, kind: str, agent: str | None = None, **data: Any) -> None:
        now = time.time()
        entry = {"t": round(now - self.t0, 3), "ts": now, "kind": kind, "agent": agent, **_clip(data)}
        with self._lock, self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, default=str, ensure_ascii=False) + "\n")

    @contextlib.contextmanager
    def node(self, agent: str, name: str, **data: Any) -> Iterator[None]:
        self.event("node_start", agent, node=name, **data)
        started = time.perf_counter()
        status = "ok"
        try:
            yield
        except BaseException as exc:
            status = f"error: {type(exc).__name__}: {exc}"
            raise
        finally:
            seconds = time.perf_counter() - started
            self.per_agent[agent]["seconds"] += seconds
            self.event("node_end", agent, node=name, seconds=round(seconds, 3), status=status)

    # ------------------------------------------------------------------ typed helpers
    def llm_call(
        self,
        agent: str,
        model: str,
        prompt_tokens: int,
        completion_tokens: int,
        cost_usd: float,
        seconds: float,
        purpose: str,
        tool_calls: list[str] | None = None,
        preview: str = "",
    ) -> None:
        stats = self.per_agent[agent]
        stats["llm_calls"] += 1
        stats["prompt_tokens"] += prompt_tokens
        stats["completion_tokens"] += completion_tokens
        stats["cost_usd"] += cost_usd
        self.event(
            "llm_call",
            agent,
            model=model,
            purpose=purpose,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            cost_usd=round(cost_usd, 6),
            seconds=round(seconds, 2),
            tool_calls=tool_calls or [],
            preview=preview[:400],
        )

    def tool_call(
        self, agent: str, server: str, tool: str, args: dict[str, Any], result: str, seconds: float, ok: bool = True
    ) -> None:
        self.per_agent[agent]["tool_calls"] += 1
        self.event(
            "tool_call",
            agent,
            server=server,
            tool=tool,
            args=args,
            ok=ok,
            seconds=round(seconds, 3),
            result=_clip(result, 1200),
            result_chars=len(result),
        )

    def guardrail(self, agent: str | None, rule: str, detail: str, action: str) -> None:
        g = {"rule": rule, "detail": detail[:500], "action": action, "agent": agent}
        self.guardrails.append(g)
        self.event("guardrail", agent, **{k: v for k, v in g.items() if k != "agent"}, triggered=True)

    def totals(self) -> dict[str, Any]:
        agg = {"llm_calls": 0, "prompt_tokens": 0, "completion_tokens": 0, "cost_usd": 0.0, "tool_calls": 0}
        for stats in self.per_agent.values():
            for key in agg:
                agg[key] += stats[key]
        agg["cost_usd"] = round(agg["cost_usd"], 6)
        agg["seconds"] = round(time.time() - self.t0, 2)
        return {
            "total": agg,
            "per_agent": {a: {k: round(v, 6) for k, v in s.items()} for a, s in self.per_agent.items()},
            "guardrails_triggered": len(self.guardrails),
        }
