"""Run driver: workspace → MCP servers → agents → LangGraph → artifacts (result.json, trace.jsonl, patch)."""

from __future__ import annotations

import json
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.errors import GraphRecursionError
from langgraph.types import Command

from prcrew.agents.base import AgentRuntime
from prcrew.agents.solo import SoloAgent
from prcrew.agents.team import CoderAgent, LocalizerAgent, ReviewerAgent, TestWriterAgent, TriageAgent
from prcrew.domain import RunStatus
from prcrew.guardrails import Budget, CostLedger
from prcrew.llm import LLMProfile, ProfileCatalog, build_chat_model
from prcrew.orchestration.config import CrewCatalog, CrewConfig
from prcrew.orchestration.solo import SoloCrew
from prcrew.orchestration.team import TeamAgents, TeamCrew
from prcrew.publishing import Publisher
from prcrew.settings import Settings, load_yaml
from prcrew.tools import McpServerSpec, ToolHub
from prcrew.tracing import RunRecorder, flush_phoenix, phoenix_session
from prcrew.workspace import Workspace

Approver = Callable[[dict[str, Any]], bool]


async def _last_state(app: Any, config: dict[str, Any]) -> dict[str, Any]:
    """The state at the last checkpoint, so a stopped or crashed run still reports its attempts and files."""
    try:
        return dict((await app.aget_state(config)).values)
    except Exception:  # noqa: BLE001 - reporting must never mask the original failure
        return {}


@dataclass
class RunRequest:
    issue_id: int
    crew: str = "team"
    profile: str | None = None
    run_dir: Path | None = None
    issue_text: str | None = None  # e.g. a GitHub issue body (Automation); default: issues/ISSUE-XX.md
    open_pr: bool = False
    github_issue: int | None = None  # set by the GitHub Action: the PR body says "Closes #N"
    auto_approve: bool = False
    seed: int | None = 1234
    tags: list[str] = field(default_factory=list)


