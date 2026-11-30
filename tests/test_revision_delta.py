"""The per-object structure delta equals the full startup build (ADR 0035)."""

import random
from dataclasses import fields

import pytest

from core_contracts.registry import Contract, RegistryConfig, topological
from core_contracts.revision_plan import (
    RevisionPlan,
    StructureConflict,
    build,
    contract_change,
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


def test_new_identity_must_not_capture_an_existing_reference():
    document = synthetic(4)
    document["contracts"][3]["inputs"] = [{"name": "a", "ref": "fixture.c002.value.detail"}]
    plan = build(RegistryConfig.model_validate(document))
    captured = Contract.model_validate(
        {**document["contracts"][0], "contract_id": "fixture.c002.value"}
    )
    with pytest.raises(StructureConflict, match="ambiguous_identity"):
        contract_change(plan, None, captured)
