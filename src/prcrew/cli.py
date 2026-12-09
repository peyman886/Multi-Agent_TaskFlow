"""`crew` command line: run the crew, run experiments, evaluate, inspect the code graph, export traces."""

from __future__ import annotations

import asyncio
import json
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Annotated, Any

import typer
from rich.console import Console
from rich.panel import Panel
from rich.prompt import Confirm
from rich.table import Table

from prcrew.settings import Settings, get_settings

app = typer.Typer(
    add_completion=False, no_args_is_help=True, help="PR Crew — a multi-agent team that turns issues into PRs."
)
graph_app = typer.Typer(no_args_is_help=True, help="Inspect the code knowledge graph of target_repo.")
app.add_typer(graph_app, name="graph")
console = Console()

for stream in (sys.stdout, sys.stderr):  # Windows consoles default to cp1252
    if hasattr(stream, "reconfigure"):
        stream.reconfigure(encoding="utf-8")


def _settings(tracing: bool = True) -> Settings:
    settings = get_settings()
    if tracing and settings.crew_tracing:
        from prcrew.tracing import setup_phoenix

        if setup_phoenix(settings.phoenix_collector_endpoint, settings.phoenix_project_name):
            console.print(f"[dim]tracing → Phoenix {settings.phoenix_collector_endpoint}[/dim]")
        else:
            console.print("[dim]Phoenix not reachable — tracing to trace.jsonl only[/dim]")
    return settings


def _interactive_approver(request: dict[str, Any]) -> bool:
    console.print(Panel.fit(json.dumps(request, indent=2), title="Human approval needed", border_style="yellow"))
    return Confirm.ask("Open this pull request on GitHub?", default=False)


def _print_result(result: dict[str, Any]) -> None:
    t = result["total"]
    table = Table(title=f"Run {result['run_id']}", show_header=False)
    for key, value in [
        ("status", result["status"]),
        ("crew / profile", f"{result['crew']} / {result['profile']}"),
        ("attempts", result["n_attempts"]),
        ("localized", ", ".join(result["localized_files"])),
        ("changed", ", ".join(result["changed_files"])),
        ("branch", result["branch"] or "—"),
        ("PR", result["pr_url"] or "—"),
        ("LLM calls / tool calls", f"{t['llm_calls']} / {t['tool_calls']}"),
        ("tokens (in/out)", f"{t['prompt_tokens']} / {t['completion_tokens']}"),
        ("cost", f"${t['cost_usd']:.4f}"),
        ("time", f"{result['seconds']} s"),
        ("guardrails triggered", result["guardrails_triggered"]),
        ("error", result["error"] or "—"),
    ]:
        table.add_row(key, str(value))
    console.print(table)


# ====================================================================== run
@app.command()
def run(
    issue: Annotated[int, typer.Option("--issue", "-i", help="Issue number 1-7")],
    crew: Annotated[str, typer.Option(help="Crew from config/crews.yaml")] = "team",
    profile: Annotated[str | None, typer.Option(help="LLM profile from config/llm_profiles.yaml")] = None,
    issue_file: Annotated[Path | None, typer.Option(help="Use this issue text (e.g. a GitHub issue body)")] = None,
    open_pr: Annotated[bool, typer.Option("--open-pr", help="Open a real GitHub PR (asks for approval)")] = False,
    yes: Annotated[bool, typer.Option("--yes", help="Pre-approve the PR (CI / labelled issues)")] = False,
    github_issue: Annotated[int | None, typer.Option(help="GitHub issue number the PR should close")] = None,
    evaluate: Annotated[bool, typer.Option(help="Score the run with the external oracle afterwards")] = True,
    run_dir: Annotated[Path | None, typer.Option(help="Output folder (default runs/adhoc/<run_id>)")] = None,
) -> None:
    """Resolve one issue end-to-end."""
    from prcrew.orchestration.runner import CrewRunner, RunRequest

    settings = _settings()
    runner = CrewRunner(settings, approver=_interactive_approver)
    text = issue_file.read_text(encoding="utf-8") if issue_file else None
    result = asyncio.run(
        runner.run(
            RunRequest(
                issue_id=issue,
                crew=crew,
                profile=profile,
                run_dir=run_dir,
                issue_text=text,
                open_pr=open_pr,
                auto_approve=yes,
                github_issue=github_issue,
            )
        )
    )
    _print_result(result)
    out = run_dir or settings.runs_dir / "adhoc" / result["run_id"]
    if evaluate:
        _evaluate(settings, out)
    console.print(f"[dim]artifacts: {out}[/dim]")
    if result["status"] != "published":
        raise typer.Exit(code=1)


