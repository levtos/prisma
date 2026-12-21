"""M8: use the real serial writer with synthetic runtime slots."""

import asyncio
from uuid import uuid4

import pytest

from core_contracts import reconfiguration
from core_contracts.authoring import AuthoringError, PreparedActivation, draft_editorial_digest
from core_contracts.resolver import Bucket
from tests.conftest import activate
from tests.test_beta3_authoring import envelope
from tests.test_runtime import obs


def slots(runtime, **rules):
    runtime.state = runtime.state.clone()
    node = runtime.state.tables["node_state"]["fixture.echo"]
    node.update(fingerprint="unproven", rules=rules)


def job(runtime, command):
    return PreparedActivation.model_construct(
        operation="activate",
        revision=runtime.state.active_revision,
        payload=command,
        config=runtime.config,
        tables={},
        effects=[],
        migrations=[],
        catalog_heads={},
        editorial_versions={},
        write=None,
        draft_editorial=draft_editorial_digest(runtime.state, command["draft_id"]),
    )


@pytest.mark.parametrize("prepared", [False, True])
async def test_conflict_reserves_identity_after_restart(runtime, config, prepared):
    draft = await runtime.submit("draft_create", {"config": config})
    command = await envelope(runtime, draft)
    stale = dict(command, expected_active_revision=1)
    action = ("activation_prepared", job(runtime, stale)) if prepared else ("activate", stale)
    with pytest.raises(AuthoringError, match="active_revision_conflict"):
        await runtime.submit(*action)
    await runtime._restore("process_restart")
    with pytest.raises(AuthoringError, match="request_identity_conflict"):
        await runtime.submit("activate", command)
    assert runtime.state.active_revision == 0


@pytest.mark.parametrize("prepared", [False, True])
async def test_empty_to_slot_and_final_conflict(runtime, config, prepared):
    await activate(runtime, config)
    await runtime.submit("observation", obs(runtime))
    draft = await runtime.submit("draft_create", {"config": config})
    command = await envelope(runtime, draft)
    initial = runtime.state
    action = ("activation_prepared", job(runtime, command)) if prepared else ("activate", command)
    slots(runtime, one={"temporal": 2})
    with pytest.raises(AuthoringError, match="activation_effects_conflict"):
        await runtime.submit(*action)
    assert runtime.state.active_revision == 1
    assert runtime.state.tables["node_state"]["fixture.echo"]["rules"]["one"]["temporal"] == 2
    runtime.state = runtime.state.clone()
    runtime.state.tables["node_state"]["fixture.echo"] = dict(
        initial.tables["node_state"]["fixture.echo"]
    )
    with pytest.raises(AuthoringError, match="activation_effects_conflict"):
        await runtime.submit(*action)
    with pytest.raises(AuthoringError, match="request_identity_conflict"):
        await runtime.submit("activate", dict(command, effects_digest="changed"))


async def test_concurrent_commands_have_one_commit(runtime, config):
    draft = await runtime.submit("draft_create", {"config": config})
    command = await envelope(runtime, draft)
    first, duplicate, other = await asyncio.gather(
        runtime.submit("activate", command),
        runtime.submit("activate", command),
        runtime.submit("activate", dict(command, request_id=str(uuid4()))),
        return_exceptions=True,
    )
    assert isinstance(first, dict) and first == duplicate
    assert isinstance(other, ValueError)
    assert runtime.state.active_revision == 1


