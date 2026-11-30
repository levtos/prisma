"""Immutable configuration-derived indexes, shared only for one configuration."""

from collections import defaultdict
from dataclasses import dataclass, replace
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

    def event_rule(node: Any) -> bool:
        if isinstance(node, dict):
            return (
                node.get("op") == "event_match"
                or node.get("op") == "temporal"
                and node.get("operation") == "edge"
                or any(event_rule(value) for value in node.values())
            )
        return isinstance(node, (list, tuple)) and any(event_rule(value) for value in node)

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
        definition = definitions.get((contract.type_id, contract.type_version))
        if contract.enabled and (
            contract.type_id
            in {
                "opening.single_contact",
                "opening.dual_contact",
                "communication.call_active",
                "climate.toilet_event",
            }
            or definition is not None
            and (definition.machine is not None or event_rule(definition.model_dump(mode="json")))
        ):
            protected.update(reached)
    # A protected source's liveness/monitor/reference changes are inputs too.
    pending = list(protected)
    while pending:
        source = sources[pending.pop()]
        for ref in (source.freshness.liveness_source, dependencies[source.dependency_id].source_id):
            if ref and ref not in protected:
                protected.add(ref)
                pending.append(ref)
    command_types = {
        (item.type_id, item.type_version)
        for item in config.definitions
        if item.language_version == 6 and item.machine and item.machine.commands
    }
    ha_dependencies = {item.dependency_id for item in config.dependencies if item.kind != "mqtt"}
    requires_ha = (
        any(
            contract.enabled
            and (
                contract.ha_projection
                or contract.refresh_plan
                or (contract.type_id, contract.type_version) in command_types
            )
            for contract in config.contracts
        )
        or bool(
            config.notifications
            and (config.notifications.signal.enabled or config.notifications.configuration.enabled)
        )
        or any(
            (binding.source_id in required or binding.adapter.kind == "ha_calendar")
            and (
                binding.adapter.kind.startswith("ha_")
                or binding.adapter.kind == "connectivity"
                and sources[binding.source_id].dependency_id in ha_dependencies
            )
            for binding in config.bindings
        )
    )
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
        requires_ha,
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
        any(b.adapter.calendar or b.adapter.kind == "manual" for b in config.bindings)
        or any(d.machine and d.machine.unknown_deadline for d in config.definitions)
        or any(s.value_origin for s in config.sources)
        or any(
            c.enabled
            and c.type_id
            in {"opening.dual_contact", "opening.single_contact", "opening_zone.facts"}
            for c in order
        ),
        {contract.contract_id: index for index, contract in enumerate(config.contracts)},
        {source.source_id: index for index, source in enumerate(config.sources)},
        {binding.binding_id: index for index, binding in enumerate(config.bindings)},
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
