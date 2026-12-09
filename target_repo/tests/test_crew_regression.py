"""Regression tests for ResultCache key computation and TaskRunner cache wiring."""

from taskflow.cache import ResultCache
from taskflow.models import TaskSpec, TaskStatus, Workflow, WorkflowConfig
from taskflow.runner import TaskRunner


def test_compute_key_is_order_independent_but_param_sensitive():
    cache = ResultCache()
    t1 = TaskSpec(name="op", command="calc", params={"a": 1, "b": 2})
    t2 = TaskSpec(name="op", command="calc", params={"b": 2, "a": 1})
    t3 = TaskSpec(name="op", command="calc", params={"a": 1, "b": 99})

    assert cache.compute_key(t1) == cache.compute_key(t2)
    assert cache.compute_key(t1) != cache.compute_key(t3)


def test_compute_key_includes_upstream_outputs():
    cache = ResultCache()
    task = TaskSpec(name="op", command="calc", params={"a": 1})

    assert cache.compute_key(task, upstream_outputs={"dep": 1}) != cache.compute_key(
        task, upstream_outputs={"dep": 2}
    )
    assert cache.compute_key(task, upstream_outputs=None) == cache.compute_key(
        task, upstream_outputs={}
    )


class _RecordingCache(ResultCache):
    """ResultCache that records the upstream_outputs passed to compute_key."""

    def __init__(self) -> None:
        super().__init__()
        self.calls = {}

    def compute_key(self, task, upstream_outputs=None):
        self.calls[task.name] = upstream_outputs
        return super().compute_key(task, upstream_outputs=upstream_outputs)


def test_runner_forwards_upstream_outputs_to_compute_key():
    registry = {
        "produce": lambda params, up: params["n"] * 2,
        "add_ten": lambda params, up: up["step1"] + 10,
    }
    wf = Workflow(name="math")
    wf.add_task(TaskSpec(name="step1", command="produce", params={"n": 5}))
    wf.add_task(TaskSpec(name="step2", command="add_ten", depends_on=["step1"]))

    cache = _RecordingCache()
    report = TaskRunner(
        registry=registry, cache=cache, config=WorkflowConfig(max_workers=1)
    ).run(wf)

    assert report.succeeded is True
    assert cache.calls["step2"] == {"step1": 10}


def test_unchanged_inputs_still_hit_existing_cache_entry():
    registry = {"produce": lambda params, up: params["n"] * 2}
    wf = Workflow(name="stable")
    wf.add_task(TaskSpec(name="step1", command="produce", params={"n": 5}, cacheable=True))

    cache = ResultCache()
    runner = TaskRunner(
        registry=registry,
        cache=cache,
        config=WorkflowConfig(max_workers=1, enable_cache=True),
    )

    first = runner.run(wf)
    second = runner.run(wf)

    assert first.results["step1"].status == TaskStatus.SUCCESS
    assert second.results["step1"].status == TaskStatus.CACHED
    assert second.results["step1"].output == 10


def test_changed_params_or_upstream_outputs_do_not_reuse_stale_cache():
    registry = {
        "op": lambda params, up: params["b"],
        "produce": lambda params, up: params["n"],
        "consume": lambda params, up: up["src"] * 10,
    }
    cache = ResultCache()
    runner = TaskRunner(
        registry=registry,
        cache=cache,
        config=WorkflowConfig(max_workers=1, enable_cache=True),
    )

    # Params change between runs must not serve the stale cached output.
    wf_a = Workflow(name="params_a")
    wf_a.add_task(TaskSpec(name="t", command="op", params={"a": 1, "b": 2}, cacheable=True))
    wf_b = Workflow(name="params_b")
    wf_b.add_task(TaskSpec(name="t", command="op", params={"a": 1, "b": 99}, cacheable=True))

    first = runner.run(wf_a)
    second = runner.run(wf_b)

    assert first.results["t"].output == 2
    assert second.results["t"].status == TaskStatus.SUCCESS
    assert second.results["t"].output == 99

    # Upstream output change between runs must not serve the stale cached output.
    def build(n):
        wf = Workflow(name=f"upstream_{n}")
        wf.add_task(TaskSpec(name="src", command="produce", params={"n": n}, cacheable=True))
        wf.add_task(
            TaskSpec(name="sink", command="consume", depends_on=["src"], cacheable=True)
        )
        return wf

    up_first = runner.run(build(1))
    up_second = runner.run(build(2))

    assert up_first.results["sink"].output == 10
    assert up_second.results["sink"].status == TaskStatus.SUCCESS
    assert up_second.results["sink"].output == 20
