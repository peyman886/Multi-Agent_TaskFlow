"""Regression tests for max_retries off-by-one bug in TaskRunner._execute_with_retries."""
from taskflow.hooks import AuditLogHook, HookEvent, HookManager
from taskflow.models import TaskSpec, TaskStatus, Workflow
from taskflow.runner import TaskRunner

def test_max_retries_zero_results_in_one_attempt():
    """max_retries=0 should execute exactly 1 attempt."""
    call_count = []

    def handler(params, up):
        call_count.append(1)
        raise RuntimeError('always fails')
    registry = {'fail': handler}
    wf = Workflow(name='zero_retries')
    wf.add_task(TaskSpec(name='step1', command='fail', max_retries=0))
    report = TaskRunner(registry=registry).run(wf)
    assert report.results['step1'].status == TaskStatus.FAILED
    assert report.results['step1'].attempts == 1
    assert len(call_count) == 1

def test_max_retries_one_allows_two_attempts():
    """max_retries=1 should allow 1 initial + 1 retry = 2 total attempts."""
    call_count = []

    def handler(params, up):
        call_count.append(1)
        if len(call_count) < 2:
            raise RuntimeError('fail first time')
        return 'success'
    registry = {'flaky': handler}
    wf = Workflow(name='one_retry')
    wf.add_task(TaskSpec(name='step1', command='flaky', max_retries=1))
    report = TaskRunner(registry=registry).run(wf)
    assert report.succeeded is True
    assert report.results['step1'].status == TaskStatus.SUCCESS
    assert report.results['step1'].attempts == 2
    assert len(call_count) == 2

def test_max_retries_two_allows_three_attempts():
    """max_retries=2 should allow 1 initial + 2 retries = 3 total attempts."""
    call_count = []

    def handler(params, up):
        call_count.append(1)
        if len(call_count) < 3:
            raise RuntimeError('fail first two times')
        return 'success'
    registry = {'flaky': handler}
    wf = Workflow(name='two_retries')
    wf.add_task(TaskSpec(name='step1', command='flaky', max_retries=2))
    report = TaskRunner(registry=registry).run(wf)
    assert report.succeeded is True
    assert report.results['step1'].status == TaskStatus.SUCCESS
    assert report.results['step1'].attempts == 3
    assert len(call_count) == 3

def test_max_retries_two_fails_after_three_attempts():
    """max_retries=2 should fail after 3 attempts when handler always fails."""
    call_count = []

    def handler(params, up):
        call_count.append(1)
        raise RuntimeError('always fails')
    registry = {'fail': handler}
    wf = Workflow(name='two_retries_fail')
    wf.add_task(TaskSpec(name='step1', command='fail', max_retries=2))
    report = TaskRunner(registry=registry).run(wf)
    assert report.results['step1'].status == TaskStatus.FAILED
    assert report.results['step1'].attempts == 3
    assert len(call_count) == 3

def test_on_retry_hook_not_emitted_on_success():
    """HookEvent.ON_RETRY should not be emitted when task succeeds on first attempt."""
    hook_manager = HookManager()
    audit = AuditLogHook()
    hook_manager.subscribe_all(audit)
    registry = {'ok': lambda params, up: 'done'}
    wf = Workflow(name='no_retry')
    wf.add_task(TaskSpec(name='step1', command='ok', max_retries=2))
    TaskRunner(registry=registry, hooks=hook_manager).run(wf)
    retry_events = [e for e in audit.events_for_task('step1') if e['event'] == HookEvent.ON_RETRY]
    assert len(retry_events) == 0
