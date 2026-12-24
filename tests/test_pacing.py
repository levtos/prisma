"""The calculation interval a blueprint may ask for: requirements chapter 10, "Rechentakt"."""

import json
from datetime import datetime

import pytest

from core_contracts import library, tool_runs
from core_contracts.blueprint_changes import HUMAN, execute
from core_contracts.extension_actions import refusal
from core_contracts.rules.blueprint import compile_blueprint
from core_contracts.rules.document import Schedule, parse_blueprint
from core_contracts.runtime import Runtime
from tests.conftest import activate
from tests.test_tool_runs import InProcess, host
from tests.test_tool_runs import executor as executor
from tests.test_toolbox_matrix import ROOT, answer, observe, switch, wire_sources


def average(**schedule):
    """Two numbers and a switch; the answer is plain arithmetic."""
    number = {"type": "number", "minimum": 0, "maximum": 1000, "label": "Wert", "help": "Ein Wert."}
    bound = {"required": True, "quality": "valid"}
    case = {"now": "2030-01-01T12:00:00Z"}
    return json.dumps(
        {
            "kind": "contract_blueprint",
            "id": "paced",
            "version": 1,
            "interface": 1,
            "origin": "local",
            "text": {
                "name": "Mittel",
                "description": "Mittelt zwei Werte.",
                "help": "Wähle zwei Werte.",
                "diagnosis": "Mittel: {result}.",
                "unavailable": "Prüfe die Quellen.",
            },
            "inputs": {
                "first": {**number, **bound},
                "second": {**number, **bound},
                "active": {
                    "type": "boolean",
                    "label": "Aktiv",
                    "help": "Ja oder Nein.",
                    **bound,
                },
            },
            "settings": {},
            "outputs": {"result": {**number, "maximum": 2000}},
            "requires": {"formula": 1},
            "cost": "small",
            "compute": {
                "missing": {"status": "unknown", "reason": "input_unavailable"},
                "guards": [{"require": "active", "otherwise": "paused"}],
                "steps": {"result": {"expr": "(first + second) / 2"}},
                "return": ["result"],
            },
            "state": {},
            "schedule": {"on": ["input_change", "settings_change", "start_up"], **schedule},
            "tests": {
                "defaults": {"first": 10, "second": 20, "active": True},
                "cases": [
                    {"case": "plain", **case, "expect": {"status": "valid", "result": 15}},
                    {
                        "case": "high",
                        **case,
                        "input": {"first": 40},
                        "expect": {"status": "valid", "result": 30},
                    },
                    {
                        "case": "missing",
                        **case,
                        "input": {"first": None},
                        "expect": {"status": "unknown", "reason": "input_unavailable"},
                    },
                ],
            },
        }
    )


async def install(runtime, config, source):
    roles = wire_sources(config, source)
    await activate(runtime, config)
    binding = {"contract_id": "demo.first", "inputs": roles, "settings": {}}
    await switch(runtime, {"source": source, "bindings": [binding]})
    return roles


async def calculated(runtime):
    """Seconds since the start at which the contract was calculated."""
    rows = [
        row["evaluation"]["at"]
        for key, row in runtime.store.state.tables["contract_state_history"].items()
        if key.endswith(":demo.first") and row.get("evaluation")
    ]
    return sorted({datetime.fromisoformat(at) for at in rows})


async def later(runtime, seconds):
    runtime.clock.advance(seconds)
    await runtime.submit("tick")


async def test_values_every_two_seconds_are_calculated_every_ten(runtime, config):
    roles = await install(runtime, config, average(min_interval_s=10))
    await observe(runtime, roles, {"first": 0, "second": 0, "active": True})
    await later(runtime, 60)
    start = runtime.clock.now_utc()
    seen = {}
    for number in range(31):
        if number:
            await later(runtime, 2)
        await observe(runtime, roles, {"first": 100 + number})
        seen[number * 2] = answer(runtime)
    # The first value counts at once, later ones never move the next date.
    dates = [(at - start).total_seconds() for at in await calculated(runtime) if at >= start]
    assert dates == [0, 10, 20, 30, 40, 50, 60]
    assert seen[0] == seen[8] == 50
    # At a date the newest value before it counts; the value of that very moment is next.
    assert seen[10] == seen[18] == (100 + 4) / 2
    assert seen[60] == (100 + 29) / 2
    # The last value is never forgotten, although none follows.
    await later(runtime, 10)
    assert answer(runtime) == (100 + 30) / 2
    count = len(await calculated(runtime))
    await later(runtime, 60)
    assert len(await calculated(runtime)) == count


async def test_without_an_interval_every_value_counts(runtime, config):
    roles = await install(runtime, config, average())
    await observe(runtime, roles, {"first": 0, "second": 0, "active": True})
    for value in (10, 20, 30):
        runtime.clock.advance(1)
        await observe(runtime, roles, {"first": value})
        assert answer(runtime) == value / 2


