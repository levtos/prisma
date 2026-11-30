"""Immutable configuration-derived indexes, shared only for one configuration."""

from collections import Counter, defaultdict
from collections.abc import Collection, Iterator, Mapping
from dataclasses import dataclass, field, replace
from functools import partial
from typing import TYPE_CHECKING, Any

from . import slots
from .registry import (
    Binding,
    Contract,
    RegistryConfig,
    Source,
    required_sources,
    resolve_indexed_ref,
    topological,
)

if TYPE_CHECKING:
    from .runtime import Runtime


@dataclass
class RevisionPlan:
    config: RegistryConfig
    references: dict[str, tuple[str, str | None]]
    sources: dict[str, Source]
    bindings: dict[str, Binding]
    by_source: dict[str, str]
    ha_by_entity: dict[str, list[Binding]]
    mqtt_by_topic: dict[str, list[Binding]]
    source_bindings: dict[str, list[Binding]]
    dependencies: dict[str, Any]
    required: set[str]
    protected: set[str]
    requires_ha: bool
    order: list[Contract]
    contract_rank: dict[str, int]
    enabled_contracts: int
    dependents: dict[str, set[str]]
    contract_dependents: dict[str, set[str]]
    measured_by: dict[str, set[str]]
    synthesized: dict[str, Binding]
    transports: dict[str, set[str]]
    ha_bindings: set[str]
    mqtt_bindings: set[str]
    mqtt_connectivity: bool
    calendar_bindings: dict[str, Binding]
    coverages: dict[str, tuple[Source, Binding]]
    refresh_contracts: tuple[Contract, ...]
    refresh_bindings: dict[str, Binding]
    contract_ids: tuple[str, ...]
    contract_names: dict[str, str]
    profiled_sources: set[str]
    scheduled_alarms: bool
    contract_positions: dict[str, int]
    source_positions: dict[str, int]
    binding_positions: dict[str, int]
    # Aggregates maintained per object change (ADR 0035). ``build`` remains the
    # startup reference; ``contract_change`` updates them proportionally.
    source_users: dict[str, int] = field(default_factory=dict)
    protected_base: frozenset[str] = frozenset()
    protected_contracts: frozenset[str] = frozenset()
    command_types: frozenset[tuple[str, int]] = frozenset()
    ha_contracts: int = 0
    requires_ha_other: bool = False
    alarm_contracts: int = 0
    alarm_other: bool = False
    evaluation_cost: int = 0
    ha_projected: int = 0
    definition_positions: dict[tuple[str, int], int] = field(default_factory=dict)
    catalog_positions: dict[str, int] = field(default_factory=dict)
    # Contracts (enabled or not) whose refresh plan reads a contract field.
    refresh_readers: dict[str, set[str]] = field(default_factory=dict)
    dependency_users: dict[str, set[str]] = field(default_factory=dict)
    dependency_positions: dict[str, int] = field(default_factory=dict)
    # Dependencies whose monitor is a source, and contracts refreshing a source.
    monitor_dependencies: dict[str, set[str]] = field(default_factory=dict)
    refresh_targets: dict[str, set[str]] = field(default_factory=dict)

    def affected(self, roots: set[str]) -> set[str]:
        affected = set(roots)
        pending = list(roots)
        while pending:
            for dependent in self.dependents.get(pending.pop(), ()):
                if dependent not in affected:
                    affected.add(dependent)
                    pending.append(dependent)
        return affected

    def selected(self, keys: set[str]) -> list[Contract]:
        return [
            self.order[index]
            for index in sorted(
                self.contract_rank[key] for key in keys if key in self.contract_rank
            )
        ]


