"""Package 4 of 2.0.0b2: rules reach everything, tools are made of tools, nothing flickers."""

import json
from datetime import timedelta

import pytest

from core_contracts import library, tool_runs
from core_contracts.blueprint_changes import HUMAN, execute
from core_contracts.model import canonical
from core_contracts.rules.composite import bind, gather
from tests.conftest import activate
from tests.test_runtime import obs
from tests.test_tool_runs import ROOT, executor, explain, install  # noqa: F401
from tests.test_toolbox_matrix import (
    SEQUENCE,
    answer,
    commit,
    contract,
    observe,
    switch,
    wire_sources,
)

SWITCH = library.tools()["press_switch@1"]
HOST = (ROOT / "composite/host.yaml").read_text(encoding="utf-8")
TEXT = {
    "name": "Beispiel",
    "description": "Ein Beispiel.",
    "help": "Wähle etwas.",
    "diagnosis": "Es gilt {result}.",
    "unavailable": "Etwas fehlt.",
}


def port(kind, **extra):
    return {"type": kind, "label": "Angabe", "help": "Wähle etwas.", **extra}


def tool(name, steps, *, version=1, inputs=None, outputs=None, cases=None, **spec):
    """A composite tool on one number; every stage adds one."""
    return json.dumps(
        {
            "kind": "tool",
            "category": "composite",
            "id": name,
            "interface": 1,
            "version": version,
            "origin": "local",
            "text": TEXT,
            "inputs": inputs or {"value": port("integer", minimum=0, maximum=100)},
            "settings": {},
            "outputs": outputs or {"result": port("integer", minimum=0, maximum=100)},
            "requires": {"tool": 1},
            "cost": "small",
            "spec": {"steps": steps, **spec},
            "tests": {"cases": cases},
        },
        ensure_ascii=False,
    )


def stage(name, below=None, version=1, add=1, depth=1):
    steps = {"result": {"expr": f"value + {add}"}}
    if below:
        steps = {
            "inner": {"use": below, "take": "result", "with": {"value": "value"}},
            "result": {"expr": f"inner + {add}"},
        }
    return tool(
        name,
        steps,
        version=version,
        cases=[
            {
                "case": "one",
                "input": {"value": 1},
                "expect": {"status": "valid", "result": 1 + depth},
            },
            {
                "case": "two",
                "input": {"value": 2},
                "expect": {"status": "valid", "result": 2 + depth},
            },
            {
                "case": "missing",
                "input": {"value": None},
                "expect": {"status": "unknown", "reason": "input_unavailable"},
            },
        ],
    )


def blueprint(name, inputs, steps, output, cases, defaults, **extra):
    return json.dumps(
        {
            "kind": "contract_blueprint",
            "id": name,
            "version": 1,
            "interface": 1,
            "origin": "local",
            "text": TEXT,
            "inputs": {k: {"required": True, "quality": "valid", **p} for k, p in inputs.items()},
            "settings": extra.pop("settings", {}),
            "outputs": {"result": output},
            "requires": {"formula": 1, "tool": 1},
            "cost": "small",
            "compute": {
                "missing": {"status": "unknown", "reason": "input_unavailable"},
                "guards": [],
                "steps": steps,
                "return": ["result"],
            },
            "state": {},
            "schedule": {"on": ["input_change", "settings_change", "start_up"]},
            "tests": {
                "defaults": defaults,
                "cases": [{"now": "2030-01-01T12:00:00Z", **case} for case in cases],
            },
            **extra,
        },
        ensure_ascii=False,
    )


def pocket_knife():
    return blueprint(
        "pocket_knife",
        {"value": port("integer", minimum=0, maximum=100)},
        {"result": {"use": "knife@1", "take": "result", "with": {"value": "value"}}},
        port("integer", minimum=0, maximum=100),
        [
            {"case": "one", "expect": {"status": "valid", "result": 4}},
            {"case": "two", "input": {"value": 2}, "expect": {"status": "valid", "result": 5}},
            {
                "case": "missing",
                "input": {"value": None},
                "expect": {"status": "unknown", "reason": "input_unavailable"},
            },
        ],
        {"value": 1},
    )


