"""The shipped rules that can be read and changed: day phase, calendar day, dark room."""

from datetime import UTC, date, datetime, timedelta

import pytest

from core_contracts import day_phase_view, library, solar, tool_runs
from core_contracts.blueprint_changes import HUMAN, execute
from core_contracts.extension_tools import compiled, continued, verify
from core_contracts.rules.blueprint import Program
from core_contracts.rules.replacements import BLUEPRINTS
from tests.conftest import activate
from tests.test_tool_runs import executor  # noqa: F401
from tests.test_toolbox_matrix import observe, switch, wire_sources

PLACE = (50.0, 10.0)
ON_PLACE = {"latitude": 50, "longitude": 10}


def recipe(name):
    return next(
        s for s in library.recipes() if s.startswith(f"kind: contract_blueprint\nid: {name}\n")
    )


def program(name) -> Program:
    return compiled(recipe(name), library.tools())


def moment(text):
    return datetime.fromisoformat(text)


def field(runtime, name, key="demo.first"):
    found = runtime.snapshot()["contracts"][key]["fields"][name]
    return found["value"] if found["status"] == "valid" else None


async def test_all_examples_of_the_day_phase_run(executor):  # noqa: F811
    rule = program("day_phase")
    await verify(rule)
    assert rule.tested == ["spring_noon", "own_times", "not_understood"]


async def test_automatic_phases_equal_the_built_in_rule_all_year(executor):  # noqa: F811
    rule, day, worst = program("day_phase"), date(2030, 1, 1), 0.0
    while day.year == 2030:
        noon = datetime(day.year, day.month, day.day, 11, tzinfo=UTC)
        found, _ = await continued(rule, {}, ON_PLACE, noon)
        mine = [row for row in found["phases"] if row["date"] == day.isoformat()]
        built_in = day_phase_view.day_plan(day, solar.STANDARD, PLACE)["phases"]
        assert [(r["name"], r["main"]) for r in mine] == [(r["phase"], r["main"]) for r in built_in]
        for ours, theirs in zip(mine, built_in, strict=True):
            for end in ("start", "end"):
                gap = moment(ours[end]) - moment(theirs[end])
                worst = max(worst, abs(gap.total_seconds()))
        day += timedelta(days=1)
    # Both sides round to whole seconds.
    assert worst <= 1


@pytest.mark.parametrize("day", ["2030-03-30", "2030-03-31", "2030-10-26", "2030-10-27"])
async def test_phases_have_no_gap_when_the_clocks_change(executor, day):  # noqa: F811
    settings = {**ON_PLACE, "early_morning": "05:30", "late_evening": "22:30", "night": "02:30"}
    rows = (await continued(program("day_phase"), {}, settings, moment(f"{day}T11:00:00Z")))[0]
    rows = rows["phases"]
    assert all(a["end"] == b["start"] for a, b in zip(rows, rows[1:], strict=False))
    local = {
        (row["date"], row["name"]): moment(row["start"]).astimezone(solar.ZONE) for row in rows
    }
    assert local[day, "early_morning"].strftime("%H:%M") == "05:30"
    assert local[day, "late_evening"].strftime("%H:%M") == "22:30"


async def test_the_day_phase_runs_on_the_clock_alone(runtime, config, executor):  # noqa: F811
    await activate(runtime, config)
    settings = {**ON_PLACE, "morning": "06:30"}
    await switch(
        runtime,
        {
            "source": recipe("day_phase"),
            "bindings": [{"contract_id": "demo.first", "inputs": {}, "settings": settings}],
        },
    )
    waiting = tool_runs.python_contracts(runtime.config)

    async def settled():
        for _ in range(4):
            await tool_runs.run_pending(runtime, waiting)

    await settled()
    seen, start = [], runtime.clock.now_utc()
    while runtime.clock.now_utc() < start + timedelta(hours=26):
        phase, end = field(runtime, "value"), moment(field(runtime, "end"))
        assert moment(field(runtime, "start")) <= runtime.clock.now_utc() < end
        seen.append(phase)
        runtime.clock.advance((end - runtime.clock.now_utc()).total_seconds())
        await runtime.submit("tick")
        # The old phase stays while the next one is looked up: never a gap.
        assert field(runtime, "value") == phase
        await settled()
        assert field(runtime, "value") != phase
    assert len(seen) >= 13 and len(set(seen)) == 12