def build(config: RegistryConfig) -> RevisionPlan:
    sources = {source.source_id: source for source in config.sources}
    bindings = {binding.binding_id: binding for binding in config.bindings}
    by_source = {binding.source_id: binding.binding_id for binding in config.bindings}
    ha_by_entity: defaultdict[str, list[Binding]] = defaultdict(list)
    mqtt_by_topic: defaultdict[str, list[Binding]] = defaultdict(list)
    source_bindings: defaultdict[str, list[Binding]] = defaultdict(list)
    for binding in config.bindings:
        adapter = binding.adapter
        source_bindings[binding.source_id].append(binding)
        if adapter.ha_entity_id and adapter.kind in {"ha_state", "ha_attribute"}:
            ha_by_entity[adapter.ha_entity_id].append(binding)
        if adapter.mqtt_topic and adapter.kind == "mqtt":
            mqtt_by_topic[adapter.mqtt_topic].append(binding)
    dependencies = {item.dependency_id: item for item in config.dependencies}
    resolve = partial(
        resolve_indexed_ref,
        source_ids=sources,
        contract_ids={contract.contract_id for contract in config.contracts},
    )
    references = {
        ref: resolve(ref)
        for ref in {item.ref for contract in config.contracts for item in contract.inputs}
    }
    refresh_contracts = tuple(
        item for item in config.contracts if item.enabled and item.refresh_plan is not None
    )
    for contract in refresh_contracts:
        assert contract.refresh_plan is not None
        plan = contract.refresh_plan
        for ref in (plan.trigger_ref, plan.stop_when.reference() if plan.stop_when else None):
            if ref is not None and ref not in references:
                references[ref] = resolve(ref)
    calendar_bindings = {b.source_id: b for b in config.bindings if b.adapter.kind == "ha_calendar"}

    def lookup(ref: str) -> tuple[str, str | None]:
        return references[ref]

    required = required_sources(config, resolve=lookup)
    protected = {
        source.source_id
        for source in config.sources
        if source.source_type == "event" or source.sensor_kind in {"contact", "motion"}
    }
    upstream: dict[str, set[str]] = {key: {key} for key in sources}
    definitions = {(item.type_id, item.type_version): item for item in config.definitions}

    protected_base = frozenset(protected)
    protected_contracts: set[str] = set()
    order = topological(config, resolve=lookup)
    dependents: defaultdict[str, set[str]] = defaultdict(set)
    contract_dependents: defaultdict[str, set[str]] = defaultdict(set)
    measured_by: defaultdict[str, set[str]] = defaultdict(set)
    transports: defaultdict[str, set[str]] = defaultdict(set)
    for source in config.sources:
        key = source.source_id
        dependency = dependencies[source.dependency_id]
        measured_by[key].add(key)
        if liveness := source.freshness.liveness_source:
            measured_by[liveness].add(key)
        reference = source.sensor_profile.stuck.reference if source.sensor_profile else None
        for ref in (
            source.freshness.liveness_source,
            dependency.source_id,
            reference.ref if reference else None,
        ):
            if ref:
                dependents[ref].add(key)
        connectivity = any(b.adapter.kind == "connectivity" for b in source_bindings[key])
        if connectivity or dependency.kind != "ha" or dependency.monitor != "internal":
            transports[dependency.kind].add(key)
        if connectivity and dependency.kind != "mqtt":
            transports["ha"].add(key)
    for contract in order:
        for item in contract.inputs:
            upstream_id = references[item.ref][0]
            contract_dependents[upstream_id].add(contract.contract_id)
            if contract.enabled:
                dependents[upstream_id].add(contract.contract_id)
        reached = set().union(
            *(upstream.get(references[item.ref][0], set()) for item in contract.inputs)
        )
        upstream[contract.contract_id] = reached
        if protected_kind(contract, definitions):
            protected_contracts.add(contract.contract_id)
            protected.update(reached)
    _close_protected(protected, sources, dependencies)
    command_types = frozenset(
        (item.type_id, item.type_version)
        for item in config.definitions
        if item.language_version == 6 and item.machine and item.machine.commands
    )
    ha_contracts = sum(ha_contract(contract, command_types) for contract in config.contracts)
    requires_ha_other = _requires_ha_other(config, sources, required)
    alarm_contracts = sum(alarm_contract(contract) for contract in config.contracts)
    alarm_other = (
        any(b.adapter.calendar or b.adapter.kind == "manual" for b in config.bindings)
        or any(d.machine and d.machine.unknown_deadline for d in config.definitions)
        or any(s.value_origin for s in config.sources)
    )
    source_users: defaultdict[str, int] = defaultdict(int)
    refresh_readers: defaultdict[str, set[str]] = defaultdict(set)
    for contract in config.contracts:
        for source_id in direct_sources(contract, lookup):
            source_users[source_id] += 1
        for ref in refresh_refs(contract):
            try:
                target = (references.get(ref) or resolve(ref))[0]
            except ValueError:
                continue
            refresh_readers[target].add(contract.contract_id)
    return RevisionPlan(
        config,
        references,
        sources,
        bindings,
        by_source,
        dict(ha_by_entity),
        dict(mqtt_by_topic),
        dict(source_bindings),
        dependencies,
        required,
        protected,
        ha_contracts > 0 or requires_ha_other,
        order,
        {contract.contract_id: index for index, contract in enumerate(order)},
        sum(contract.enabled for contract in order),
        dict(dependents),
        dict(contract_dependents),
        dict(measured_by),
        {
            b.source_id: b
            for b in config.bindings
            if b.adapter.calendar is not None or b.adapter.kind == "connectivity"
        },
        dict(transports),
        {b.binding_id for b in config.bindings if b.adapter.kind.startswith("ha_")},
        {b.binding_id for b in config.bindings if b.adapter.kind == "mqtt"},
        any(
            b.adapter.kind == "connectivity"
            and dependencies[sources[b.source_id].dependency_id].kind == "mqtt"
            for b in config.bindings
        ),
        calendar_bindings,
        {
            s.source_id: (s, calendar_bindings[s.source_id])
            for s in config.sources
            if s.calendar_coverage_months
        },
        refresh_contracts,
        {
            target: bindings[by_source[target]]
            for contract in refresh_contracts
            if contract.refresh_plan
            for target in contract.refresh_plan.targets
        },
        tuple(contract.contract_id for contract in order),
        {c.contract_id: c.display_name or c.contract_id for c in order},
        {f"sensor:{s.source_id}" for s in config.sources if s.sensor_profile},
        alarm_contracts > 0 or alarm_other,
        {contract.contract_id: index for index, contract in enumerate(config.contracts)},
        {source.source_id: index for index, source in enumerate(config.sources)},
        {binding.binding_id: index for index, binding in enumerate(config.bindings)},
        dict(source_users),
        protected_base,
        frozenset(protected_contracts),
        command_types,
        ha_contracts,
        requires_ha_other,
        alarm_contracts,
        alarm_other,
        sum(evaluation_cost(contract, definitions) for contract in config.contracts),
        sum(bool(c.enabled and c.ha_projection) for c in config.contracts),
        {key: index for index, key in enumerate(definitions)},
        {catalog.catalog_id: index for index, catalog in enumerate(config.catalogs)},
        dict(refresh_readers),
        _dependency_users(config.sources),
        {item.dependency_id: index for index, item in enumerate(config.dependencies)},
        _monitors(config.dependencies),
        _refresh_targets(config.contracts),
    )


def _monitors(dependencies: Any) -> dict[str, set[str]]:
    result: defaultdict[str, set[str]] = defaultdict(set)
    for item in dependencies:
        if item.source_id:
            result[item.source_id].add(item.dependency_id)
    return dict(result)


def _refresh_targets(contracts: Any) -> dict[str, set[str]]:
    result: defaultdict[str, set[str]] = defaultdict(set)
    for contract in contracts:
        for target in refresh_target_ids(contract):
            result[target].add(contract.contract_id)
    return dict(result)


def refresh_target_ids(contract: Contract | None) -> set[str]:
    plan = contract.refresh_plan if contract is not None else None
    return set(plan.targets) if plan is not None else set()


def refresh_refs(contract: Contract) -> list[str]:
    plan = contract.refresh_plan
    if plan is None:
        return []
    return [plan.trigger_ref] + ([plan.stop_when.reference()] if plan.stop_when else [])


def _dependency_users(sources: Any) -> dict[str, set[str]]:
    users: defaultdict[str, set[str]] = defaultdict(set)
    for source in sources:
        users[source.dependency_id].add(source.source_id)
    return dict(users)


