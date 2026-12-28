"""Reading a whole-settings file says what would disappear, and can only add (#365 point 21)."""

from __future__ import annotations

import copy
from uuid import uuid4

from .conftest import activate, activate_draft
from .test_managed_catalog import change, configured, request
from .test_portable import export, plan


def with_second_contract(config: dict) -> dict:
    bigger = copy.deepcopy(config)
    second = copy.deepcopy(bigger["contracts"][0])
    second["contract_id"] = "fixture.only_here"
    bigger["contracts"].append(second)
    return bigger


async def test_replacing_names_what_disappears_and_only_adding_keeps_it(runtime, config):
    base = configured(config)
    await activate(runtime, base)
    older = await export(runtime)
    await activate(runtime, with_second_contract(base))

    replace = await plan(runtime, older)
    assert replace["removed"] == ["contracts:fixture.only_here"]
    assert "fixture.only_here" not in {row["contract_id"] for row in replace["config"]["contracts"]}

    added = await plan(runtime, older, only_add=True)
    assert added["removed"] == [] and added["unresolved"] == []
    assert "fixture.only_here" in {row["contract_id"] for row in added["config"]["contracts"]}
    imported = await runtime.submit(
        "portable_stage", {"preview_id": added["preview_id"], "request_id": str(uuid4())}
    )
    await activate_draft(runtime, imported)
    active = {row["contract_id"] for row in runtime.state.registry_head()["config"]["contracts"]}
    assert "fixture.only_here" in active


async def test_only_adding_leaves_a_differing_title_as_it_is(runtime, config):
    await activate(runtime, configured(config))
    await runtime.submit("catalog_write", {"request": request(runtime)})
    older = await export(runtime)
    await runtime.submit(
        "catalog_write",
        {"request": request(runtime, revision=1, changes=(change(classification="other"),))},
    )

    replace = await plan(runtime, older)
    assert replace["unresolved"], "the differing title needs a decision when replacing"
    added = await plan(runtime, older, only_add=True)
    assert added["unresolved"] == []
    assert [added["resolutions"][key] for key in added["conflicts"]] == ["keep"]
