"""The work light follows every room button and ends when everyone left (#334)."""

import json
from datetime import timedelta
from pathlib import Path

import pytest

from core_contracts.declarative import check_definition
from core_contracts.declarative_models import DeclarativeDefinition
from core_contracts.runtime import Runtime

from . import test_beta_sleep as sleep
from .test_beta_sleep import command, machine, observe

EXAMPLES = Path(__file__).parents[1] / "examples"
BUTTONS = {name: ["on_key", "off_key"] for name in ("bedside", "room", "desk")}


def shipped(version):
    rows = json.loads((EXAMPLES / f"activity-templates-v{version}.json").read_bytes())
    return next(row for row in rows if row["type_id"] == "activity.work_light")


def test_version_two_only_adds_optional_inputs():
    old, new = shipped(1), shipped(2)
    check_definition(DeclarativeDefinition.model_validate(new))
    assert [row["name"] for row in new["inputs"][len(old["inputs"]) :]] == ["left", "left_at"]
    assert new["inputs"][: len(old["inputs"])] == old["inputs"]
    assert not any(row["schema"]["required"] for row in new["inputs"])
    same = {"inputs", "type_version"}
    assert {k: v for k, v in new.items() if k not in same} == {
        k: v for k, v in old.items() if k not in same
    }


@pytest.fixture
def home(runtime, config, monkeypatch):
    """The sleep flow with its buttons and a work light beside it."""
    original = sleep.configuration

    async def prepare(version=2, **options):
        def extended(*args, **kwargs):
            document = original(*args, **kwargs)
            document["definitions"].append(shipped(version))
            inputs = []
            for item in shipped(version)["inputs"]:
                name = item["name"]
                source = json.loads(json.dumps(document["sources"][0]))
                kind = {"bool": "boolean", "text": "text"}.get(item["schema"]["type"], "state")
                source.update(
                    source_id=f"source.light_{name}",
                    source_type=kind,
                    physical_source_key=f"synthetic.light_{name}",
                    value_schema=item["schema"],
                )
                document["sources"].append(source)
                document["bindings"].append(
                    {
                        "binding_id": f"binding.light_{name}",
                        "source_id": f"source.light_{name}",
                        "adapter": {"kind": "manual"},
                    }
                )
                inputs.append({"name": name, "ref": f"source.light_{name}"})
            document["contracts"].append(
                {
                    "contract_id": "fixture.light",
                    "type_id": "activity.work_light",
                    "type_version": version,
                    "enabled": True,
                    "parameters": {},
                    "inputs": inputs,
                }
            )
            return document

        monkeypatch.setattr(sleep, "configuration", extended)
        await sleep.ready(runtime, config, button_sources=BUTTONS, **options)
        await observe(runtime, "light_location", "home")
        await observe(runtime, "light_sleep", "awake")
        return runtime

    return prepare


async def press(runtime, source, gesture="long", button="on_key"):
    runtime.clock.advance(1)
    args = {"source": source, "button": button, "gesture": gesture}
    assert (await command(runtime, "button_gesture", args=args))["status"] == "accepted"
    return light(runtime)


def light(runtime):
    row = runtime.state.tables["contract_state_current"]["fixture.light"]
    return row["fields"]["value"]["value"]


async def leave(runtime, value=True, at=None):
    runtime.clock.advance(1)
    stamp = at or runtime.clock.now_utc()
    # The hallway contract publishes both at once; here the pair must never contradict itself.
    pair = [("light_left_at", stamp.isoformat()), ("light_left", value)]
    for name, item in pair if value else reversed(pair):
        await observe(runtime, name, item)
    return light(runtime)


@pytest.mark.parametrize("version", [1, 2])
@pytest.mark.parametrize("source", ["room", "desk", "bedside"])
async def test_every_named_button_switches_it_on(home, source, version):
    runtime = await home(version)
    assert light(runtime) is False
    assert await press(runtime, source, "short") is False
    assert await press(runtime, source, "short", "off_key") is False
    assert await press(runtime, source) is True
    assert await press(runtime, source) is True  # on stays on


async def test_the_press_that_wakes_you_is_no_work_light(home):
    runtime = await home(wake_time="13:02")
    await command(runtime, "confirm_sleep")
    assert await press(runtime, "bedside") is False
    assert machine(runtime)["state"] == "awake"
    assert await press(runtime, "bedside") is True


async def test_leaving_ends_only_what_was_on_before(home):
    runtime = await home()
    before = runtime.clock.now_utc()
    assert await press(runtime, "desk") is True
    # An older message says nothing about the light switched on after it.
    assert await leave(runtime, at=before) is True
    assert await leave(runtime) is False
    # Back again: the first press switches it on, although the old message still stands.
    assert await press(runtime, "desk") is True
    assert await leave(runtime, False) is True
    runtime.clock.advance(timedelta(hours=3).total_seconds())
    await runtime.submit("tick")
    assert light(runtime) is True


async def test_the_timestamp_button_also_starts_with_on_after_the_return(home):
    runtime = await home()
    runtime.clock.advance(1)
    await observe(runtime, "light_button", runtime.clock.now_utc().isoformat())
    assert light(runtime) is True
    assert await leave(runtime) is False
    assert await leave(runtime, False) is False
    runtime.clock.advance(1)
    await observe(runtime, "light_button", runtime.clock.now_utc().isoformat())
    assert light(runtime) is True


async def test_a_restart_keeps_it_and_leaving_still_ends_it(home):
    runtime = await home()
    assert await press(runtime, "desk") is True
    await runtime.stop()
    restarted = Runtime(runtime.store, runtime.clock, runtime.types)
    await restarted.start()
    try:
        restarted.clock.advance(1)
        await observe(restarted, "light_location", "home")
        await observe(restarted, "light_sleep", "awake")
        assert light(restarted) is True
        assert await leave(restarted) is False
    finally:
        await restarted.stop()


async def test_without_the_message_nothing_changes(home):
    runtime = await home(1)
    assert await press(runtime, "desk") is True
    await observe(runtime, "light_location", "away")
    assert light(runtime) is False
