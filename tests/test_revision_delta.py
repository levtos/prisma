"""The per-object structure delta equals the full startup build (ADR 0035)."""

import random
from dataclasses import fields

import pytest

from core_contracts.registry import (
    Binding,
    Contract,
    Dependency,
    RegistryConfig,
    Source,
    topological,
)
from core_contracts.revision_plan import (
    RevisionPlan,
    StructureConflict,
    build,
    contract_change,
    source_side_change,
)

ORDER_FIELDS = {"order", "contract_rank", "contract_ids", "references", "config"}


def synthetic(contracts: int) -> dict:
    sources = [
        {
            "source_id": f"source.s{index}",
            "source_type": "event" if index == 3 else "boolean",
            "source_origin": "local",
            "freshness": {"mode": "event_stateful", "future_tolerance_s": 1},
            "dependency_id": "dep.test",
            "physical_source_key": f"physical.s{index}",
        }
        for index in range(6)
    ]
    return {
        "config_schema_version": 2,
        "fingerprint_version": 2,
        "dependencies": [{"dependency_id": "dep.test", "kind": "ha", "monitor": "internal"}],
        "sources": sources,
        "bindings": [
            {
                "binding_id": f"binding.s{index}",
                "source_id": f"source.s{index}",
                "adapter": {"kind": "ha_state", "ha_entity_id": f"sensor.synthetic_{index}"},
                "transform": {"kind": "type_cast", "target": "bool"},
            }
            for index in range(6)
        ],
        "contracts": [
            {
                "contract_id": f"fixture.c{index:03}",
                "type_id": "test.echo",
                "type_version": 1,
                "enabled": True,
                "inputs": [
                    {
                        "name": "a",
                        "ref": f"source.s{index % 6}"
                        if index < 3
                        else f"fixture.c{index - 1 - index % 3:03}.value",
                    }
                ],
                "parameters": {},
            }
            for index in range(contracts)
        ],
        "catalogs": [],
    }


def assert_equivalent(plan: RevisionPlan, config: RegistryConfig) -> None:
    expected = build(config)
    for item in fields(RevisionPlan):
        if item.name not in ORDER_FIELDS:
            assert getattr(plan, item.name) == getattr(expected, item.name), item.name
    assert plan.config == config
    assert {c.contract_id for c in plan.order} == {c.contract_id for c in expected.order}
    assert plan.contract_ids == tuple(c.contract_id for c in plan.order)
    assert plan.contract_rank == {c.contract_id: i for i, c in enumerate(plan.order)}
    for contract in plan.order:
        assert plan.order[plan.contract_rank[contract.contract_id]] is contract
        for item in contract.inputs:
            upstream, field_name = plan.references[item.ref]
            if field_name is not None:
                assert plan.contract_rank[upstream] < plan.contract_rank[contract.contract_id]
    for ref, resolved in expected.references.items():
        assert plan.references[ref] == resolved


def mutate(rng: random.Random, plan: RevisionPlan, serial: int) -> tuple:
    ids = list(plan.contract_ids)
    choice = rng.random()
    if choice < 0.12:
        key = f"fixture.n{serial:04}"
        return None, Contract.model_validate(
            {
                "contract_id": key,
                "type_id": rng.choice(["test.echo", "opening.single_contact"]),
                "type_version": 1,
                "enabled": rng.random() < 0.8,
                "ha_projection": rng.random() < 0.3,
                "inputs": [{"name": "a", "ref": rng.choice([*plan.sources, *ids]) + ""}],
                "parameters": {},
            }
        )
    old = plan.order[plan.contract_rank[rng.choice(ids)]]
    if choice < 0.2:
        return old, None
    refs = [*plan.sources, *(identity + ".value" for identity in ids)]
    update = {
        "enabled": rng.random() < 0.85,
        "ha_projection": rng.random() < 0.3,
        "type_id": rng.choice(["test.echo", "test.echo", "opening.single_contact"]),
        "inputs": [{"name": "a", "ref": rng.choice(refs)}],
        "display_name": rng.choice(["", f"Synthetic {serial}"]),
    }
    chosen = {k: v for k, v in update.items() if rng.random() < 0.5}
    return old, Contract.model_validate({**old.model_dump(mode="json"), **chosen})