PROTECTED_TYPES = frozenset(
    {
        "opening.single_contact",
        "opening.dual_contact",
        "communication.call_active",
        "climate.toilet_event",
    }
)
ALARM_TYPES = frozenset({"opening.dual_contact", "opening.single_contact", "opening_zone.facts"})
EVALUATION_LIMIT = 8192
HA_PROJECTION_LIMIT = 256


def _event_rule(node: Any) -> bool:
    if isinstance(node, dict):
        return (
            node.get("op") == "event_match"
            or node.get("op") == "temporal"
            and node.get("operation") == "edge"
            or any(_event_rule(value) for value in node.values())
        )
    return isinstance(node, (list, tuple)) and any(_event_rule(value) for value in node)


def protected_kind(contract: Contract, definitions: Mapping[tuple[str, int], Any]) -> bool:
    if not contract.enabled:
        return False
    definition = definitions.get((contract.type_id, contract.type_version))
    return contract.type_id in PROTECTED_TYPES or (
        definition is not None
        and (definition.machine is not None or _event_rule(definition.model_dump(mode="json")))
    )


def ha_contract(contract: Contract, command_types: frozenset[tuple[str, int]]) -> bool:
    return contract.enabled and bool(
        contract.ha_projection
        or contract.refresh_plan
        or (contract.type_id, contract.type_version) in command_types
    )


def alarm_contract(contract: Contract) -> bool:
    return contract.enabled and contract.type_id in ALARM_TYPES


def evaluation_cost(contract: Contract, definitions: Mapping[tuple[str, int], Any]) -> int:
    from .declarative import all_rules

    definition = definitions.get((contract.type_id, contract.type_version))
    return 2 * len(all_rules(definition)) if contract.enabled and definition is not None else 0


def direct_sources(contract: Contract, lookup: Any) -> list[str]:
    """Sources an enabled contract reads directly (``required_sources`` roots)."""
    if not contract.enabled:
        return []
    return [
        ref for ref, field_name in map(lookup, (i.ref for i in contract.inputs)) if not field_name
    ]


def _close_protected(
    protected: set[str], sources: Mapping[str, Source], dependencies: Mapping[str, Any]
) -> None:
    # A protected source's liveness/monitor/reference changes are inputs too.
    pending = list(protected)
    while pending:
        source = sources[pending.pop()]
        for ref in (source.freshness.liveness_source, dependencies[source.dependency_id].source_id):
            if ref and ref not in protected:
                protected.add(ref)
                pending.append(ref)


def _requires_ha_other(
    config: RegistryConfig, sources: Mapping[str, Source], required: set[str]
) -> bool:
    ha_dependencies = {item.dependency_id for item in config.dependencies if item.kind != "mqtt"}
    return bool(
        config.notifications
        and (config.notifications.signal.enabled or config.notifications.configuration.enabled)
    ) or any(
        (binding.source_id in required or binding.adapter.kind == "ha_calendar")
        and (
            binding.adapter.kind.startswith("ha_")
            or binding.adapter.kind == "connectivity"
            and sources[binding.source_id].dependency_id in ha_dependencies
        )
        for binding in config.bindings
    )


def _structure(runtime: Runtime, config: RegistryConfig) -> Any:
    from .revision_plan import build

    key = id(config)
    if key not in runtime._structures:
        runtime._structures[key] = build(config)
        if len(runtime._structures) > 4:
            runtime._structures.pop(next(iter(runtime._structures)))
    return runtime._structures[key]


slots.CONFIGURATION["_structure"] = _structure


def contract_metadata_projection(
    current: RevisionPlan, updated: Contract
) -> tuple[RegistryConfig, RevisionPlan, int]:
    key = updated.contract_id
    position = current.contract_positions[key]
    previous = current.config.contracts[position]
    if (
        previous.model_copy(
            update={"display_name": updated.display_name, "description": updated.description}
        )
        != updated
    ):
        raise ValueError("contract_metadata_only")
    contracts = list(current.config.contracts)
    contracts[position] = updated
    config = current.config.model_copy(update={"contracts": tuple(contracts)})
    order = current.order.copy()
    order[current.contract_rank[key]] = updated
    return (
        config,
        replace(
            current,
            config=config,
            order=order,
            contract_names={**current.contract_names, key: updated.display_name or key},
            refresh_contracts=tuple(
                updated if contract.contract_id == key else contract
                for contract in current.refresh_contracts
            ),
        ),
        position,
    )


slots.CONFIGURATION["contract_metadata_projection"] = contract_metadata_projection


def source_metadata_projection(
    current: RevisionPlan, key: str, name: str
) -> tuple[RegistryConfig, RevisionPlan, int]:
    position = current.source_positions[key]
    updated = current.sources[key].model_copy(update={"display_name": name})
    sources = list(current.config.sources)
    sources[position] = updated
    config = current.config.model_copy(update={"sources": tuple(sources)})
    coverages = current.coverages
    if key in coverages:
        coverages = {**coverages, key: (updated, coverages[key][1])}
    return (
        config,
        replace(
            current, config=config, sources={**current.sources, key: updated}, coverages=coverages
        ),
        position,
    )


def binding_metadata_projection(
    current: RevisionPlan, key: str, name: str
) -> tuple[RegistryConfig, RevisionPlan, int]:
    position = current.binding_positions[key]
    previous = current.bindings[key]
    updated = previous.model_copy(update={"display_name": name})
    bindings = list(current.config.bindings)
    bindings[position] = updated
    config = current.config.model_copy(update={"bindings": tuple(bindings)})

    def replace_in(index: dict[str, Binding], field: str) -> dict[str, Binding]:
        return {**index, field: updated} if index.get(field) is previous else index

    def replace_bucket(
        index: dict[str, list[Binding]], field: str | None
    ) -> dict[str, list[Binding]]:
        if field is None or field not in index:
            return index
        return {**index, field: [updated if row is previous else row for row in index[field]]}

    source = updated.source_id
    coverages = current.coverages
    if source in coverages and coverages[source][1] is previous:
        coverages = {**coverages, source: (coverages[source][0], updated)}
    return (
        config,
        replace(
            current,
            config=config,
            bindings={**current.bindings, key: updated},
            source_bindings=replace_bucket(current.source_bindings, source),
            ha_by_entity=replace_bucket(current.ha_by_entity, updated.adapter.ha_entity_id),
            mqtt_by_topic=replace_bucket(current.mqtt_by_topic, updated.adapter.mqtt_topic),
            synthesized=replace_in(current.synthesized, source),
            refresh_bindings=replace_in(current.refresh_bindings, source),
            calendar_bindings=replace_in(current.calendar_bindings, source),
            coverages=coverages,
        ),
        position,
    )


