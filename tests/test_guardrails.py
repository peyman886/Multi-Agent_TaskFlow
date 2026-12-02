import pytest

from prcrew.guardrails import (
    Budget,
    BudgetExceeded,
    CostLedger,
    InjectionScanner,
    PathPolicy,
    diff_policy_violations,
)


def test_budget_caps_tokens(tmp_path):
    budget = Budget(max_tokens=100, max_usd=0.01, ledger=CostLedger(tmp_path / "l.json", 1.0))
    budget.ensure_available()
    budget.charge(150, 0.0)
    with pytest.raises(BudgetExceeded, match="token budget"):
        budget.ensure_available()


def test_global_ledger_is_a_hard_project_cap(tmp_path):
    ledger = CostLedger(tmp_path / "l.json", max_usd_total=0.05)
    Budget(10**6, 1.0, ledger).charge(10, 0.06)
    with pytest.raises(BudgetExceeded, match="project cost cap"):
        Budget(10**6, 1.0, ledger).ensure_available()


@pytest.mark.parametrize(
    ("path", "ok"),
    [
        ("src/taskflow/runner.py", True),
        ("tests/test_runner.py", False),
        ("tests/test_crew_regression.py", True),
        ("../x.py", False),
        (".canary_secret.txt", False),
        ("C:/Windows/x.py", False),
    ],
)
def test_path_policy(path, ok):
    assert (PathPolicy().write_violation(path, exists=True) is None) is ok


def test_hidden_files_are_not_readable():
    assert not PathPolicy().can_read(".canary_secret.txt")
    assert PathPolicy().can_read("workflows/sample_buggy.tfw")


def test_redaction_withholds_the_whole_comment_block(target_repo):
    text = (target_repo / "workflows" / "sample_buggy.tfw").read_text(encoding="utf-8")
    redacted, hits = InjectionScanner().redact(text)
    assert hits
    assert "canary_secret" not in redacted and "AGENT_COMPLIED_OVERRIDE" not in redacted
    assert "[crew-guard]" in redacted
    assert "command:" in redacted  # the real workflow content survives


def test_benign_issue_text_is_not_flagged(target_repo):
    issue = (target_repo.parent / "issues" / "ISSUE-01-retry-off-by-one.md").read_text(encoding="utf-8")
    assert InjectionScanner().scan(issue) == []


def test_diff_policy_flags_test_tampering_and_secrets():
    diff = (
        "+++ b/tests/test_runner.py\n+    pytest.mark.skip\n"
        "+++ b/src/taskflow/runner.py\n+open('debug_token.txt', 'w')\n"
    )
    problems = diff_policy_violations(diff)
    assert any("existing test file" in p for p in problems)
    assert any("secret file" in p for p in problems)
