"""Saved views and device suggestions read only, and never show more than you may see."""

from core_contracts.blueprint_changes import HUMAN, execute
from core_contracts.extension_cli import ACTIONS
from core_contracts.model import checksum
from tests.conftest import activate
from tests.test_toolbox_matrix import install, observe


async def test_view_hides_protected_contracts_from_keys(runtime, config):
    roles, _ = await install(runtime, config, "view", ("demo.first", "demo.second"))
    await observe(runtime, roles, {"temperature": 20})
    runtime.clock.advance(86401)
    await runtime.submit("tick")
    await execute(runtime, "policy", {"ids": ["demo.second"], "limit": 5}, HUMAN)
    await execute(runtime, "access", {"name": "mcp", "mode": "prepare", "rotate": True}, HUMAN)
    key = "mcp:" + checksum(runtime.state.tables["extension_policy"]["mcp"]["fingerprint"])
    mine = (await execute(runtime, "view", {"target": "demo.first"}, HUMAN))["views"][0]
    theirs = (await execute(runtime, "view", {"target": "demo.first"}, key))["views"][0]
    assert (mine["total"], mine["hidden"]) == (4, 0)
    assert (theirs["total"], theirs["hidden"]) == (2, 2)
    assert {"view", "suggest"} <= set(ACTIONS)


async def test_two_fitting_sources_stay_your_choice(runtime, config):
    roles, _ = await install(runtime, config, "device_profile")
    before = runtime.state.active_revision
    assert (await execute(runtime, "suggest", {"target": "room_comfort@1"}, HUMAN))["suggestions"][
        0
    ]["assignment"] == roles
    second = dict(runtime.config.sources[1].model_dump(mode="json"), source_id="source.other")
    second["physical_source_key"] = "physical.other"
    config["sources"].append({k: v for k, v in second.items() if v is not None})
    await activate(runtime, config)
    found = (await execute(runtime, "suggest", {"target": "room_comfort@1"}, HUMAN))["suggestions"][
        0
    ]
    assert found["status"] == "unresolved" and found["reason"].startswith("ambiguous_role")
    chosen = {"choices": {"temperature": roles["temperature"]}, "target": "room_comfort@1"}
    again = (await execute(runtime, "suggest", chosen, HUMAN))["suggestions"][0]
    assert again["assignment"] == roles
    assert runtime.state.active_revision > before