slots.CONFIGURATION["source_metadata_projection"] = source_metadata_projection
slots.CONFIGURATION["binding_metadata_projection"] = binding_metadata_projection


class StructureConflict(ValueError):
    """A global rule failed for one object; the message is the diagnostic code."""

    def __init__(self, code: str, object_id: str) -> None:
        super().__init__(code)
        self.code = code
        self.object_id = object_id


class _Keys(Collection[str]):
    """Membership view over an index; enumeration would scan the inventory."""

    def __init__(
        self, base: Collection[str], extra: Collection[str] = (), removed: Collection[str] = ()
    ) -> None:
        self.base, self.extra, self.removed = base, extra, removed

    def __contains__(self, key: object) -> bool:
        return (key in self.base or key in self.extra) and key not in self.removed

    def __iter__(self) -> Iterator[str]:
        raise AssertionError("index membership view enumerated the inventory")

    def __len__(self) -> int:
        raise AssertionError("index membership view counted the inventory")


class _Definitions(Mapping[tuple[str, int], Any]):
    def __init__(self, plan: RevisionPlan) -> None:
        self.plan = plan

    def __getitem__(self, key: tuple[str, int]) -> Any:
        return self.plan.config.definitions[self.plan.definition_positions[key]]

    def __iter__(self) -> Iterator[tuple[str, int]]:
        raise AssertionError("definition view enumerated the inventory")

    def __len__(self) -> int:
        return len(self.plan.definition_positions)


@dataclass
class ContractChange:
    config: RegistryConfig
    plan: RevisionPlan
    position: int | None
    affected: set[str]
    counters: Counter[str]
    lineage: set[str] = field(default_factory=set)


def _closure(start: str, edges: Mapping[str, set[str]]) -> set[str]:
    found: set[str] = set()
    pending = [start]
    while pending:
        for item in edges.get(pending.pop(), ()):
            if item not in found:
                found.add(item)
                pending.append(item)
    return found


def _rebucket(
    index: dict[str, set[str]], key: str, removed: Collection[str], added: Collection[str]
) -> dict[str, set[str]]:
    """Copy-on-write update of the buckets this object actually touches."""
    if not removed and not added:
        return index
    result = dict(index)
    for upstream in removed:
        bucket = result.get(upstream, set()) - {key}
        if bucket:
            result[upstream] = bucket
        else:
            result.pop(upstream, None)
    for upstream in added:
        result[upstream] = result.get(upstream, set()) | {key}
    return result