CHAIN = {
    "shovel@1": stage("shovel"),
    "pickaxe@1": stage("pickaxe", "shovel@1", depth=2),
    "knife@1": stage("knife", "pickaxe@1", depth=3),
}


async def chained(runtime, config, contracts=("demo.first",)):
    source = pocket_knife()
    roles = wire_sources(config, source)
    await activate(runtime, config)
    bindings = [{"contract_id": name, "inputs": roles, "settings": {}} for name in contracts]
    await switch(runtime, {"source": source, "tools": CHAIN, "bindings": bindings})
    return roles


async def test_a_tool_of_a_tool_of_a_tool(runtime, config):
    roles = await chained(runtime, config)
    await observe(runtime, roles, {"value": 1})
    assert answer(runtime) == 4
    trace = (await explain(runtime))["result"]["trace"]
    assert {place: row["tool"] for place, row in trace.items()} == {
        "result": "knife@1",
        "result.inner": "pickaxe@1",
        "result.inner.inner": "shovel@1",
    }
    explained = await execute(runtime, "explain", {"target": "demo.first"}, HUMAN)
    assert {row["target"] for row in explained["versions"]} >= {"tool:shovel@1", "tool:knife@1"}
    stored = (await execute(runtime, "list", {}, HUMAN))["versions"]
    assert {row["id"] for row in stored} >= {"shovel", "pickaxe", "knife", "pocket_knife"}


async def test_a_new_lowest_tool_shows_everything_above_and_finds_the_way_back(runtime, config):
    roles = await chained(runtime, config, ("demo.first", "demo.second"))
    await observe(runtime, roles, {"value": 1})
    before = contract(runtime, "demo.first").type_version
    better = stage("shovel", version=2, add=1)
    chosen = [{"contract_id": "demo.first"}]
    plan = await execute(runtime, "preview", {"source": better, "bindings": chosen}, HUMAN)
    assert {row["target"]: row["issue"] for row in plan["effects"]["tools"]} == {
        "tool:pickaxe@1": None,
        "tool:knife@1": None,
    }
    assert {user["contract_id"] for user in plan["users"]} == {"demo.first", "demo.second"}
    done = await execute(runtime, "activate", commit(plan), HUMAN)
    assert answer(runtime) == 4 and answer(runtime, "demo.second") == 4
    uses = await execute(runtime, "uses", {"target": "tool:shovel@2"}, HUMAN)
    assert uses["contracts"] == ["demo.first"]
    # The files above stay as they were; only this contract stands on the new one.
    uses = await execute(runtime, "uses", {"target": "tool:shovel@1"}, HUMAN)
    assert uses["contracts"] == ["demo.second"]
    back = await execute(runtime, "preview", {"receipt": done["request_id"]}, HUMAN)
    await execute(runtime, "rollback", commit(back), HUMAN)
    assert contract(runtime, "demo.first").type_version == before
    assert contract(runtime, "demo.first").type_id == "blueprint.pocket_knife"


async def test_a_broken_lower_tool_is_named_before_anything_changes(runtime, config):
    await chained(runtime, config)
    wrong = stage("shovel", version=2, add=2, depth=2)
    plan = await execute(runtime, "preview", {"source": wrong, "bindings": []}, HUMAN)
    assert {row["target"]: row["issue"] for row in plan["effects"]["tools"]} == {
        "tool:pickaxe@1": "example_mismatch:one",
        "tool:knife@1": "example_mismatch:one",
    }
    with pytest.raises(ValueError, match="example_mismatch"):
        await execute(runtime, "preview", {"source": wrong}, HUMAN)
    assert answer(runtime) is None and contract(runtime, "demo.first").type_version


