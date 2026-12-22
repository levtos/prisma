"""A Python step in a running contract: asked, calculated outside the writer, written back.

The executor of package 4 is replaced by an in-process one here; its isolation has its own
tests. The tool file is the shipped dew point.
"""

import json
from datetime import timedelta

import pytest

from core_contracts import library, slots, tool_runs
from core_contracts.blueprint_changes import HUMAN, execute
from core_contracts.rules.document import parse_blueprint
from core_contracts.rules.python_tool import check_reply
from tests.conftest import activate
from tests.test_toolbox_matrix import (
    ROOT,
    answer,
    commit,
    observe,
    switch,
    wire_sources,
)


class InProcess:
    """Runs the shipped, reviewed tool here instead of in the separate process."""

    def __init__(self):
        self.calls = 0
        self.broken = False

    async def calculate(self, tool, call, now):
        self.calls += 1
        if self.broken:
            raise ConnectionError
        namespace: dict = {}
        exec(compile(tool.source, "tool", "exec"), namespace)
        return check_reply(tool, namespace[tool.header.compute.entry](call), now)


@pytest.fixture
def executor(monkeypatch):
    fake = InProcess()
    monkeypatch.setitem(slots.EXECUTORS, "python", fake)
    return fake


def host():
    """The calculation host, pointed at the Python twin of the dew point."""
    source = (ROOT / "calculation/host.yaml").read_text(encoding="utf-8")
    source = source.replace("dew_point@1", "dew_point_exact@1")
    head = parse_blueprint(source)
    head["outputs"]["result"].update(minimum=-100, maximum=60)
    now = "2030-01-01T12:00:00Z"
    head["tests"]["cases"] = [
        {"case": "mild", "now": now, "expect": {"status": "valid", "result": 12}},
        {
            "case": "saturated",
            "now": now,
            "input": {"humidity": 100},
            "expect": {"status": "valid", "result": 20},
        },
        {
            "case": "missing",
            "now": now,
            "input": {"humidity": None},
            "expect": {"status": "unknown", "reason": "input_unavailable"},
        },
    ]
    return json.dumps(head)


async def install(runtime, config):
    source = host()
    roles = wire_sources(config, source)
    await activate(runtime, config)
    binding = {"contract_id": "demo.first", "inputs": roles, "settings": {}}
    await switch(runtime, {"source": source, "bindings": [binding]})
    return roles, tool_runs.python_contracts(runtime.config)


async def explain(runtime):
    return (await execute(runtime, "explain", {"target": "demo.first"}, HUMAN))["trace"]


async def test_python_step_answers_after_one_round(runtime, config, executor):
    roles, contracts = await install(runtime, config)
    assert list(contracts) == ["demo.first"]
    await observe(runtime, roles, {"temperature": 20, "humidity": 50})
    assert answer(runtime) is None
    assert (await explain(runtime))["result"]["reason"] == "calculation_pending"
    assert await tool_runs.run_pending(runtime, contracts) == 1
    assert answer(runtime) == 9.3
    asked = executor.calls
    await runtime.submit("tick")
    assert await tool_runs.run_pending(runtime, contracts) == 0 and executor.calls == asked
    await observe(runtime, roles, {"humidity": 60})
    assert await tool_runs.run_pending(runtime, contracts) == 1
    assert answer(runtime) == 12


async def test_answer_for_old_inputs_is_dropped(runtime, config, executor):
    roles, contracts = await install(runtime, config)
    await observe(runtime, roles, {"temperature": 20, "humidity": 50})
    memory = tool_runs.memory_of(runtime.state, "demo.first")
    ((step, request),) = memory["requests"].items()
    await observe(runtime, roles, {"humidity": 90})
    stale = ("demo.first", step, "x", request["digest"], {"status": "valid", "outputs": {}})
    assert await runtime.submit("extension_result", stale) is False
    assert await tool_runs.run_pending(runtime, contracts) == 1
    assert answer(runtime) == 18.3


async def test_broken_executor_is_retried_later_not_in_a_loop(runtime, config, executor):
    roles, contracts = await install(runtime, config)
    executor.broken = True
    await observe(runtime, roles, {"temperature": 20, "humidity": 50})
    asked = executor.calls
    assert await tool_runs.run_pending(runtime, contracts) == 1
    assert (await explain(runtime))["result"]["reason"] == "python_failed"
    assert await tool_runs.run_pending(runtime, contracts) == 0
    assert executor.calls == asked + 1
    executor.broken = False
    runtime.clock.advance(timedelta(minutes=1).total_seconds())
    await runtime.submit("tick")
    assert await tool_runs.run_pending(runtime, contracts) == 1
    assert answer(runtime) == 9.3


async def test_without_executor_nothing_is_activated(runtime, config, monkeypatch):
    monkeypatch.delitem(slots.EXECUTORS, "python", raising=False)
    source = host()
    roles = wire_sources(config, source)
    await activate(runtime, config)
    binding = {"contract_id": "demo.first", "inputs": roles, "settings": {}}
    with pytest.raises(ValueError, match="python_unavailable"):
        await execute(runtime, "preview", {"source": source, "bindings": [binding]}, HUMAN)
    assert runtime.state.active_revision == 1


async def test_python_tool_examples_run_before_it_becomes_a_version(runtime, config, executor):
    await activate(runtime, config)
    source = library.tools()["dew_point_exact@1"]
    newer = source.replace("# version: 1", "# version: 2")
    wrong = newer.replace("dew_point: 9.3", "dew_point: 9.4")
    with pytest.raises(ValueError, match="example_mismatch:mild"):
        await execute(runtime, "preview", {"source": wrong}, HUMAN)
    plan = await execute(runtime, "preview", {"source": newer}, HUMAN)
    assert plan["cases"] == ["mild", "warm", "no_water", "missing"]
    await execute(runtime, "activate", commit(plan), HUMAN)
    listed = (await execute(runtime, "list", {}, HUMAN))["versions"]
    assert [(v["id"], v["version"], v["kind"]) for v in listed] == [("dew_point_exact", 2, "tool")]