@pytest.mark.parametrize("seed", range(6))
def test_random_contract_edits_match_the_full_build(seed):
    rng = random.Random(seed)
    config = RegistryConfig.model_validate(synthetic(40))
    plan = build(config)
    applied = rejected = 0
    for serial in range(150):
        old, new = mutate(rng, plan, serial)
        contracts = [c for c in config.contracts if old is None or c.contract_id != old.contract_id]
        if new is not None:
            if old is not None:
                contracts.insert(
                    next(
                        i
                        for i, c in enumerate(config.contracts)
                        if c.contract_id == old.contract_id
                    ),
                    new,
                )
            else:
                contracts.append(new)
        candidate = config.model_copy(update={"contracts": tuple(contracts)})
        try:
            change = contract_change(plan, old, new)
        except StructureConflict as error:
            rejected += 1
            if error.code == "contract_cycle":
                with pytest.raises(ValueError, match="cycle"):
                    topological(candidate)
            elif error.code == "object_in_use":
                assert old is not None and new is None
                assert any(
                    item.ref == old.contract_id or item.ref.startswith(old.contract_id + ".")
                    for c in contracts
                    for item in c.inputs
                )
            else:
                raise
            continue
        applied += 1
        assert change.config == candidate
        assert_equivalent(change.plan, candidate)
        if new is not None:
            assert new.contract_id in change.affected
        plan, config = change.plan, candidate
    assert applied > 50 and rejected > 0


def test_parameter_edit_touches_no_inventory_index():
    config = RegistryConfig.model_validate(synthetic(300))
    plan = build(config)
    old = plan.order[plan.contract_rank["fixture.c150"]]
    new = old.model_copy(update={"parameters": {"synthetic": 1}})
    change = contract_change(plan, old, new)
    assert not +change.counters
    assert change.plan.contract_rank is plan.contract_rank
    assert change.plan.sources is plan.sources
    assert change.plan.required is plan.required
    assert change.plan.protected is plan.protected
    assert change.affected == plan.affected({"fixture.c150"})
    assert len(change.affected) < 10
    assert_equivalent(change.plan, change.config)


def test_a_released_reference_resolves_freshly_after_a_longer_identity_appears():
    """Review #229: a cached resolution must not win over a newer longer prefix."""
    document = synthetic(4)
    document["contracts"][3]["inputs"] = [{"name": "a", "ref": "fixture.c002.value"}]
    config = RegistryConfig.model_validate(document)
    plan = build(config)
    old = plan.order[plan.contract_rank["fixture.c003"]]
    moved = Contract.model_validate(
        {**old.model_dump(mode="json"), "inputs": [{"name": "a", "ref": "source.s0"}]}
    )
    step = contract_change(plan, old, moved)
    longer = Contract.model_validate(
        {**document["contracts"][0], "contract_id": "fixture.c002.value"}
    )
    step = contract_change(step.plan, None, longer)
    reader = Contract.model_validate(
        {
            **document["contracts"][0],
            "contract_id": "fixture.reader",
            "inputs": [{"name": "a", "ref": "fixture.c002.value"}],
        }
    )
    step = contract_change(step.plan, None, reader)
    assert step.plan.references["fixture.c002.value"] == ("fixture.c002.value", "value")
    assert "fixture.reader" in step.plan.contract_dependents["fixture.c002.value"]
    assert_equivalent(step.plan, step.config)


def test_refresh_readers_of_disabled_contracts_keep_a_contract_in_use():
    document = synthetic(3)
    document["contracts"][2]["enabled"] = False
    document["contracts"][2]["refresh_plan"] = {
        "trigger_ref": "fixture.c000.value",
        "targets": ["source.s1"],
        "attempt_offsets_s": [0],
        "window_s": 30,
        "cooldown_s": 60,
    }
    config = RegistryConfig.model_validate(document)
    plan = build(config)
    assert plan.refresh_readers["fixture.c000"] == {"fixture.c002"}
    victim = plan.order[plan.contract_rank["fixture.c000"]]
    with pytest.raises(StructureConflict, match="object_in_use"):
        contract_change(plan, victim, None)