def knob(feed, settings=None):
    """Adds the own setting of a tool that is itself fed by the file above it."""
    inner = json.loads(stage("inner"))
    limit = port("integer", minimum=0, maximum=50, default=1)
    inner["settings"] = {"add": limit}
    inner["spec"]["steps"] = {"result": {"expr": "value + add"}}
    step = {"use": "inner@1", "take": "result", "with": {"value": "value", **feed}}
    outer = {"result": step | ({"settings": settings} if settings else {})}
    host = json.loads(
        blueprint(
            "host",
            {"value": port("integer", minimum=0, maximum=100)},
            outer,
            port("integer", minimum=0, maximum=200),
            [
                {"case": "one", "expect": {"status": "valid", "result": 8}},
                {
                    "case": "two",
                    "settings": {"more": 9},
                    "expect": {"status": "valid", "result": 10},
                },
                {
                    "case": "missing",
                    "input": {"value": None},
                    "expect": {"status": "unknown", "reason": "input_unavailable"},
                },
            ],
            {"value": 1},
            settings={"more": {**limit, "default": 7}},
        )
    )
    return json.dumps(host), {"inner@1": json.dumps(inner)}


async def test_an_own_setting_reaches_the_setting_of_a_tool(runtime, config):
    source, below = knob({"add": "more"})
    roles = wire_sources(config, source)
    await activate(runtime, config)
    binding = {"contract_id": "demo.first", "inputs": roles, "settings": {"more": 20}}
    await switch(runtime, {"source": source, "tools": below, "bindings": [binding]})
    await observe(runtime, roles, {"value": 5})
    assert answer(runtime) == 25
    for wrong in (
        knob({"add": "more"}, {"add": 3}),
        knob({"add": ["more"]}),
        knob({"less": "more"}),
    ):
        body = {"source": wrong[0], "tools": wrong[1], "bindings": []}
        with pytest.raises(ValueError, match="port_mismatch:result"):
            await execute(runtime, "preview", body, HUMAN)


def test_circles_and_towers_are_refused():
    ring = {"left@1": stage("left", "right@1"), "right@1": stage("right", "left@1")}
    with pytest.raises(ValueError, match="tool_cycle:left@1"):
        gather(["left@1"], ring.get)
    tower = {"t0@1": stage("t0")}
    for level in range(1, 9):
        tower[f"t{level}@1"] = stage(f"t{level}", f"t{level - 1}@1", depth=level + 1)
    assert len(bind(gather(["t7@1"], tower.get))) == 8
    with pytest.raises(ValueError, match="tool_depth"):
        gather(["t8@1"], tower.get)
    with pytest.raises(ValueError, match="unknown_tool:shovel@1"):
        gather(["pickaxe@1"], {"pickaxe@1": CHAIN["pickaxe@1"]}.get)


async def pressed(runtime, config):
    roles = wire_sources(config, HOST)
    await activate(runtime, config)
    binding = {"contract_id": "demo.first", "inputs": roles, "settings": {}}
    await switch(runtime, {"source": HOST, "bindings": [binding]})
    return roles


async def test_the_same_press_twice_switches_twice(runtime, config):
    roles = await pressed(runtime, config)
    for expected in (True, False, True):
        runtime.clock.advance(1)
        await observe(runtime, roles, {"press": "single"})
        assert answer(runtime) is expected


async def test_a_restart_or_an_outage_is_no_press(runtime, config):
    roles = await pressed(runtime, config)
    runtime.clock.advance(1)
    await observe(runtime, roles, {"press": "single"})
    assert answer(runtime) is True

    async def report(value, **update):
        event = obs(runtime, value).model_copy(
            update={
                "binding_id": "binding.press",
                "source_id": "source.press",
                "ingest_seq": next(SEQUENCE),
                **update,
            }
        )
        await runtime.submit("observation", event)

    # Home Assistant reads its current states again after a start.
    runtime.clock.advance(60)
    await report("single", observation_kind="snapshot")
    assert answer(runtime) is True
    await report(None, availability="unavailable")
    assert answer(runtime) is None
    runtime.clock.advance(60)
    await report("single")
    assert answer(runtime) is True
    runtime.clock.advance(1)
    await report("single")
    assert answer(runtime) is False


