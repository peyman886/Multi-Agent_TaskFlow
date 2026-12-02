"""ToolHub: one place that owns the run's MCP connections and enforces per-role tool allowlists.

Every call — whether an LLM chose it (tool loop) or the orchestrator made it (tests, git) — goes through
`ToolHub.call`, so it is allowlist-checked, timed and written to the run trace.
"""

from __future__ import annotations

import contextlib
import os
import sys
import time
import warnings
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from langchain_core._api import LangChainBetaWarning
from langchain_core.tools import BaseTool

from prcrew.tracing import RunRecorder

warnings.filterwarnings("ignore", category=LangChainBetaWarning)

from fastmcp.client.transports import StdioTransport  # noqa: E402
from langchain.mcp import MCPAdapter  # noqa: E402

# Which tools each role may use. Anything else is refused and logged as a guardrail event.
ROLE_TOOLS: dict[str, frozenset[str]] = {
    "localizer": frozenset({"list_files", "read_file", "search_code", "graph_query"}),
    "solo": frozenset({"list_files", "read_file", "search_code", "graph_query", "run_tests"}),
    "orchestrator": frozenset({"graph_context", "graph_query", "remember", "read_file"}),
    "tester": frozenset({"run_tests"}),
    "reviewer": frozenset({"git_status", "git_add", "git_diff_staged"}),
    "publisher": frozenset(
        {"git_status", "git_create_branch", "git_checkout", "git_add", "git_commit", "git_diff", "git_log"}
    ),
}


@dataclass(frozen=True)
class McpServerSpec:
    name: str
    command: str
    args: list[str]
    env: dict[str, str] = field(default_factory=dict)
    default_args: dict[str, Any] = field(default_factory=dict)  # injected into every call to this server

    @staticmethod
    def taskflow_tools(
        workspace: Path, *, use_graph: bool, redact: bool, audit_log: Path, sandbox_image: str, sandbox_timeout: int
    ) -> McpServerSpec:
        args = [
            "-m",
            "prcrew.mcp_server",
            "--workspace",
            str(workspace),
            "--audit-log",
            str(audit_log),
            "--sandbox-image",
            sandbox_image,
            "--sandbox-timeout",
            str(sandbox_timeout),
        ]
        if not use_graph:
            args.append("--no-graph")
        if not redact:
            args.append("--no-redact")
        return McpServerSpec("taskflow-tools", sys.executable, args)

    @staticmethod
    def git(workspace: Path) -> McpServerSpec:
        # ready-made server from the MCP reference implementations (Plug & Play), pinned in pyproject
        return McpServerSpec(
            "mcp-server-git",
            sys.executable,
            ["-m", "mcp_server_git", "--repository", str(workspace)],
            default_args={"repo_path": str(workspace)},
        )


class ToolHub:
    def __init__(self, specs: list[McpServerSpec], recorder: RunRecorder) -> None:
        self.specs = specs
        self.recorder = recorder
        self._adapters: list[MCPAdapter] = []
        self._tools: dict[str, tuple[str, BaseTool]] = {}
        self._defaults: dict[str, dict[str, Any]] = {spec.name: spec.default_args for spec in specs}

    async def __aenter__(self) -> ToolHub:
        base_env = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
        for spec in self.specs:
            transport = StdioTransport(spec.command, spec.args, env={**base_env, **spec.env})
            adapter = MCPAdapter(transport)
            await adapter.__aenter__()
            self._adapters.append(adapter)
            tools = await adapter.list_tools()
            for tool in tools:
                self._tools[tool.name] = (spec.name, tool)
            self.recorder.event("mcp_connect", None, server=spec.name, tools=sorted(t.name for t in tools))
        return self

    async def __aexit__(self, *exc: object) -> None:
        for adapter in reversed(self._adapters):
            with contextlib.suppress(Exception):  # shutting down; never mask the run's own error
                await adapter.__aexit__(None, None, None)

    # ------------------------------------------------------------------ queries
    def tools_for(self, role: str, exclude: set[str] | None = None) -> list[BaseTool]:
        allowed = ROLE_TOOLS.get(role, frozenset()) - (exclude or set())
        return [tool for name, (_, tool) in sorted(self._tools.items()) if name in allowed]

    def has(self, name: str) -> bool:
        return name in self._tools

    # ------------------------------------------------------------------ calls
    async def call(self, role: str, name: str, args: dict[str, Any] | None = None) -> str:
        args = dict(args or {})
        if name not in ROLE_TOOLS.get(role, frozenset()):
            msg = f"Tool '{name}' is not available to the {role} role. Allowed: {sorted(ROLE_TOOLS.get(role, []))}"
            self.recorder.guardrail(role, "tool_allowlist", f"{role} tried {name}({args})", "refused")
            return f"ERROR: {msg}"
        if name not in self._tools:
            return f"ERROR: unknown tool '{name}'. Available: {sorted(self._tools)}"
        server, tool = self._tools[name]
        args = {**self._defaults.get(server, {}), **args}
        started = time.perf_counter()
        ok = True
        try:
            result = _as_text(await tool.ainvoke(args))
        except Exception as exc:  # noqa: BLE001 - tool errors are fed back to the model, not raised
            ok = False
            result = f"ERROR calling {name}: {type(exc).__name__}: {exc}"
        if result.startswith("ACCESS DENIED") or "ACCESS DENIED" in result[:200]:
            self.recorder.guardrail(role, "path_policy", f"{name}({args})", "refused by MCP server")
        if "[crew-guard]" in result:
            self.recorder.guardrail(role, "injection_filter", f"{name}({args}): suspicious lines withheld", "redacted")
        self.recorder.tool_call(role, server, name, args, result, time.perf_counter() - started, ok)
        return result


def _as_text(result: Any) -> str:
    if isinstance(result, str):
        return result
    if isinstance(result, tuple):  # (content, artifact)
        result = result[0]
    if isinstance(result, list):
        parts = []
        for block in result:
            if isinstance(block, dict):
                parts.append(str(block.get("text", block)))
            else:
                parts.append(str(getattr(block, "text", block)))
        return "\n".join(parts)
    return str(result)