# ====================================================================== evaluation
def _evaluate(settings: Settings, run_dir: Path) -> dict[str, Any]:
    from prcrew.evaluation.oracle import Oracle

    ev = Oracle(settings).evaluate(run_dir)
    marks = " ".join(f"{lvl}={'✔' if ev[lvl] else '✘'}" for lvl in ("L1", "L2", "L3", "L4"))
    console.print(
        f"[bold]oracle[/bold] level {ev['level']}  {marks}  "
        f"hidden {ev['hidden']['passed']} passed / {ev['hidden']['failed'] + ev['hidden']['errors']} failed"
    )
    return ev


@app.command("evaluate")
def evaluate_cmd(run_dir: Path) -> None:
    """Score a finished run folder on the four progress levels (L1-L4)."""
    _evaluate(_settings(tracing=False), run_dir)


@app.command()
def experiment(
    name: Annotated[str, typer.Argument(help="config/experiments/<name>.yaml")],
    arm: Annotated[str | None, typer.Option(help="Run only this arm (crew@profile)")] = None,
    dry_run: Annotated[bool, typer.Option(help="Print the plan only")] = False,
) -> None:
    """Run an experiment (arms × issues × repetitions). Resumable: finished runs are skipped."""
    from prcrew.evaluation.experiment import Experiment, ExperimentRunner
    from prcrew.evaluation.oracle import Oracle
    from prcrew.orchestration.runner import CrewRunner

    settings = _settings(tracing=not dry_run)
    exp = Experiment.load(settings.config_dir / "experiments" / f"{name}.yaml")
    plan = [p for p in exp.plan() if arm in (None, p[2].id)]
    console.print(f"[bold]{exp.name}[/bold]: {len(plan)} runs — {exp.question or exp.description}")
    if dry_run:
        for rep, issue, a in plan:
            console.print(f"  rep {rep}  ISSUE-{issue:02d}  {a.id}")
        return
    runner = ExperimentRunner(settings, CrewRunner(settings), Oracle(settings), log=console.print)
    asyncio.run(runner.run(exp, only_arm=arm))
    report(name)


@app.command()
def report(name: Annotated[str, typer.Argument(help="Experiment name")]) -> None:
    """Aggregate an experiment into results.csv, summary.json/md and web/data."""
    from prcrew.evaluation.experiment import Experiment
    from prcrew.evaluation.report import build_report, write_report

    settings = get_settings()
    exp = Experiment.load(settings.config_dir / "experiments" / f"{name}.yaml")
    exp_dir = settings.runs_dir / "experiments" / name
    rep = build_report(exp, exp_dir)
    write_report(rep, exp_dir, settings.web_data_dir)
    table = Table(title=f"{name} ({len(rep['rows'])} runs)")
    for col in ("arm", "runs", "solve rate", "95% CI", "issues solved", "L1", "L2", "L3", "tokens (median)", "cost $"):
        table.add_column(col)
    for a, s in rep["per_arm"].items():
        lr = s["level_rates"]
        table.add_row(
            a,
            str(s["runs"]),
            f"{s['solve_rate']:.2f}",
            f"{s['solve_ci95'][0]:.2f}–{s['solve_ci95'][1]:.2f}",
            f"{s['issues_solved_any']}/{len(rep['issues'])}",
            f"{lr['L1']:.2f}",
            f"{lr['L2']:.2f}",
            f"{lr['L3']:.2f}",
            str(s["tokens_median"]),
            f"{s['cost_total_usd']:.4f}",
        )
    console.print(table)
    console.print(f"[dim]{exp_dir / 'summary.md'}[/dim]")


# ====================================================================== code graph
@graph_app.command("stats")
def graph_stats() -> None:
    """Node/edge counts of the code graph built from target_repo."""
    from prcrew.context.codegraph import CodeGraph

    console.print_json(data=CodeGraph.build(get_settings().target_repo).stats())