async def test_the_last_answer_stays_while_python_calculates(runtime, config, executor):  # noqa: F811
    roles, contracts = await install(runtime, config)
    await observe(runtime, roles, {"temperature": 20, "humidity": 50})
    assert answer(runtime) is None  # nothing to keep yet
    await tool_runs.run_pending(runtime, contracts)
    before = runtime.snapshot()["contracts"]["demo.first"]["fields"]["result"]
    assert before["value"] == 9.3
    runtime.clock.advance(10)
    await observe(runtime, roles, {"humidity": 60})
    during = runtime.snapshot()["contracts"]["demo.first"]["fields"]["result"]
    assert during["value"] == 9.3 and during["measured_at"] == before["measured_at"]
    assert during["evidence"] == before["evidence"]
    assert (await explain(runtime))["result"]["reason"] == "calculation_pending"
    assert await tool_runs.run_pending(runtime, contracts) == 1
    assert answer(runtime) == 12


async def test_waiting_ends_after_half_a_minute(runtime, config, executor):  # noqa: F811
    roles, contracts = await install(runtime, config)
    await observe(runtime, roles, {"temperature": 20, "humidity": 50})
    await tool_runs.run_pending(runtime, contracts)
    await observe(runtime, roles, {"humidity": 60})
    runtime.clock.advance(20)
    # A newer value asks anew, but the wait goes on from its first moment.
    await observe(runtime, roles, {"humidity": 70})
    assert answer(runtime) == 9.3
    runtime.clock.advance(9.5)
    await runtime.submit("tick")
    assert answer(runtime) == 9.3
    runtime.clock.advance(0.5)
    await runtime.submit("tick")
    assert answer(runtime) is None
    assert await tool_runs.run_pending(runtime, contracts) == 1
    assert answer(runtime) == 14.4


async def test_a_lost_source_is_never_bridged(runtime, config, executor):  # noqa: F811
    roles, contracts = await install(runtime, config)
    await observe(runtime, roles, {"temperature": 20, "humidity": 50})
    await tool_runs.run_pending(runtime, contracts)
    gone = obs(runtime, None).model_copy(
        update={
            "binding_id": "binding.humidity",
            "source_id": "source.humidity",
            "ingest_seq": next(SEQUENCE),
            "availability": "unavailable",
        }
    )
    await runtime.submit("observation", gone)
    assert answer(runtime) is None


CALENDAR = {
    "window_start": "2030-01-01T00:00:00+00:00",
    "window_end": "2030-01-09T00:00:00+00:00",
    "events": [
        {
            "key": "a:1",
            "summary": "Papiertonne",
            "start": "2030-01-02T23:00:00+00:00",
            "end": "2030-01-03T23:00:00+00:00",
            "all_day": True,
            "location": "",
        },
        {
            "key": "b:1",
            "summary": "Zahnarzt",
            "start": "2030-01-03T09:00:00+00:00",
            "end": "2030-01-03T10:00:00+00:00",
            "all_day": False,
            "location": "Musterstadt",
        },
    ],
}


DAY = [
    {
        "name": row["summary"],
        **{key: row[key] for key in ("start", "end", "all_day", "location")},
        "calendar": "waste",
    }
    for row in CALENDAR["events"]
]