def contract_change(
    current: RevisionPlan, old: Contract | None, new: Contract | None
) -> ContractChange:
    """Derive the next plan from one contract insert, update or delete.

    Work is bounded by the edited contract, its references and its dependants.
    Only topology-moving or deleting edits renumber ranks; counters record it.
    """
    if old is None and new is None:
        raise ValueError("contract_change_empty")
    counters: Counter[str] = Counter()
    key = (new or old).contract_id  # type: ignore[union-attr]
    known = current.contract_rank
    if old is None and key in known or old is not None and key not in known:
        raise StructureConflict("duplicate_identity", key)
    if old is None and key in current.sources:
        raise StructureConflict("ambiguous_identity", key)
    ids = _Keys(known, extra={key} if old is None else (), removed={key} if new is None else ())
    lookup = partial(resolve_indexed_ref, source_ids=current.sources, contract_ids=ids)
    definitions = _Definitions(current)

    def captured(identity: str) -> bool:
        # A new identity must not change what an existing reference means.
        prefix = identity.rpartition(".")[0]
        while prefix and prefix not in known:
            prefix = prefix.rpartition(".")[0]
        if not prefix:
            return False
        readers = current.contract_dependents.get(prefix, set()) | current.refresh_readers.get(
            prefix, set()
        )
        for reader in readers:
            contract = current.order[current.contract_rank[reader]]
            refs = [item.ref for item in contract.inputs] + refresh_refs(contract)
            if any(ref == identity or ref.startswith(identity + ".") for ref in refs):
                return True
        return False

    if old is None and captured(key):
        raise StructureConflict("ambiguous_identity", key)

    descendants = _closure(key, current.contract_dependents) if old is not None else set()
    if new is None:
        readers = descendants | (current.refresh_readers.get(key, set()) - {key})
        if readers:
            raise StructureConflict("object_in_use", key)

    new_refs: dict[str, tuple[str, str | None]] = {}
    if new is not None:
        for ref in [item.ref for item in new.inputs] + refresh_refs(new):
            try:
                # Always resolve against the current identities: a cached entry
                # may predate a contract that now owns a longer prefix.
                new_refs[ref] = lookup(ref)
            except ValueError:
                raise StructureConflict("input_reference", key) from None
            if old is None and ref == key:
                raise StructureConflict("contract_cycle", key)
    new_edges = {new_refs[item.ref][0] for item in new.inputs} if new else set()
    old_edges = {current.references[item.ref][0] for item in old.inputs} if old else set()
    upstream_contracts = {edge for edge in new_edges if edge in ids}
    if upstream_contracts & (descendants | {key}):
        raise StructureConflict("contract_cycle", key)

    contracts = list(current.config.contracts)
    positions = current.contract_positions
    position: int | None
    if old is None:
        assert new is not None
        position = len(contracts)
        contracts.append(new)
        positions = {**positions, key: position}
    elif new is None:
        position = None
        del contracts[positions[key]]
        positions = {item.contract_id: index for index, item in enumerate(contracts)}
        counters["position_rebuild"] += len(contracts)
    else:
        position = positions[key]
        contracts[position] = new
    config = current.config.model_copy(update={"contracts": tuple(contracts)})

    order = current.order.copy()
    rank = current.contract_rank
    if old is None:
        assert new is not None
        order.append(new)
        rank = {**rank, key: len(order) - 1}
    elif new is None:
        order.pop(rank[key])
        rank = {item.contract_id: index for index, item in enumerate(order)}
        counters["rank_rebuild"] += len(order)
    elif all(rank[edge] < rank[key] for edge in upstream_contracts):
        order[rank[key]] = new
    else:
        moved = descendants | {key}
        block = [
            new if item.contract_id == key else item for item in order if item.contract_id in moved
        ]
        order = [item for item in order if item.contract_id not in moved] + block
        rank = {item.contract_id: index for index, item in enumerate(order)}
        counters["rank_rebuild"] += len(order)

    inputs_changed = old is None or new is None or old.inputs != new.inputs
    if config.fingerprint_version >= 2 and new is not None and inputs_changed:
        depths: dict[str, int] = {}

        def depth(identity: str) -> int:
            if identity not in depths:
                contract = order[rank[identity]]
                depths[identity] = 1 + max(
                    (
                        depth(edge)
                        for item in contract.inputs
                        if (edge := (new_refs.get(item.ref) or current.references[item.ref])[0])
                        in ids
                    ),
                    default=0,
                )
                counters["depth_checked"] += 1
            return depths[identity]

        for identity in sorted(descendants | {key}, key=rank.__getitem__):
            if depth(identity) > 64:
                raise StructureConflict("contract_graph_depth", key)

    contract_dependents = _rebucket(
        current.contract_dependents, key, old_edges - new_edges, new_edges - old_edges
    )
    old_enabled = old_edges if old is not None and old.enabled else set()
    new_enabled = new_edges if new is not None and new.enabled else set()
    dependents = _rebucket(
        current.dependents, key, old_enabled - new_enabled, new_enabled - old_enabled
    )
    if new is None:
        # Never mutate the shared indexes of the previous plan.
        if key in contract_dependents:
            contract_dependents = {k: v for k, v in contract_dependents.items() if k != key}
        if key in dependents:
            dependents = {k: v for k, v in dependents.items() if k != key}
    counters["index_buckets"] += len(old_edges ^ new_edges) + len(old_enabled ^ new_enabled)
    references = current.references
    if any(references.get(ref) != target for ref, target in new_refs.items()):
        references = {**references, **new_refs}
    refresh_readers = _rebucket(
        current.refresh_readers,
        key,
        {_previous_target(current, known, ref) for ref in refresh_refs(old)} - {None}
        if old
        else set(),
        {new_refs[ref][0] for ref in refresh_refs(new)} if new else set(),
    )

    def roots(contract: Contract | None, resolve: Any) -> Counter[str]:
        return Counter(direct_sources(contract, resolve)) if contract is not None else Counter()

    removed_roots = roots(old, lambda ref: current.references[ref])
    added_roots = roots(new, lambda ref: new_refs[ref])
    source_users = current.source_users
    required = current.required
    requires_ha_other = current.requires_ha_other
    if removed_roots != added_roots:
        users = Counter(source_users)
        users.subtract(removed_roots)
        users.update(added_roots)
        source_users = {item: count for item, count in users.items() if count > 0}
        if source_users.keys() != current.source_users.keys():
            required = _required_closure(source_users, current)
            requires_ha_other = _requires_ha_other(config, current.sources, required)
            counters["required_rebuild"] += 1

    was = old is not None and key in current.protected_contracts
    now = new is not None and protected_kind(new, definitions)
    protected_contracts = current.protected_contracts
    protected = current.protected
    if was or now or inputs_changed and descendants & protected_contracts:
        protected_contracts = (protected_contracts - {key}) | ({key} if now else set())
        protected = _protected_closure(current, protected_contracts, order, rank, new_refs)
        counters["protected_rebuild"] += 1

    def delta(function: Any) -> int:
        return (function(new) if new is not None else 0) - (function(old) if old is not None else 0)

    cost = current.evaluation_cost + delta(lambda c: evaluation_cost(c, definitions))
    if cost > EVALUATION_LIMIT and delta(lambda c: evaluation_cost(c, definitions)) > 0:
        raise StructureConflict("registry_evaluation_limit", key)
    projected = current.ha_projected + delta(lambda c: int(c.enabled and c.ha_projection))
    if projected > HA_PROJECTION_LIMIT and delta(lambda c: int(c.enabled and c.ha_projection)) > 0:
        raise StructureConflict("ha_projection_limit", key)
    ha_contracts = current.ha_contracts + delta(
        lambda c: int(ha_contract(c, current.command_types))
    )
    alarm_contracts = current.alarm_contracts + delta(lambda c: int(alarm_contract(c)))

    refresh_contracts = current.refresh_contracts
    if (old is not None and old.refresh_plan) or (new is not None and new.refresh_plan):
        listed = [c for c in refresh_contracts if c.contract_id != key]
        if new is not None and new.enabled and new.refresh_plan is not None:
            listed.append(new)
        refresh_contracts = tuple(sorted(listed, key=lambda c: positions[c.contract_id]))
    refresh_bindings = (
        current.refresh_bindings
        if refresh_contracts is current.refresh_contracts
        else {
            target: current.bindings[current.by_source[target]]
            for contract in refresh_contracts
            if contract.refresh_plan
            for target in contract.refresh_plan.targets
        }
    )
    names = dict(current.contract_names)
    names.pop(key, None)
    if new is not None:
        names[key] = new.display_name or key
    plan = replace(
        current,
        config=config,
        references=references,
        required=required,
        protected=protected,
        requires_ha=ha_contracts > 0 or requires_ha_other,
        order=order,
        contract_rank=rank,
        enabled_contracts=current.enabled_contracts + delta(lambda c: int(c.enabled)),
        dependents=dependents,
        contract_dependents=contract_dependents,
        refresh_contracts=refresh_contracts,
        refresh_bindings=refresh_bindings,
        contract_ids=current.contract_ids
        if rank is current.contract_rank
        else tuple(item.contract_id for item in order),
        contract_names=names,
        scheduled_alarms=alarm_contracts > 0 or current.alarm_other,
        contract_positions=positions,
        source_users=source_users,
        protected_contracts=protected_contracts,
        ha_contracts=ha_contracts,
        requires_ha_other=requires_ha_other,
        alarm_contracts=alarm_contracts,
        evaluation_cost=cost,
        ha_projected=projected,
        refresh_readers=refresh_readers,
        refresh_targets=_rebucket(
            current.refresh_targets,
            key,
            refresh_target_ids(old) - refresh_target_ids(new),
            refresh_target_ids(new) - refresh_target_ids(old),
        ),
    )
    affected = plan.affected({key}) if new is not None else set()
    # Lineage fingerprints follow every reader, enabled or not.
    lineage = {key} | _closure(key, contract_dependents) if new is not None else set()
    return ContractChange(config, plan, position, affected, counters, lineage)


