"""Exercise the actual PC fusion and sleep machine on both sides of restore."""

import pytest

from core_contracts.runtime import Runtime
from core_contracts.testing.contract_types import type_registry

from .conftest import activate
from .test_beta_media import configuration, field, observe, sleep_command, sleep_config


@pytest.mark.parametrize(
    ("branch", "reason"),
    [("host", "host_valid"), ("grace", "host_held"), ("watts", "host_unavailable")],
)
async def test_selected_branch(runtime, config, branch, reason):
    doc = configuration(config, "device.pc_state")
    await activate(runtime, doc)
    await observe(runtime, "watts", 160)
    if branch != "watts":
        await observe(runtime, "host", False)
    if branch != "host":
        await observe(runtime, "host", None)
    choice = field(runtime, contract=doc["contracts"][0]["contract_id"])["attribution"]
    assert (choice["branch"], choice["branch_reason"]) == (branch, reason)


async def test_restart_rearms_pc_and_sleep(runtime, config):
    doc = sleep_config(config)
    pc = configuration(config, "device.pc_state")
    for section in ("definitions", "sources", "bindings"):
        doc[section].extend(pc[section])
    key = "device.pc.power"
    doc["contracts"].append({**pc["contracts"][0], "contract_id": key})
    next(i for i in doc["contracts"][0]["inputs"] if i["name"] == "pc")["ref"] = key + ".value"
    await activate(runtime, doc)
    await observe(runtime, "host", False)
    await observe(runtime, "watts", 0)
    await runtime.stop()
    restarted = Runtime(runtime.store, runtime.clock, type_registry())
    await restarted.start()
    try:
        await observe(restarted, "host", False, kind="snapshot")
        await observe(restarted, "watts", 160, kind="snapshot")
        assert field(restarted, contract=key)["value"] is False
        assert field(restarted, contract=key)["attribution"]["branch"] == "host"
        # A restore snapshot is not a live edge and cannot arm Grace.
        await observe(restarted, "host", None)
        assert field(restarted, contract=key)["attribution"]["branch"] == "watts"
        await observe(restarted, "host", False)
        await observe(restarted, "host", None)
        assert field(restarted, contract=key)["attribution"]["branch"] == "grace"
        restarted.clock.advance(11)
        await restarted.submit("tick", None)
        assert field(restarted, contract=key)["value"] is True
        assert field(restarted, contract=key)["attribution"]["branch"] == "watts"
        await observe(restarted, "watts", 0)
        assert field(restarted, contract=key)["value"] is False
        await observe(restarted, "host", False)
        await sleep_command(restarted, "confirm_sleep")
        assert restarted.state.tables["node_state"]["fixture.sleep"]["machine"]["state"] == "sleep"
        await observe(restarted, "host", True)
        assert field(restarted, contract=key)["value"] is True
        assert restarted.state.tables["node_state"]["fixture.sleep"]["machine"]["state"] != "sleep"
    finally:
        await restarted.stop()