def bins():
    source = library.tools()["occasions@1"]
    head = json.loads(canonical(__import__("yaml").safe_load(source)))
    head.update(id="bins")
    head["spec"] = {"calendars": ["waste"], "words": [{"contains": "tonne", "name": "Müll"}]}
    head["outputs"]["events"] = port("list")
    feed = {"calendars": [{"id": "waste", "value": CALENDAR}]}
    head["tests"] = {
        "cases": [
            {"case": "bin", "input": {**feed, "date": "2030-01-03"},
             "expect": {"status": "valid", "occasions": "Müll", "count": 1, "date": "2030-01-03",
                         "events": DAY}},
            {"case": "none", "input": {**feed, "date": "2030-01-05"},
             "expect": {"status": "valid", "occasions": "", "count": 0, "date": "2030-01-05", "events": []}},
            {"case": "beyond", "input": {**feed, "date": "2030-02-05"},
             "expect": {"status": "unknown", "reason": "calendar_not_covered"}},
            {"case": "missing", "input": {"calendars": [{"id": "waste", "value": None}],
                                          "date": "2030-01-03"},
             "expect": {"status": "unknown", "reason": "calendar_missing:waste"}},
        ]
    }  # fmt: skip
    return json.dumps(head, ensure_ascii=False)


async def test_a_real_calendar_reaches_a_rule(runtime, config):
    source = blueprint(
        "bin_day",
        {"waste": port("object")},
        {
            "result": {
                "use": "bins@1",
                "take": "events",
                "with": {"calendars": ["waste"]},
            },
        },
        port("list"),
        [
            {
                "case": "bin",
                "now": "2030-01-03T08:00:00Z",
                "expect": {"status": "valid", "result": DAY, "next_due": "2030-01-03T23:00:00Z"},
            },
            {
                "case": "free",
                "now": "2030-01-06T08:00:00Z",
                "expect": {"status": "valid", "result": []},
            },
            {
                "case": "missing",
                "input": {"waste": None},
                "expect": {"status": "unknown", "reason": "input_unavailable"},
            },
        ],
        {"waste": CALENDAR},
    )
    roles = wire_sources(config, source)
    await activate(runtime, config)
    binding = {"contract_id": "demo.first", "inputs": roles, "settings": {}}
    await switch(runtime, {"source": source, "tools": {"bins@1": bins()}, "bindings": [binding]})
    now = runtime.clock.now_utc()
    shifted = {
        "window_start": (now - timedelta(days=1)).isoformat(),
        "window_end": (now + timedelta(days=3)).isoformat(),
        "events": [
            {
                **CALENDAR["events"][0],
                "start": (now - timedelta(hours=1)).isoformat(),
                "end": (now + timedelta(hours=1)).isoformat(),
            }
        ],
    }
    await observe(runtime, roles, {"waste": shifted})
    (event,) = answer(runtime)
    assert event["name"] == "Papiertonne" and event["calendar"] == "waste"


async def test_a_trial_reads_now_and_the_past_and_changes_nothing(runtime, config):
    roles = await pressed(runtime, config)
    await observe(runtime, roles, {"press": "single"})
    for _ in range(3):
        runtime.clock.advance(3600)
        await observe(runtime, roles, {"press": "single"})
    revision, seq = runtime.state.active_revision, runtime.state.publication_seq
    before = canonical(runtime.snapshot()["contracts"])
    body = {"source": SWITCH, "inputs": {"press": roles["press"]}, "days": 1}
    found = await execute(runtime, "trial", body, HUMAN)
    assert (
        found["now"]["status"] == "valid" and found["now"]["inputs"]["press"]["status"] == "valid"
    )
    changes = found["past"]["changes"]
    assert [row["outputs"].get("on") for row in changes if row["status"] == "valid"] == [
        True, False, True, False,
    ]  # fmt: skip
    assert not found["past"]["stopped"] and found["past"]["without_history"] == []
    whole = await execute(
        runtime, "trial", {"source": HOST, "inputs": {"press": roles["press"]}, "days": 7}, HUMAN
    )
    assert [r["outputs"]["result"] for r in whole["past"]["changes"] if r["outputs"]] == [
        True, False, True, False,
    ]  # fmt: skip
    # A field of a contract is as good a source as a device.
    again = {"source": pocket_knife(), "tools": CHAIN, "inputs": {"value": "demo.first.result"}}
    with pytest.raises(ValueError, match="invalid_type"):
        await execute(runtime, "trial", again, HUMAN)
    assert canonical(runtime.snapshot()["contracts"]) == before
    assert (runtime.state.active_revision, runtime.state.publication_seq) == (revision, seq)
    with pytest.raises(ValueError, match="invalid_range"):
        await execute(runtime, "trial", {**body, "days": 8}, HUMAN)
    with pytest.raises(ValueError, match="not_found"):
        await execute(runtime, "trial", {**body, "inputs": {"press": "source.none"}}, HUMAN)