def _previous_target(plan: RevisionPlan, known: Collection[str], ref: str) -> Any:
    found = plan.references.get(ref)
    if found is not None:
        return found[0]
    try:
        return resolve_indexed_ref(ref, source_ids=plan.sources, contract_ids=known)[0]
    except ValueError:
        return None


def _required_closure(users: Mapping[str, int], plan: RevisionPlan) -> set[str]:
    needed = set(users)
    pending = list(needed)
    while pending:
        source = plan.sources[pending.pop()]
        reference = source.sensor_profile.stuck.reference if source.sensor_profile else None
        for ref in (
            source.freshness.liveness_source,
            plan.dependencies[source.dependency_id].source_id,
            reference.ref if reference else None,
        ):
            if ref and ref not in needed:
                needed.add(ref)
                pending.append(ref)
    return needed


def _protected_closure(
    plan: RevisionPlan,
    protected_contracts: frozenset[str],
    order: list[Contract],
    rank: Mapping[str, int],
    new_refs: Mapping[str, tuple[str, str | None]],
) -> set[str]:
    """Sources reached by protected contracts; walks only their upstream graph."""
    reached: dict[str, set[str]] = {}

    def upstream(identity: str) -> set[str]:
        if identity in plan.sources:
            return {identity}
        if identity not in reached:
            reached[identity] = set()
            contract = order[rank[identity]]
            reached[identity] = set().union(
                *(
                    upstream((new_refs.get(item.ref) or plan.references[item.ref])[0])
                    for item in contract.inputs
                )
            )
        return reached[identity]

    protected = set(plan.protected_base)
    for identity in protected_contracts:
        protected |= upstream(identity)
    _close_protected(protected, plan.sources, plan.dependencies)
    return protected


Pair = tuple[Any, Any]


def _rebucket_many(
    index: dict[str, set[str]], moves: Mapping[str, tuple[str | None, str | None]]
) -> dict[str, set[str]]:
    """Move members between buckets: member -> (old bucket, new bucket)."""
    result = index
    for member, (old, new) in moves.items():
        if old != new:
            result = _rebucket(result, member, {old} if old else set(), {new} if new else set())
    return result


def _check_references(
    current: RevisionPlan,
    sources: Mapping[str, Pair],
    bindings: Mapping[str, Pair],
    dependencies: Mapping[str, Pair],
) -> None:
    """Unknown targets become findings before the delta indexes them."""

    def source_exists(key: str) -> bool:
        if key in sources:
            return sources[key][1] is not None
        return key in current.sources

    def dependency_exists(key: str) -> bool:
        if key in dependencies:
            return dependencies[key][1] is not None
        return key in current.dependencies

    for key, (_, new) in sources.items():
        if new is None:
            continue
        if not dependency_exists(new.dependency_id):
            raise StructureConflict("source_dependency", key)
        if new.freshness.liveness_source and not source_exists(new.freshness.liveness_source):
            raise StructureConflict("liveness_reference", key)
        reference = new.sensor_profile.stuck.reference if new.sensor_profile else None
        if reference and not source_exists(reference.ref):
            raise StructureConflict("sensor_reference", key)
    for key, (_, new) in bindings.items():
        if new is not None and not source_exists(new.source_id):
            raise StructureConflict("binding_source", key)
    for key, (_, new) in dependencies.items():
        if new is not None and new.source_id and not source_exists(new.source_id):
            raise StructureConflict("monitor_required", key)


@dataclass
class SourceSideChange:
    config: RegistryConfig
    plan: RevisionPlan
    touched: set[str]
    counters: Counter[str]


def _replace_rows(
    rows: tuple[Any, ...],
    positions: dict[str, int],
    identity: str,
    changes: Mapping[str, Pair],
    counters: Counter[str],
) -> tuple[tuple[Any, ...], dict[str, int]]:
    if not changes:
        return rows, positions
    result = list(rows)
    deleted = False
    for key, (old, new) in changes.items():
        if old is None:
            positions = {**positions, key: len(result)}
            result.append(new)
        elif new is None:
            result[positions[key]] = None
            deleted = True
        else:
            result[positions[key]] = new
    if deleted:
        result = [row for row in result if row is not None]
        positions = {getattr(row, identity): index for index, row in enumerate(result)}
        counters["position_rebuild"] += len(result)
    return tuple(result), positions


def _source_refs(source: Source, dependency: Any) -> list[str]:
    reference = source.sensor_profile.stuck.reference if source.sensor_profile else None
    return [
        ref
        for ref in (
            source.freshness.liveness_source,
            dependency.source_id if dependency is not None else None,
            reference.ref if reference else None,
        )
        if ref
    ]


def _move(
    index: Mapping[str, set[str]],
    removed: Collection[tuple[str, str]],
    added: Collection[tuple[str, str]],
) -> dict[str, set[str]]:
    """Copy-on-write edge update; only touched buckets are rebuilt."""
    result = dict(index)
    touched: dict[str, set[str]] = {}
    for bucket, member in removed:
        touched.setdefault(bucket, set(result.get(bucket, ()))).discard(member)
    for bucket, member in added:
        touched.setdefault(bucket, set(result.get(bucket, ()))).add(member)
    for bucket, members in touched.items():
        if members:
            result[bucket] = members
        else:
            result.pop(bucket, None)
    return result


