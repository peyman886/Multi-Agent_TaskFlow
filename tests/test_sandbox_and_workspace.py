import json
import shutil
from pathlib import Path

import pytest

from prcrew.sandbox import DockerSandbox, Mount, compress_output, parse_pytest_output
from prcrew.workspace import Workspace

PYTEST_TAIL = """F.
FAILED tests/test_runner.py::test_retry - AssertionError: 2 != 3
ERROR tests/test_cache.py::test_x - KeyError
1 failed, 7 passed, 1 error in 0.31s
"""


def test_parse_pytest_output_counts_and_failures():
    report = parse_pytest_output(PYTEST_TAIL, exit_code=1)
    assert (report.passed, report.failed, report.errors) == (7, 1, 1)
    assert report.failing_tests == ["tests/test_cache.py::test_x", "tests/test_runner.py::test_retry"]
    assert not report.ok


def test_compress_output_keeps_head_and_tail():
    out = compress_output("A" * 5000 + "SUMMARY", head=100, tail=50)
    assert out.startswith("A" * 100) and out.endswith("SUMMARY") and "elided" in out


def test_sandbox_command_is_locked_down(tmp_path):
    cmd = " ".join(
        DockerSandbox().command([Mount(tmp_path, "/workspace")], "/workspace", "/workspace/src", ["tests"], "x")
    )
    for flag in ("--network=none", "--read-only", "--cap-drop=ALL", "--pids-limit", "--memory"):
        assert flag in cmd
    assert cmd.count(":/workspace:ro") == 1


@pytest.mark.skipif(shutil.which("git") is None, reason="git not installed")
def test_workspace_tracks_changes(tmp_path, target_repo):
    ws = Workspace.create(target_repo, tmp_path / "ws")
    assert ws.changed_vs_base() == []
    (ws.root / "src/taskflow/runner.py").write_text("# changed\n", encoding="utf-8")
    (ws.root / "tests/test_crew_regression.py").write_text("def test_x():\n    pass\n", encoding="utf-8")
    assert ws.changed_vs_base() == ["src/taskflow/runner.py", "tests/test_crew_regression.py"]
    assert "+# changed" in ws.diff_vs_base()


def test_scrub_removes_project_and_home_paths(tmp_path):
    from prcrew.artefacts import scrub

    home = str(Path.home())
    record = {"file": str(tmp_path / "src" / "a.py"), "traceback": f'File "{Path.home() / ".local" / "x.py"}"'}
    out = json.loads(json.loads(scrub(json.dumps(json.dumps(record)), tmp_path)))  # JSON inside JSON, as in spans
    assert str(tmp_path) not in json.dumps(out)
    assert home not in out["traceback"] and out["traceback"].startswith('File "~')