def test_lineage_follows_disabled_readers(config):
    from core_contracts import registry
    from core_contracts.registry import contract_fingerprint_delta
    from core_contracts.registry_objects import ContractView
    from core_contracts.testing.contract_types import type_registry

    echo = config["contracts"][0]
    config["sources"].append(
        {**config["sources"][0], "source_id": "source.b", "physical_source_key": "physical.b"}
    )
    config["contracts"] += [
        {
            **echo,
            "contract_id": "fixture.r",
            "enabled": False,
            "inputs": [{"name": "a", "ref": "fixture.echo"}],
        },
        {**echo, "contract_id": "fixture.t", "inputs": [{"name": "a", "ref": "fixture.r"}]},
    ]
    config["fingerprint_version"] = 2
    config["config_schema_version"] = 2
    before = RegistryConfig.model_validate(config)
    types = type_registry()
    plan = build(before)
    old = plan.order[plan.contract_rank["fixture.echo"]]
    new = Contract.model_validate(
        {**old.model_dump(mode="json"), "inputs": [{"name": "a", "ref": "source.b"}]}
    )
    change = contract_change(plan, old, new)
    assert change.lineage == {"fixture.echo", "fixture.r", "fixture.t"}
    current = registry.fingerprints(before, types)
    delta = contract_fingerprint_delta(
        change.plan.selected(change.lineage),
        contracts=ContractView(change.plan),
        sources=change.plan.sources,
        types=registry.registry_types(before, types),
        fingerprint_version=2,
        current_refresh=current,
    )
    assert current | delta.refresh == registry.fingerprints(change.config, types)


def source_world() -> dict:
    document = synthetic(30)
    document["dependencies"] += [
        {"dependency_id": "dep.mqtt", "kind": "mqtt", "monitor": "internal"},
        {"dependency_id": "dep.watch", "kind": "ha", "monitor": "source", "source_id": "source.s5"},
    ]
    document["sources"][4]["dependency_id"] = "dep.watch"
    return document


def source_mutation(rng: random.Random, plan: RevisionPlan, serial: int) -> dict:
    choice = rng.random()
    if choice < 0.25:
        key = rng.choice([k for k in plan.sources if k not in plan.required or rng.random() < 0.5])
        old = plan.sources[key]
        row = old.model_dump(mode="json")
        row["source_type"] = rng.choice(["boolean", "event"])
        row["dependency_id"] = rng.choice(["dep.test", "dep.mqtt", "dep.watch"])
        if key == "source.s5":
            row["dependency_id"] = rng.choice(["dep.test", "dep.mqtt"])
        return {"sources": {key: (old, Source.model_validate(row))}}
    if choice < 0.55:
        key = rng.choice(list(plan.bindings))
        old = plan.bindings[key]
        row = old.model_dump(mode="json")
        kind = rng.choice(["ha_state", "connectivity", "mqtt"])
        row["adapter"] = (
            {"kind": "mqtt", "mqtt_topic": f"synthetic/{serial % 4}"}
            if kind == "mqtt"
            else {"kind": kind, "ha_entity_id": f"sensor.synthetic_{serial % 5}"}
        )
        if kind == "connectivity":
            row["transform"] = None
        return {"bindings": {key: (old, Binding.model_validate(row))}}
    if choice < 0.7:
        old = plan.dependencies["dep.watch"]
        row = old.model_dump(mode="json")
        row["kind"] = rng.choice(["ha", "mqtt"])
        row["source_id"] = rng.choice(["source.s5", "source.s0"])
        return {"dependencies": {"dep.watch": (old, Dependency.model_validate(row))}}
    if choice < 0.85:
        key = f"source.n{serial}"
        source = Source.model_validate(
            {
                **plan.sources["source.s0"].model_dump(mode="json"),
                "source_id": key,
                "physical_source_key": f"physical.n{serial}",
            }
        )
        binding = Binding.model_validate(
            {
                "binding_id": f"binding.n{serial}",
                "source_id": key,
                "adapter": {"kind": "ha_state", "ha_entity_id": f"sensor.new_{serial}"},
                "transform": {"kind": "type_cast", "target": "bool"},
            }
        )
        return {
            "sources": {key: (None, source)},
            "bindings": {binding.binding_id: (None, binding)},
        }
    unused = [k for k in plan.sources if k.startswith("source.n")]
    if not unused:
        return {}
    key = rng.choice(unused)
    return {
        "sources": {key: (plan.sources[key], None)},
        "bindings": {
            binding.binding_id: (binding, None) for binding in plan.source_bindings.get(key, ())
        },
    }