async def test_a_trial_uses_your_settings_and_shows_every_step(runtime, config):
    await activate(runtime, config)
    source = next(row for row in library.recipes() if "id: room_is_dark" in row)
    body = {"source": source, "settings": {"winter_dark": 77}}
    now = (await execute(runtime, "trial", body, HUMAN))["now"]
    # Nothing is connected, so there is no answer; the steps before it still explain why.
    assert (now["status"], now["reason"]) == ("unknown", "input_unavailable")
    assert now["steps"]["dark_outside"] == 77
    assert "value" not in now["steps"]
    body["settings"] = {"unheard_of": 1}
    with pytest.raises(ValueError, match="unknown_setting"):
        await execute(runtime, "trial", body, HUMAN)


async def test_a_trial_runs_python_too(runtime, config, executor):  # noqa: F811
    roles, _ = await install(runtime, config)
    await observe(runtime, roles, {"temperature": 20, "humidity": 50})
    runtime.clock.advance(60)
    await observe(runtime, roles, {"humidity": 60})
    source = library.tools()["dew_point_exact@1"]
    found = await execute(runtime, "trial", {"source": source, "inputs": roles, "days": 1}, HUMAN)
    assert found["now"]["outputs"] == {"dew_point": 12}
    assert [r["outputs"] for r in found["past"]["changes"] if r["outputs"]] == [
        {"dew_point": 9.3},
        {"dew_point": 12},
    ]


async def test_everything_usable_is_listed_with_its_value(runtime, config):
    roles = await pressed(runtime, config)
    await observe(runtime, roles, {"press": "single"})
    rows = {r["ref"]: r for r in (await execute(runtime, "usable", {}, HUMAN))["rows"]}
    assert rows["source.press"]["value"] == "single" and rows["source.press"]["type"] == "text"
    assert rows["demo.first.result"]["value"] is True
    assert rows["demo.first.result"]["type"] == "bool"


async def test_a_source_without_a_declared_type_can_be_used_too(runtime, config):
    source = blueprint(
        "louder",
        {"level": port("integer", minimum=0, maximum=10)},
        {"result": {"expr": "level + 1"}},
        port("integer", minimum=0, maximum=100),
        [
            {"case": "one", "expect": {"status": "valid", "result": 2}},
            {"case": "two", "input": {"level": 2}, "expect": {"status": "valid", "result": 3}},
            {
                "case": "missing",
                "input": {"level": None},
                "expect": {"status": "unknown", "reason": "input_unavailable"},
            },
        ],
        {"level": 1},
    )
    roles = wire_sources(config, source)
    config["sources"][-1].update(value_schema=None, source_type="state")
    await activate(runtime, config)
    binding = {"contract_id": "demo.first", "inputs": roles, "settings": {}}
    await switch(runtime, {"source": source, "bindings": [binding]})
    await observe(runtime, roles, {"level": 4})
    assert answer(runtime) == 5
    # What does not fit the port is an honest "unknown", never a guess.
    runtime.clock.advance(1)
    await observe(runtime, roles, {"level": "laut"})
    assert answer(runtime) is None