CALENDAR = {"window_start": "2020-01-01T00:00:00Z", "window_end": "2040-01-01T00:00:00Z"}


async def test_calendar_day_follows_two_calendars(runtime, config):
    source = recipe("day_kind_of_today")
    roles = wire_sources(config, source)
    await activate(runtime, config)
    binding = {"contract_id": "demo.first", "inputs": roles, "settings": {"word": "frei"}}
    await switch(runtime, {"source": source, "bindings": [binding]})
    now = runtime.clock.now_utc()
    span = {
        "start": (now - timedelta(hours=1)).isoformat(),
        "end": (now + timedelta(hours=1)).isoformat(),
        "all_day": True,
    }
    empty = {**CALENDAR, "events": []}
    away = {**CALENDAR, "events": [{"summary": "Brückentag FREI", **span}]}
    await observe(runtime, roles, {"holidays": empty, "appointments": empty})
    plain = "weekend" if now.astimezone(solar.ZONE).weekday() >= 5 else "workday"
    assert answer_of(runtime) == (plain, plain == "workday", "")
    await observe(runtime, roles, {"appointments": away})
    assert answer_of(runtime) == ("day_off", False, "frei")
    await observe(
        runtime, roles, {"holidays": {**CALENDAR, "events": [{"summary": "Fest", **span}]}}
    )
    assert answer_of(runtime) == ("day_off", False, "Fest")


def answer_of(runtime):
    return tuple(field(runtime, name) for name in ("value", "is_workday", "why"))


async def test_a_dark_room_survives_a_lost_sensor_and_a_lamp(runtime, config):
    source = recipe("room_is_dark")
    roles = wire_sources(config, source)
    await activate(runtime, config)
    binding = {"contract_id": "demo.first", "inputs": roles, "settings": {"lamp_lux": 100}}
    await switch(runtime, {"source": source, "bindings": [binding]})
    await observe(
        runtime, roles, {"primary": 200, "secondary": 210, "outdoor": 9000, "lamp": False}
    )
    assert field(runtime, "value") is True  # bright, but not yet for five minutes
    runtime.clock.advance(300)
    await runtime.submit("tick")
    assert field(runtime, "value") is False
    await observe(runtime, roles, {"primary": 130, "lamp": True})
    assert (field(runtime, "value"), field(runtime, "lux")) == (True, 30)
    await observe(runtime, roles, {"primary": None})
    assert (field(runtime, "source"), field(runtime, "lux")) == ("secondary", 110)


async def test_a_dark_room_needs_only_one_sensor(runtime, config):
    source = recipe("room_is_dark")
    roles = wire_sources(config, source)
    await activate(runtime, config)
    one = {"primary": roles["primary"]}
    await switch(
        runtime, {"source": source, "bindings": [{"contract_id": "demo.first", "inputs": one}]}
    )
    await observe(runtime, roles, {"primary": 20})
    assert (field(runtime, "value"), field(runtime, "source")) == (True, "primary")
    await observe(runtime, roles, {"primary": None})
    row = runtime.snapshot()["contracts"]["demo.first"]["fields"]["value"]
    assert row["reasons"][0]["code"] == "input_unavailable"
    calendars = recipe("day_kind_of_today")
    with pytest.raises(ValueError, match="missing_binding"):
        await switch(
            runtime,
            {"source": calendars, "bindings": [{"contract_id": "demo.second", "inputs": {}}]},
        )


async def test_the_templates_are_offered_and_the_fixed_rules_stay(runtime, config):
    await activate(runtime, config)
    listed = await execute(runtime, "list", {}, HUMAN)
    offered = {row["name"] for row in listed["library"]["recipes"]}
    assert {"Tagesphase", "Kalendertag", "Raum dunkel"} <= offered
    # Nothing moved by itself, and nothing offers to move the fixed rules.
    assert listed["contracts"] == []
    assert not {("day.phase", 1), ("room.dark", 1)} & BLUEPRINTS.keys()