def source_side_change(
    current: RevisionPlan,
    *,
    sources: Mapping[str, Pair] | None = None,
    bindings: Mapping[str, Pair] | None = None,
    dependencies: Mapping[str, Pair] | None = None,
) -> SourceSideChange:
    """Derive the next plan from source, binding and dependency row changes.

    Per-source entries are rebuilt only for touched sources: changed sources,
    sources of changed bindings and users of changed dependencies. Closure
    aggregates (required, protected) and the binding-wide flags are recomputed
    once and recorded in the counters.
    """
    sources, bindings, dependencies = sources or {}, bindings or {}, dependencies or {}
    counters: Counter[str] = Counter()
    for key, (old, new) in sources.items():
        if old is None and (key in current.sources or key in current.contract_rank):
            raise StructureConflict("duplicate_identity", key)
        if old is None and key in current.references:
            raise StructureConflict("ambiguous_identity", key)
        deleted_bindings = {
            key for key, (_, new_binding) in bindings.items() if new_binding is None
        }
        deleted_dependencies = {
            key for key, (_, new_dependency) in dependencies.items() if new_dependency is None
        }
        if new is None and (
            current.contract_dependents.get(key)
            or current.dependents.get(key, set()) - current.contract_rank.keys()
            or current.refresh_targets.get(key)
            or {b.binding_id for b in current.source_bindings.get(key, ())} - deleted_bindings
            or current.monitor_dependencies.get(key, set()) - deleted_dependencies
        ):
            raise StructureConflict("object_in_use", key)
    for key, (old, new) in dependencies.items():
        if old is None and key in current.dependencies:
            raise StructureConflict("duplicate_identity", key)
        remaining = current.dependency_users.get(key, set()) - {
            source_id for source_id, (_, new_source) in sources.items() if new_source is None
        }
        if new is None and remaining:
            raise StructureConflict("object_in_use", key)
    for key, (old, new) in bindings.items():
        if old is None and key in current.bindings:
            raise StructureConflict("duplicate_identity", key)
        if old is not None and (new is None or new.source_id != old.source_id):
            # The last binding of a refreshed or monitoring source must stay.
            others = [
                b
                for b in current.source_bindings.get(old.source_id, ())
                if b.binding_id != key and b.binding_id not in bindings
            ]
            if not others and (
                current.refresh_targets.get(old.source_id)
                or current.monitor_dependencies.get(old.source_id)
            ):
                raise StructureConflict("object_in_use", key)
    _check_references(current, sources, bindings, dependencies)

    config = current.config
    source_rows, source_positions = _replace_rows(
        config.sources, current.source_positions, "source_id", sources, counters
    )
    binding_rows, binding_positions = _replace_rows(
        config.bindings, current.binding_positions, "binding_id", bindings, counters
    )
    dependency_rows, dependency_positions = _replace_rows(
        config.dependencies, current.dependency_positions, "dependency_id", dependencies, counters
    )
    config = config.model_copy(
        update={"sources": source_rows, "bindings": binding_rows, "dependencies": dependency_rows}
    )
    new_sources = dict(current.sources)
    for key, (_, new) in sources.items():
        if new is None:
            new_sources.pop(key, None)
        else:
            new_sources[key] = new
    new_bindings = dict(current.bindings)
    for key, (_, new) in bindings.items():
        if new is None:
            new_bindings.pop(key, None)
        else:
            new_bindings[key] = new
    new_dependencies = dict(current.dependencies)
    for key, (_, new) in dependencies.items():
        if new is None:
            new_dependencies.pop(key, None)
        else:
            new_dependencies[key] = new

    touched = set(sources)
    for old, new in bindings.values():
        touched.update(item.source_id for item in (old, new) if item is not None)
    for key in dependencies:
        touched |= current.dependency_users.get(key, set())
    touched_bindings = {
        binding.binding_id for key in touched for binding in current.source_bindings.get(key, ())
    } | set(bindings)
    for key in touched:
        if key not in new_sources and any(
            binding.source_id == key for binding in (new for _, new in bindings.values()) if binding
        ):
            raise StructureConflict("binding_source", key)
    counters["touched_sources"] = len(touched)

    def source_bindings_of(key: str, plan_bindings: Mapping[str, Binding]) -> list[Binding]:
        listed = {
            binding.binding_id: binding
            for binding in current.source_bindings.get(key, ())
            if binding.binding_id not in bindings
        }
        for binding_id, (_, new) in bindings.items():
            if new is not None and new.source_id == key:
                listed[binding_id] = new
        return sorted(listed.values(), key=lambda b: binding_positions[b.binding_id])

    def contributions(
        key: str,
        source: Source | None,
        listed: list[Binding],
        dependency_rows: Mapping[str, Any],
        source_rows: Mapping[str, Source],
    ) -> dict[str, Any]:
        result: dict[str, Any] = {
            "measured": set(),
            "edges": set(),
            "transports": set(),
            "synthesized": None,
            "calendar": None,
            "coverage": None,
        }
        if source is None:
            return result
        dependency = dependency_rows.get(source.dependency_id)
        result["measured"] = {(key, key)} | (
            {(source.freshness.liveness_source, key)} if source.freshness.liveness_source else set()
        )
        result["edges"] = {(ref, key) for ref in _source_refs(source, dependency)}
        connectivity = any(b.adapter.kind == "connectivity" for b in listed)
        if dependency is not None:
            if connectivity or dependency.kind != "ha" or dependency.monitor != "internal":
                result["transports"].add((dependency.kind, key))
            if connectivity and dependency.kind != "mqtt":
                result["transports"].add(("ha", key))
        for binding in listed:
            if binding.adapter.calendar is not None or binding.adapter.kind == "connectivity":
                result["synthesized"] = binding
            if binding.adapter.kind == "ha_calendar":
                result["calendar"] = binding
        if source.calendar_coverage_months and result["calendar"] is not None:
            result["coverage"] = (source, result["calendar"])
        return result

    before = {
        key: contributions(
            key,
            current.sources.get(key),
            list(current.source_bindings.get(key, ())),
            current.dependencies,
            current.sources,
        )
        for key in touched
    }
    after_bindings = {key: source_bindings_of(key, new_bindings) for key in touched}
    after = {
        key: contributions(
            key, new_sources.get(key), after_bindings[key], new_dependencies, new_sources
        )
        for key in touched
    }

    def collect(state: Mapping[str, dict[str, Any]], name: str) -> set[tuple[str, str]]:
        return set().union(*(item[name] for item in state.values())) if state else set()

    measured_by = _move(
        current.measured_by, collect(before, "measured"), collect(after, "measured")
    )
    for key in touched:
        if key in new_sources:
            measured_by.setdefault(key, {key})
        else:
            measured_by.pop(key, None)
    dependents = _move(current.dependents, collect(before, "edges"), collect(after, "edges"))
    transports = _move(
        current.transports, collect(before, "transports"), collect(after, "transports")
    )

    def keyed(field_name: str, name: str, index: Mapping[str, Any]) -> dict[str, Any]:
        result = dict(index)
        for key in touched:
            value = after[key][name]
            if value is None:
                result.pop(key, None)
            else:
                result[key] = value
        return result

    synthesized = keyed("synthesized", "synthesized", current.synthesized)
    calendar_bindings = keyed("calendar_bindings", "calendar", current.calendar_bindings)
    coverages = keyed("coverages", "coverage", current.coverages)

    source_bindings = dict(current.source_bindings)
    by_source = dict(current.by_source)
    for key in touched:
        if key in new_sources:
            source_bindings[key] = after_bindings[key]
        else:
            source_bindings.pop(key, None)
        if after_bindings[key]:
            by_source[key] = after_bindings[key][-1].binding_id
        else:
            by_source.pop(key, None)

    def bucketed(
        index: Mapping[str, list[Binding]], attribute: str, kinds: set[str]
    ) -> dict[str, list[Binding]]:
        result = dict(index)
        changed: set[str] = set()
        for binding_id in touched_bindings:
            for binding in (current.bindings.get(binding_id), new_bindings.get(binding_id)):
                value = getattr(binding.adapter, attribute, None) if binding else None
                if value and binding is not None and binding.adapter.kind in kinds:
                    changed.add(value)
        for value in changed:
            members = [
                binding
                for binding in index.get(value, ())
                if binding.binding_id not in touched_bindings
            ] + [
                binding
                for binding_id in touched_bindings
                if (binding := new_bindings.get(binding_id)) is not None
                and binding.adapter.kind in kinds
                and getattr(binding.adapter, attribute, None) == value
            ]
            members.sort(key=lambda b: binding_positions[b.binding_id])
            if members:
                result[value] = members
            else:
                result.pop(value, None)
        return result

    ha_by_entity = bucketed(current.ha_by_entity, "ha_entity_id", {"ha_state", "ha_attribute"})
    mqtt_by_topic = bucketed(current.mqtt_by_topic, "mqtt_topic", {"mqtt"})
    ha_bindings = set(current.ha_bindings) - touched_bindings
    ha_bindings |= {
        key
        for key in touched_bindings
        if key in new_bindings and new_bindings[key].adapter.kind.startswith("ha_")
    }
    mqtt_bindings = set(current.mqtt_bindings) - touched_bindings
    mqtt_bindings |= {
        key
        for key in touched_bindings
        if key in new_bindings and new_bindings[key].adapter.kind == "mqtt"
    }
    profiled = set(current.profiled_sources) - {f"sensor:{key}" for key in touched}
    profiled |= {
        f"sensor:{key}" for key in touched if key in new_sources and new_sources[key].sensor_profile
    }
    protected_base = (current.protected_base - touched) | {
        key
        for key in touched
        if key in new_sources
        and (
            new_sources[key].source_type == "event"
            or new_sources[key].sensor_kind in {"contact", "motion"}
        )
    }
    users = dict(current.dependency_users)
    for key, (old, new) in sources.items():
        if old is not None:
            users[old.dependency_id] = users.get(old.dependency_id, set()) - {key}
            if not users[old.dependency_id]:
                users.pop(old.dependency_id)
        if new is not None:
            users[new.dependency_id] = users.get(new.dependency_id, set()) | {key}

    staged = replace(
        current,
        config=config,
        sources=new_sources,
        bindings=new_bindings,
        dependencies=new_dependencies,
        by_source=by_source,
        ha_by_entity=ha_by_entity,
        mqtt_by_topic=mqtt_by_topic,
        source_bindings=source_bindings,
        dependents=dependents,
        measured_by=measured_by,
        synthesized=synthesized,
        transports=transports,
        ha_bindings=ha_bindings,
        mqtt_bindings=mqtt_bindings,
        calendar_bindings=calendar_bindings,
        coverages=coverages,
        profiled_sources=profiled,
        protected_base=frozenset(protected_base),
        source_positions=source_positions,
        binding_positions=binding_positions,
        dependency_positions=dependency_positions,
        dependency_users=users,
        monitor_dependencies=_rebucket_many(
            current.monitor_dependencies,
            {
                key: (
                    old.source_id if old is not None else None,
                    new.source_id if new is not None else None,
                )
                for key, (old, new) in dependencies.items()
            },
        ),
    )
    required = _required_closure(staged.source_users, staged)
    protected = _protected_closure(
        staged, staged.protected_contracts, staged.order, staged.contract_rank, {}
    )
    requires_ha_other = _requires_ha_other(config, new_sources, required)
    alarm_other = (
        any(b.adapter.calendar or b.adapter.kind == "manual" for b in config.bindings)
        or any(d.machine and d.machine.unknown_deadline for d in config.definitions)
        or any(s.value_origin for s in config.sources)
    )
    mqtt_connectivity = any(
        b.adapter.kind == "connectivity"
        and new_dependencies[new_sources[b.source_id].dependency_id].kind == "mqtt"
        for b in config.bindings
    )
    counters["aggregate_scans"] += 1
    refresh_bindings = {
        target: new_bindings[by_source[target]]
        for contract in current.refresh_contracts
        if contract.refresh_plan
        for target in contract.refresh_plan.targets
    }
    plan = replace(
        staged,
        required=required,
        protected=protected,
        requires_ha_other=requires_ha_other,
        requires_ha=current.ha_contracts > 0 or requires_ha_other,
        alarm_other=alarm_other,
        scheduled_alarms=current.alarm_contracts > 0 or alarm_other,
        mqtt_connectivity=mqtt_connectivity,
        refresh_bindings=refresh_bindings,
    )
    return SourceSideChange(config, plan, touched, counters)
