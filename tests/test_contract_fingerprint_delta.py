from collections import Counter
from collections.abc import Iterator, Mapping

import pytest

from core_contracts import registry
from core_contracts.registry import Contract, RegistryConfig
from core_contracts.revision_plan import build
from core_contracts.testing.contract_types import type_registry


class KeyReads(Mapping[str, Contract]):
    def __init__(self, contracts: dict[str, Contract]) -> None:
        self.contracts = contracts
        self.reads: set[str] = set()

    def __getitem__(self, key: str) -> Contract:
        self.reads.add(key)
        return self.contracts[key]

    def __contains__(self, key: object) -> bool:
        return key in self.contracts

    def __len__(self) -> int:
        return len(self.contracts)

    def __iter__(self) -> Iterator[str]:
        raise AssertionError("contract fingerprint delta enumerated the inventory")


@pytest.mark.parametrize("version", [1, 3, 4])
def test_changed_contract_fingerprints_match_the_full_300_contract_reference(
    config, version, monkeypatch, record_property
):
    root = config["contracts"][0]
    config["contracts"] += [{**root, "contract_id": f"fixture.echo-{i:03}"} for i in range(1, 300)]
    config["contracts"][2]["inputs"] = [{"name": "a", "ref": "fixture.echo-001.value"}]
    config["contracts"][3]["inputs"] = [{"name": "a", "ref": "fixture.echo-002.value"}]
    config["fingerprint_version"] = version
    if version == 4:
        config["config_schema_version"] = 4
        source = config["sources"][0]
        source["freshness_selection"] = {"kind": "own", "rule": source.pop("freshness")}
    before = RegistryConfig.model_validate(config)
    base = type_registry()
    current = registry.fingerprints(before, base)
    refresh = registry.legacy_context_compatibility(before, base) if version == 4 else current
    compiled = registry.registry_types(before, base)
    items = {contract.contract_id: contract for contract in before.contracts}
    plan = build(before)
    root_id = "fixture.echo-001"
    affected = plan.affected({root_id})
    assert affected == {root_id, "fixture.echo-002", "fixture.echo-003"}
    changed = Contract.model_validate(
        {**items[root_id].model_dump(), "inputs": [{"name": "a", "ref": "fixture.echo.value"}]}
    )
    items[root_id] = changed
    after = before.model_copy(update={"contracts": tuple(items.values())})
    expected = registry.fingerprints(after, base)
    expected_refresh = (
        registry.legacy_context_compatibility(after, base) if version == 4 else expected
    )

    traversed: Counter[str] = Counter()
    legacy = registry._legacy_contract_fingerprint
    direct = registry._direct_contract_fingerprint

    def counted_legacy(contract, *args, **kwargs):
        traversed[contract.contract_id] += 1
        return legacy(contract, *args, **kwargs)

    def counted_direct(contract, *args, **kwargs):
        traversed[contract.contract_id] += 1
        return direct(contract, *args, **kwargs)

    def require_cached_types(*_args, **_kwargs):
        raise AssertionError("delta rebuilt the complete type registry")

    monkeypatch.setattr(registry, "_legacy_contract_fingerprint", counted_legacy)
    monkeypatch.setattr(registry, "_direct_contract_fingerprint", counted_direct)
    monkeypatch.setattr(registry, "registry_types", require_cached_types)
    get_contract = KeyReads(items)
    result = registry.contract_fingerprint_delta(
        (get_contract[item.contract_id] for item in plan.selected(affected)),
        contracts=get_contract,
        sources=plan.sources,
        types=compiled,
        fingerprint_version=version,
        current_refresh=refresh,
    )
    assert current[root_id] != expected[root_id]
    assert current | result.context == expected
    assert refresh | result.refresh == expected_refresh
    assert traversed == Counter(dict.fromkeys(affected, 2 if version == 4 else 1))
    assert get_contract.reads <= affected | {"fixture.echo"}
    record_property("recalculated_contracts", len(traversed))


def test_indexed_reference_prefers_exact_source_then_longest_contract_prefix():
    lookup = {"fixture.signal", "fixture.signal.value", "fixture.other"}
    sources = {"fixture.other"}
    assert registry.resolve_indexed_ref(
        "fixture.other", source_ids=sources, contract_ids=lookup
    ) == (
        "fixture.other",
        None,
    )
    assert registry.resolve_indexed_ref(
        "fixture.signal.value", source_ids=sources, contract_ids=lookup
    ) == ("fixture.signal.value", "value")
    assert registry.resolve_indexed_ref(
        "fixture.signal.value.age", source_ids=sources, contract_ids=lookup
    ) == ("fixture.signal.value", "age")
    with pytest.raises(ValueError, match="unknown reference"):
        registry.resolve_indexed_ref("fixture.signal2", source_ids=sources, contract_ids=lookup)