async def test_states_and_lost_quality_do_not_wait(runtime, config):
    roles = await install(runtime, config, average(min_interval_s=600))
    await observe(runtime, roles, {"first": 10, "second": 20, "active": True})
    runtime.clock.advance(1)
    await observe(runtime, roles, {"first": 30})
    assert answer(runtime) == 15
    await observe(runtime, roles, {"active": False})
    assert answer(runtime) is None
    await observe(runtime, roles, {"active": True})
    # The state brings the waiting number along.
    assert answer(runtime) == 25
    runtime.clock.advance(1)
    await observe(runtime, roles, {"first": "unavailable"})
    assert answer(runtime) is None
    await observe(runtime, roles, {"first": 50})
    assert answer(runtime) == 35


async def test_an_expiring_answer_is_renewed_in_time(runtime, config):
    source = average(min_interval_s=3600)
    roles = wire_sources(config, source)
    for entry in config["sources"]:
        if entry["source_id"] in roles.values():
            entry["freshness"] = {**entry["freshness"], "mode": "periodic_ttl", "interval_s": 100}
    await activate(runtime, config)
    binding = {"contract_id": "demo.first", "inputs": roles, "settings": {}}
    await switch(runtime, {"source": source, "bindings": [binding]})
    await observe(runtime, roles, {"first": 10, "second": 20, "active": True})
    for _ in range(12):
        await later(runtime, 30)
        await observe(runtime, roles, {"first": 30, "second": 20, "active": True})
        assert answer(runtime) is not None
    assert answer(runtime) == 25


async def test_under_load_a_value_waits_at_most_as_long_as_allowed(runtime, config):
    roles = await install(runtime, config, average(min_interval_s=10, max_wait_s=30))
    await observe(runtime, roles, {"first": 0, "second": 0, "active": True})
    await later(runtime, 60)
    await observe(runtime, roles, {"first": 2})
    runtime.load_guard.state = "angespannt"
    await later(runtime, 1)
    await observe(runtime, roles, {"first": 4})
    runtime.load_guard.state = "normal"
    await later(runtime, 28)
    await observe(runtime, roles, {"first": 6})
    assert answer(runtime) == 1
    await later(runtime, 2)
    assert answer(runtime) == 3


async def test_a_slow_calculation_still_reaches_an_answer(runtime, config, executor):
    assert isinstance(executor, InProcess)
    head = parse_blueprint(host())
    head["schedule"]["min_interval_s"] = 10
    roles = await install(runtime, config, json.dumps(head))
    contracts = tool_runs.python_contracts(runtime.config)
    await observe(runtime, roles, {"temperature": 20, "humidity": 50})
    # A newer value arrives while the first is being calculated.
    runtime.clock.advance(2)
    await observe(runtime, roles, {"humidity": 60})
    assert await tool_runs.run_pending(runtime, contracts) == 1
    assert answer(runtime) == 9.3
    await later(runtime, 9)
    assert await tool_runs.run_pending(runtime, contracts) == 1
    assert answer(runtime) == 12


async def test_a_start_calculates_at_once(runtime, config):
    roles = await install(runtime, config, average(min_interval_s=600))
    await observe(runtime, roles, {"first": 10, "second": 20, "active": True})
    runtime.clock.advance(1)
    await observe(runtime, roles, {"first": 30})
    assert answer(runtime) == 15
    await runtime.stop()
    restarted = Runtime(runtime.store, runtime.clock, runtime.types)
    await restarted.start()
    restarted.clock.advance(1)
    try:
        await observe(restarted, roles, {"first": 30, "second": 20, "active": True})
        assert answer(restarted) == 25
    finally:
        await restarted.stop()


@pytest.mark.parametrize("category", ["accumulator", "pattern", "state_machine", "timer", "window"])
async def test_nothing_that_remembers_may_skip_values(category):
    path = ROOT / f"{category}/host.yaml"
    head = parse_blueprint(path.read_text(encoding="utf-8"))
    head["schedule"]["min_interval_s"] = 10
    tools = tuple(sorted(library.tools().items()))
    with pytest.raises(ValueError, match="pace_remembers") as refused:
        compile_blueprint(json.dumps(head), tools)
    assert "jeden Wert" in refusal(refused.value)["message"]


@pytest.mark.parametrize("schedule", [{"max_wait_s": 5}, {"min_interval_s": 10, "max_wait_s": 5}])
def test_limits_must_fit(schedule):
    with pytest.raises(ValueError, match="pace_interval"):
        compile_blueprint(average(**schedule))


def test_older_blueprints_keep_their_meaning():
    assert set(Schedule().model_dump()) == {
        "on",
        "next",
        "before_interval",
        "on_missing_or_expired",
        "on_invalid",
    }


async def test_preview_accepts_the_interval(runtime, config):
    source = average(min_interval_s=10, max_wait_s=30)
    wire_sources(config, source)
    await activate(runtime, config)
    plan = await execute(runtime, "preview", {"source": source}, HUMAN)
    assert plan["cases"] == ["plain", "high", "missing"]
