"""Moving a whole configuration to an empty installation keeps blueprint contracts usable."""

from uuid import uuid4

from core_contracts.blueprint_changes import HUMAN, execute
from core_contracts.clock import FakeClock
from core_contracts.persistence import MemoryStore
from core_contracts.runtime import Runtime
from core_contracts.testing.contract_types import type_registry
from tests.conftest import activate_draft
from tests.test_toolbox_matrix import answer, commit, contract, install, observe

VALUES = {"temperature": 20, "humidity": 60}


async def test_configuration_moves_with_its_tools(runtime, config):
    roles, _ = await install(runtime, config, "calculation")
    await observe(runtime, roles, VALUES)
    assert answer(runtime) == 12
    package = await runtime.submit(
        "portable_export", {"expected_active_revision": runtime.state.active_revision}
    )
    other = Runtime(MemoryStore(), FakeClock(runtime.clock.now_utc()), type_registry())
    await other.start()
    try:
        preview = await other.submit("portable_preview", {"package": package})
        draft = await other.submit(
            "portable_stage",
            {
                "package": package,
                "plan_digest": preview["plan_digest"],
                "request_id": str(uuid4()),
            },
        )
        await activate_draft(other, draft)
        await observe(other, roles, VALUES)
        assert answer(other) == 12
        listed = (await execute(other, "list", {}, HUMAN))["versions"]
        assert [(row["id"], row["version"]) for row in listed] == [("host_calculation", 1)]
        target = {"target": "host_calculation@1"}
        assert await execute(other, "uses", target, HUMAN) == {"contracts": ["demo.first"]}
        explained = await execute(other, "explain", {"target": "demo.first"}, HUMAN)
        assert explained["binding"]["target"] == "host_calculation@1"
        assert explained["binding"]["inputs"] == roles
        plan = await execute(other, "preview", target, HUMAN)
        assert plan["effects"]["selected"] == ["demo.first"]
        # The history did not travel, so the comparison names that gap instead of guessing.
        assert plan["verdict"] == "incomplete"
        assert [i["code"] for i in plan["effects"]["issues"]] == ["history_context_missing"]
        await execute(other, "activate", commit(plan), HUMAN)
        assert contract(other, "demo.first").type_id == "blueprint.host_calculation"
        assert (await execute(other, "export", target, HUMAN))["kind"] == "extension_bundle"
    finally:
        await other.stop()