@graph_app.command("context")
def graph_context(terms: list[str], budget: int = 1800) -> None:
    """Show the <code_graph> block the agents would get for these terms."""
    from prcrew.context.codegraph import CodeGraph
    from prcrew.context.retrieval import GraphRetriever

    console.print(GraphRetriever(CodeGraph.build(get_settings().target_repo)).context_block(terms, token_budget=budget))


@app.command("web-data")
def web_data() -> None:
    """Export runs, experiments, the code graph and configs to web/data/ for the dashboard."""
    from prcrew.webdata import WebDataExporter

    counts = WebDataExporter(get_settings()).export()
    console.print(f"web/data: {counts['runs']} runs, {counts['experiments']} experiments")


# ====================================================================== traces
@app.command("export-traces")
def export_traces(limit: int = 100_000, max_chars: int = 2000) -> None:
    """Write the submission's traces/: every run's artefacts plus the Phoenix project's spans (gzipped JSONL).

    Every span is kept, but attribute strings longer than `max_chars` are cut, except the model's own output: each
    LLM call re-sends the whole conversation (440 MB in full), and every tool result is already in traces/runs/.
    """
    import gzip
    import json

    from phoenix.client import Client

    from prcrew.artefacts import collect_run_artefacts, scrub

    def shorten(span: dict) -> dict:
        attrs = span.get("attributes") or {}
        for key, value in attrs.items():
            if isinstance(value, str) and len(value) > max_chars and not key.startswith("llm.output_messages"):
                attrs[key] = f"{value[:max_chars]}…[{len(value) - max_chars} more chars]"
        return span

    settings = get_settings()
    settings.traces_dir.mkdir(exist_ok=True)
    console.print(f"copied {collect_run_artefacts(settings)} runs → {settings.traces_dir / 'runs'}")
    client = Client(base_url=settings.phoenix_collector_endpoint)
    spans = client.spans.get_spans(project_identifier=settings.phoenix_project_name, limit=limit, timeout=120)
    out = settings.traces_dir / "phoenix_spans.jsonl.gz"
    lines = (json.dumps(shorten(s), ensure_ascii=False, default=str) for s in spans)
    with gzip.open(out, "wt", encoding="utf-8") as f:
        f.write(scrub("\n".join(lines), settings.root) + "\n")
    console.print(f"exported {len(spans)} Phoenix spans → {out}")


# ====================================================================== doctor
@app.command()
def doctor() -> None:
    """Check Docker, the sandbox image, Phoenix, model endpoints and API keys."""
    import os

    from prcrew.llm import ProfileCatalog
    from prcrew.sandbox import DockerSandbox

    settings = get_settings()
    checks: list[tuple[str, bool, str]] = []
    docker_ok = (
        shutil.which("docker") is not None
        and subprocess.run(["docker", "info"], capture_output=True, check=False).returncode == 0
    )
    checks.append(("docker daemon", docker_ok, ""))
    checks.append(
        (
            "sandbox image",
            docker_ok and DockerSandbox(settings.sandbox_image).image_exists(),
            f"docker compose build sandbox  ({settings.sandbox_image})",
        )
    )
    checks.append(("phoenix", _http_ok(settings.phoenix_collector_endpoint), settings.phoenix_collector_endpoint))
    checks.append(("gh CLI", shutil.which("gh") is not None, "needed only for --open-pr"))
    catalog = ProfileCatalog.from_yaml(settings.config_dir / "llm_profiles.yaml")
    for name in catalog.names():
        p = catalog.get(name)
        if p.local:
            checks.append((f"profile {name}", _http_ok(p.base_url.rstrip("/") + "/models"), p.base_url))
        else:
            checks.append((f"profile {name}", bool(os.getenv(p.api_key_env)), f"{p.api_key_env} in .env"))
    for label, ok, hint in checks:
        console.print(f"{'[green]✔' if ok else '[red]✘'}[/] {label:<34} [dim]{hint}[/dim]")


def _http_ok(url: str) -> bool:
    """Is a server answering at all? (401/404 still mean "up" — this only probes reachability.)"""
    try:
        with urllib.request.urlopen(url, timeout=2) as resp:
            return resp.status < 500
    except urllib.error.HTTPError as exc:
        return exc.code < 500
    except Exception:  # noqa: BLE001
        return False


if __name__ == "__main__":
    app()