@pytest.mark.parametrize("seed", range(6))
def test_random_source_binding_dependency_edits_match_the_full_build(seed):
    rng = random.Random(seed)
    config = RegistryConfig.model_validate(source_world())
    plan = build(config)
    applied = 0
    for serial in range(120):
        changes = source_mutation(rng, plan, serial)
        if not changes:
            continue
        try:
            change = source_side_change(plan, **changes)
        except StructureConflict as error:
            assert error.code == "object_in_use"
            continue
        applied += 1
        assert_equivalent(change.plan, change.config)
        plan, config = change.plan, change.config
    assert applied > 60


def test_source_side_guards_keep_the_configuration_valid():
    """Review #230: deletes and unknown targets are findings, not later errors."""
    plan = build(RegistryConfig.model_validate(source_world()))
    lone = Source.model_validate(
        {
            **plan.sources["source.s0"].model_dump(mode="json"),
            "source_id": "source.lone",
            "physical_source_key": "physical.lone",
        }
    )
    plan = source_side_change(plan, sources={"source.lone": (None, lone)}).plan
    binding = Binding.model_validate(
        {
            "binding_id": "binding.lone",
            "source_id": "source.lone",
            "adapter": {"kind": "ha_state", "ha_entity_id": "sensor.lone"},
            "transform": {"kind": "type_cast", "target": "bool"},
        }
    )
    plan = source_side_change(plan, bindings={"binding.lone": (None, binding)}).plan
    # A source keeps its binding: delete the binding first.
    with pytest.raises(StructureConflict, match="object_in_use"):
        source_side_change(plan, sources={"source.lone": (lone, None)})
    # A monitored source keeps its last binding and the source itself.
    watch = Dependency.model_validate(
        {"dependency_id": "dep.lone", "kind": "ha", "monitor": "source", "source_id": "source.lone"}
    )
    change = source_side_change(plan, dependencies={"dep.lone": (None, watch)})
    assert change.plan.monitor_dependencies["source.lone"] == {"dep.lone"}
    assert_equivalent(change.plan, change.config)
    plan = change.plan
    with pytest.raises(StructureConflict, match="object_in_use"):
        source_side_change(plan, bindings={"binding.lone": (binding, None)})
    # Unknown targets are named before any index is touched.
    typo = Source.model_validate(
        {**lone.model_dump(mode="json"), "source_id": "source.typo", "dependency_id": "dep.typo"}
    )
    with pytest.raises(StructureConflict, match="source_dependency"):
        source_side_change(plan, sources={"source.typo": (None, typo)})
    orphan = Binding.model_validate(
        {**binding.model_dump(mode="json"), "binding_id": "b.x", "source_id": "source.none"}
    )
    with pytest.raises(StructureConflict, match="binding_source"):
        source_side_change(plan, bindings={"b.x": (None, orphan)})


def test_new_identity_must_not_capture_an_existing_reference():
    document = synthetic(4)
    document["contracts"][3]["inputs"] = [{"name": "a", "ref": "fixture.c002.value.detail"}]
    plan = build(RegistryConfig.model_validate(document))
    captured = Contract.model_validate(
        {**document["contracts"][0], "contract_id": "fixture.c002.value"}
    )
    with pytest.raises(StructureConflict, match="ambiguous_identity"):
        contract_change(plan, None, captured)