@pytest.mark.parametrize("prepared", [False, True])
async def test_checked_targets_only(runtime, config, monkeypatch, prepared):
    await activate(runtime, config)
    await runtime.submit("observation", obs(runtime))
    draft = await runtime.submit("draft_create", {"config": config})
    slots(runtime, one={"temporal": 1})
    command = await envelope(runtime, draft)
    slots(runtime, two={"temporal": 1})
    with pytest.raises(AuthoringError, match="activation_effects_conflict"):
        await runtime.submit("activate", dict(command, request_id=str(uuid4())))
    slots(runtime, one={"temporal": 9})
    action = ("activation_prepared", job(runtime, command)) if prepared else ("activate", command)
    planned, applied = [], []
    original = reconfiguration.context_effects
    apply = reconfiguration.apply_context_effects

    def once(*args):
        assert not planned, "free replanning during preserve"
        planned.extend(original(*args))
        return planned

    def observe(state, effects, latches):
        applied.extend(effects)
        apply(state, effects, latches)

    monkeypatch.setattr(reconfiguration, "context_effects", once)
    monkeypatch.setattr(reconfiguration, "apply_context_effects", observe)
    result = await runtime.submit(*action)
    assert applied == planned and any(row["slot"] == "one" for row in applied)
    assert result["effects_digest"] == command["effects_digest"]
    assert sorted(result["context_effects"], key=str) == sorted(applied, key=str)
    assert await runtime.submit(*action) == result


@pytest.mark.parametrize("version", [True, None, 2])
async def test_unknown_binding(runtime, config, version):
    draft = await runtime.submit("draft_create", {"config": config})
    with pytest.raises(AuthoringError, match="activation_effects_required"):
        await runtime.submit(
            "activate", await envelope(runtime, draft, activation_effects_version=version)
        )
    assert runtime.state.active_revision == 0


@pytest.mark.parametrize("storage", ["rules", "events", "catalog_buckets"])
@pytest.mark.parametrize("prepared", [False, True])
async def test_whole_node_reset_rejects_replaced_slot(runtime, config, prepared, storage):
    await activate(runtime, config)
    await runtime.submit("observation", obs(runtime))
    draft = await runtime.submit("draft_create", {"config": config})

    def replace_slot(name):
        # A reset of the same node still needs fresh confirmation if it would
        # discard a different slot of the same storage kind.
        slots(runtime)
        node = runtime.state.tables["node_state"]["fixture.echo"]
        node[storage] = {name: {"marker": True}}

    replace_slot("before")
    command = await envelope(runtime, draft)
    action = ("activation_prepared", job(runtime, command)) if prepared else ("activate", command)
    replace_slot("after")
    with pytest.raises(AuthoringError, match="activation_effects_conflict"):
        await runtime.submit(*action)
    assert runtime.state.active_revision == 1
    assert runtime.state.tables["node_state"]["fixture.echo"][storage] == {
        "after": {"marker": True}
    }


@pytest.mark.parametrize("before,after", [("machine", "temporal"), ("temporal", "age_input")])
async def test_whole_node_reset_rejects_replaced_fixed_slot(runtime, config, before, after):
    await activate(runtime, config)
    await runtime.submit("observation", obs(runtime))
    draft = await runtime.submit("draft_create", {"config": config})
    slots(runtime)
    node = runtime.state.tables["node_state"]["fixture.echo"]
    node[before] = {"present": True}
    command = await envelope(runtime, draft)
    action = job(runtime, command)
    del node[before]
    node[after] = {"present": True}
    with pytest.raises(AuthoringError, match="activation_effects_conflict"):
        await runtime.submit("activation_prepared", action)
    assert runtime.state.active_revision == 1
    assert runtime.state.peek("node_state", "fixture.echo")[after] == {"present": True}


async def test_prepared_reset_rejects_replaced_latch(runtime, config):
    await activate(runtime, config)
    await runtime.submit("observation", obs(runtime))
    draft = await runtime.submit("draft_create", {"config": config})
    slots(runtime)
    latch = Bucket(False, 1, 2)
    runtime.latches = {"fixture.echo:before": latch}
    command = await envelope(runtime, draft)
    action = job(runtime, command)
    runtime.latches = {"fixture.echo:after": latch}
    with pytest.raises(AuthoringError, match="activation_effects_conflict"):
        await runtime.submit("activation_prepared", action)
    assert runtime.state.active_revision == 1
    assert runtime.latches == {"fixture.echo:after": latch}
