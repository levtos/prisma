"""Known plugins and what they expect of an answer (#284, #289; SDK message: Kaleido #33)."""

from uuid import uuid4

import pytest

from core_contracts import slots
from core_contracts.blueprint_changes import HUMAN, execute
from core_contracts.model import checksum
from core_contracts.rules.readers import Report, judge, understands
from tests.test_toolbox_matrix import ROOM, commit, contract, install

TEXT = {"type": "text", "unit": None, "options": ["angenehm", "schwül", "trocken"]}
NUMBER = {"type": "number", "unit": "°C", "minimum": -80, "maximum": 80}


@pytest.mark.parametrize(
    ("expected", "promise", "ok"),
    [
        (TEXT, TEXT, True),
        (TEXT, {**TEXT, "options": ["angenehm"]}, True),
        (TEXT, {**TEXT, "options": ["angenehm", "nass"]}, False),
        (TEXT, {"type": "text", "unit": None}, False),
        (NUMBER, NUMBER, True),
        (NUMBER, {**NUMBER, "minimum": -90}, False),
        (NUMBER, {**NUMBER, "maximum": 90}, False),
        (NUMBER, {**NUMBER, "unit": "K"}, False),
        (NUMBER, {**NUMBER, "type": "integer"}, False),
        ({**NUMBER, "empty": "accepted"}, NUMBER, True),
        ({**NUMBER, "empty": "never"}, NUMBER, False),
        ({**NUMBER, "surprise": 1}, NUMBER, False),
    ],
)
def test_reader_profile(expected, promise, ok):
    assert understands(expected, promise) is ok


def test_unknown_and_outdated_reports_cannot_be_judged():
    silent = Report(plugin="luma", contract_id="demo.first")
    old = Report(
        plugin="fabula", contract_id="demo.first", contract_version=1, ranges={"a": NUMBER}
    )
    assert judge([silent, old], {"a": NUMBER}, 2) == ([], ["fabula", "luma"])
    assert judge([old], {"a": NUMBER}, 1) == ([], [])
    assert judge([old], {"b": NUMBER}, 1) == (["fabula"], [])


async def register(runtime, **reader):
    return await execute(runtime, "readers", {"contract_id": "demo.first", "reader": reader}, HUMAN)


async def retune(runtime):
    """Preview the running contract again with another threshold."""
    return await execute(
        runtime,
        "preview",
        {
            "source": ROOM,
            "bindings": [
                {
                    "contract_id": "demo.first",
                    "inputs": {i.name: i.ref for i in contract(runtime, "demo.first").inputs},
                    "settings": {"limit": 14},
                }
            ],
        },
        HUMAN,
    )


def current(plan, field="feeling"):
    return dict(plan["effects"]["ranges"][field])


async def test_known_plugin_without_report_is_incomplete_but_yours_to_accept(runtime, config):
    await install(runtime, config, "output_profile")
    await register(runtime, plugin="somnus")
    plan = await retune(runtime)
    assert plan["verdict"] == "incomplete"
    assert plan["effects"]["issues"] == [
        {"contract": "demo.first", "code": "reader_missing", "plugin": "somnus"}
    ]
    await execute(runtime, "activate", commit(plan), HUMAN)
    assert contract(runtime, "demo.first").parameters == {"limit": 14}


async def test_fitting_report_is_green_and_a_narrow_one_blocks(runtime, config):
    await install(runtime, config, "output_profile")
    feeling = current(await retune(runtime))
    await register(runtime, plugin="luma", contract_version=1, ranges={"feeling": feeling})
    assert (await retune(runtime))["verdict"] == "green"
    narrow = {**feeling, "options": ["angenehm"]}
    await register(runtime, plugin="luma", contract_version=1, ranges={"feeling": narrow})
    with pytest.raises(ValueError, match="incompatible_reader"):
        await retune(runtime)
    await execute(
        runtime,
        "readers",
        {"contract_id": "demo.first", "reader": {"plugin": "luma"}, "remove": True},
        HUMAN,
    )
    assert (await retune(runtime))["verdict"] == "green"


async def test_new_expectation_voids_the_plan(runtime, config):
    await install(runtime, config, "output_profile")
    plan = await retune(runtime)
    await register(runtime, plugin="fabula")
    with pytest.raises(ValueError, match="activation_effects_conflict"):
        await execute(runtime, "activate", commit(plan), HUMAN)


async def test_only_you_register_readers(runtime, config):
    await install(runtime, config, "output_profile")
    issued = await execute(
        runtime, "access", {"name": "mcp", "mode": "switch", "rotate": True}, HUMAN
    )
    fingerprint = runtime.state.tables["extension_policy"]["mcp"]["fingerprint"]
    actor = "mcp:" + checksum(fingerprint)
    assert issued["token"]
    with pytest.raises(ValueError, match="access_denied"):
        await execute(
            runtime,
            "readers",
            {"contract_id": "demo.first", "reader": {"plugin": "luma"}, "request_id": str(uuid4())},
            actor,
        )


async def test_sdk_message_only_has_to_be_plugged_in(runtime, config, monkeypatch):
    await install(runtime, config, "output_profile")
    feeling = current(await retune(runtime))
    await register(runtime, plugin="luma")
    assert (await retune(runtime))["verdict"] == "incomplete"

    def announced(state, contracts):
        return [
            Report(
                plugin="luma",
                plugin_version="2.0.0",
                contract_id=key,
                contract_version=1,
                ranges={"feeling": feeling},
            )
            for key in contracts
        ]

    monkeypatch.setitem(slots.READERS, "sdk", announced)
    assert (await retune(runtime))["verdict"] == "green"