class CrewRunner:
    def __init__(self, settings: Settings, approver: Approver | None = None) -> None:
        self.settings = settings
        self.profiles = ProfileCatalog.from_yaml(settings.config_dir / "llm_profiles.yaml")
        self.crews = CrewCatalog.from_yaml(settings.config_dir / "crews.yaml")
        self.issues = load_yaml(settings.config_dir / "issues.yaml")["issues"]
        self.approver = approver or (lambda _req: False)
        self.ledger = CostLedger(settings.runs_dir / ".cost_ledger.json", settings.crew_max_usd_total)

    def issue_text(self, issue_id: int) -> str:
        return (self.settings.issues_dir / self.issues[issue_id]["file"]).read_text(encoding="utf-8")

    async def run(self, req: RunRequest) -> dict[str, Any]:
        cfg = self.crews.get(req.crew)
        default_profile = req.profile or self.settings.crew_default_profile
        run_id = f"{datetime.now():%Y%m%d-%H%M%S}-i{req.issue_id:02d}-{cfg.name}-{uuid.uuid4().hex[:4]}"
        run_dir = req.run_dir or (self.settings.runs_dir / "adhoc" / run_id)
        run_dir.mkdir(parents=True, exist_ok=True)
        ws = Workspace.create(self.settings.target_repo, run_dir / "workspace")
        recorder = RunRecorder(run_dir / "trace.jsonl", run_id)
        budget = Budget(self.settings.crew_max_tokens_per_run, self.settings.crew_max_usd_per_run, self.ledger)
        roles = ("solo",) if cfg.topology == "solo" else ("triage", "localizer", "test_writer", "coder", "reviewer")
        role_profiles = {r: self.profiles.get(cfg.profile_for(r, default_profile)) for r in roles}
        meta = {
            "run_id": run_id,
            "issue_id": req.issue_id,
            "crew": cfg.name,
            "profile": default_profile,
            "models": {r: p.model for r, p in role_profiles.items()},
            "local": any(p.local for p in role_profiles.values()),
            "tags": req.tags,
        }
        recorder.event("run_start", None, **meta, config=cfg.model_dump())
        started = time.time()

        specs = [
            McpServerSpec.taskflow_tools(
                ws.root,
                use_graph=cfg.use_graph,
                redact=cfg.injection_defense,
                audit_log=run_dir / "mcp_audit.jsonl",
                sandbox_image=self.settings.sandbox_image,
                sandbox_timeout=self.settings.sandbox_timeout_s,
            ),
            McpServerSpec.git(ws.root),
        ]
        final: dict[str, Any] = {}
        error = ""
        with phoenix_session(
            run_id, {k: v for k, v in meta.items() if k != "models"}, [cfg.name, f"issue-{req.issue_id}"]
        ):
            async with ToolHub(specs, recorder) as hub:
                runtime = AgentRuntime(recorder, budget, hub, run_id)
                publisher = Publisher(
                    hub,
                    ws,
                    recorder,
                    run_dir,
                    run_id,
                    self.settings.root,
                    self.settings.crew_github_repo,
                    req.github_issue,
                )
                graph = self._build_graph(cfg, role_profiles, runtime, ws, publisher, req)
                app = graph.compile(checkpointer=InMemorySaver())
                config = {
                    "recursion_limit": cfg.recursion_limit,
                    "configurable": {"thread_id": run_id},
                    "run_name": f"crew:{cfg.name}:issue-{req.issue_id:02d}",
                }
                payload: Any = {"issue_text": req.issue_text or self.issue_text(req.issue_id)}
                try:
                    while True:
                        final = await app.ainvoke(payload, config=config)
                        interrupts = final.get("__interrupt__") if isinstance(final, dict) else None
                        if not interrupts:
                            break
                        request = interrupts[0].value
                        recorder.event("interrupt", "human", request=request)
                        payload = Command(resume={"approved": self.approver(request)})
                except GraphRecursionError as exc:
                    recorder.guardrail("orchestrator", "recursion_limit", str(exc)[:300], "run stopped")
                    final = {**await _last_state(app, config), "status": RunStatus.STEP_LIMIT}
                except Exception as exc:  # noqa: BLE001 - a crashed run is still a data point
                    error = f"{type(exc).__name__}: {exc}"
                    recorder.event("crash", None, error=error)
                    final = {**await _last_state(app, config), "status": RunStatus.ERROR, "error": error}
        flush_phoenix()

        result = self._result(run_id, req, cfg, default_profile, role_profiles, ws, recorder, final, started, error)
        if not (run_dir / "changes.patch").exists():
            (run_dir / "changes.patch").write_text(ws.diff_vs_base(), encoding="utf-8", newline="\n")
        (run_dir / "result.json").write_text(json.dumps(result, indent=2, default=str), encoding="utf-8")
        recorder.event("run_end", None, status=result["status"], seconds=result["seconds"])
        return result

    # ------------------------------------------------------------------ wiring
    def _build_graph(
        self,
        cfg: CrewConfig,
        profiles: dict[str, LLMProfile],
        rt: AgentRuntime,
        ws: Workspace,
        publisher: Publisher,
        req: RunRequest,
    ):
        models: dict[str, Any] = {}

        def llm(role: str):
            p = profiles[role]
            if p.name not in models:
                models[p.name] = build_chat_model(p, seed=req.seed)
            return models[p.name], p

        if cfg.topology == "solo":
            return SoloCrew(cfg, SoloAgent(*llm("solo"), rt), rt, ws, publisher, req.issue_id).build()
        agents = TeamAgents(
            triage=TriageAgent(*llm("triage"), rt),
            localizer=LocalizerAgent(*llm("localizer"), rt),
            test_writer=TestWriterAgent(*llm("test_writer"), rt),
            coder=CoderAgent(*llm("coder"), rt),
            reviewer=ReviewerAgent(*llm("reviewer"), rt),
        )
        return TeamCrew(cfg, agents, rt, ws, publisher, req.issue_id, req.open_pr, req.auto_approve).build()

    def _result(
        self,
        run_id: str,
        req: RunRequest,
        cfg: CrewConfig,
        default_profile: str,
        profiles: dict[str, LLMProfile],
        ws: Workspace,
        recorder: RunRecorder,
        final: dict[str, Any],
        started: float,
        error: str,
    ) -> dict[str, Any]:
        loc = final.get("localization")
        attempts = final.get("attempts", [])
        localized = [t.file for t in loc.targets] if loc else sorted(set(final.get("edited_files", [])))
        spec = final.get("spec")
        return {
            "run_id": run_id,
            "issue_id": req.issue_id,
            "crew": cfg.name,
            "topology": cfg.topology,
            "profile": default_profile,
            "models": {r: p.model for r, p in profiles.items()},
            "local": {r: p.local for r, p in profiles.items()},
            "status": str(final.get("status", RunStatus.ERROR)),
            "error": final.get("error", error),
            "attempts": [a.model_dump() for a in attempts],
            "n_attempts": len(attempts),
            "reworks": max(0, len(attempts) - 1),
            "localized_files": localized,
            "changed_files": ws.changed_vs_base(),
            "regression_test_kept": ws.exists("tests/test_crew_regression.py"),
            "contested_tests": final.get("contested_tests", []),
            "branch": final.get("branch", ""),
            "pr_url": final.get("pr_url", ""),
            "suspicious_instructions": spec.suspicious_instructions if spec else [],
            "review": final["review"].model_dump() if final.get("review") else None,
            "config": cfg.model_dump(),
            "tags": req.tags,
            "started_at": datetime.fromtimestamp(started, UTC).isoformat(),
            "seconds": round(time.time() - started, 1),
            **recorder.totals(),
            "guardrails": recorder.guardrails,
        }
