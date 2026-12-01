"""Preview and save one source, binding or dependency row (ADR 0035).

Validation covers the touched sources (the edited source, the source of an
edited binding or the users of an edited dependency), their monitored
closure, readers and uniqueness neighbours found by indexed row lookups.
Saving derives the source-side plan delta, recomputes fingerprints only for
affected sources and contracts and reevaluates exactly those.
"""

from __future__ import annotations

import copy
from collections import Counter
from collections.abc import Mapping
from datetime import datetime
from typing import TYPE_CHECKING, Any, cast

from pydantic import ValidationError

from .errors import AuthoringError, RegistryValidationError
from .numeric_equivalence import preserve_numbers
from .object_storage import ObjectChange, ObjectKey, ObjectKind
from .registry import (
    Binding,
    Dependency,
    RegistryConfig,
    Source,
    contract_fingerprint_delta,
    legacy_context_compatibility,
    lineage_types,
    observation_fingerprints,
    safe_document,
)
from .registry_objects import (
    ContractView,
    ObjectPreview,
    ObjectRequest,
    SaveObject,
    _relative,
    _subset_document,
    _targets,
    contract_neighbourhood,
    publish,
    version_conflict,
)
from .revision_plan import (
    RevisionPlan,
    SourceSideChange,
    StructureConflict,
    _closure,
    source_side_change,
)

if TYPE_CHECKING:
    from .persistence import State
    from .registry_objects import ObjectPreviews
    from .runtime import EvaluationPlan, Runtime

MODELS: dict[ObjectKind, tuple[type[Any], str, str]] = {
    ObjectKind.SOURCE: (Source, "source_id", "sources"),
    ObjectKind.BINDING: (Binding, "binding_id", "bindings"),
    ObjectKind.DEPENDENCY: (Dependency, "dependency_id", "dependencies"),
}


def _current(plan: RevisionPlan, kind: ObjectKind, key: str) -> Any:
    return getattr(plan, MODELS[kind][2]).get(key)


def side_change(
    plan: RevisionPlan, kind: ObjectKind, key: str, old: Any, new: Any
) -> SourceSideChange:
    return source_side_change(plan, **{MODELS[kind][2]: {key: (old, new)}})


def _readers(
    before: RevisionPlan, after: RevisionPlan, touched: set[str]
) -> tuple[set[str], set[str]]:
    contracts: set[str] = set()
    sources: set[str] = set(touched)
    for plan in (before, after):
        for key in touched:
            for reader in plan.dependents.get(key, ()):
                (contracts if reader in plan.contract_rank else sources).add(reader)
            contracts |= plan.contract_dependents.get(key, set())
    return contracts & after.contract_rank.keys(), sources & after.sources.keys()


async def _neighbours(
    runtime: Runtime, kind: ObjectKind, new: Any, after: RevisionPlan, touched: set[str]
) -> set[str]:
    """Sources whose rows may collide with the edit under a uniqueness rule.

    Indexed row lookups (or plan indexes) find rows that share a physical key,
    a sensor profile, an adapter address or the connectivity/scheduler address.
    """
    store = runtime.store
    found: set[str] = set()
    connectivity = kind == ObjectKind.DEPENDENCY or any(
        binding.adapter.kind == "connectivity"
        for source in touched
        for binding in after.source_bindings.get(source, ())
    )
    if new is not None and kind == ObjectKind.SOURCE:
        found |= await store.object_matches(
            ObjectKind.SOURCE, ("physical_source_key",), [new.physical_source_key]
        )
        if new.sensor_profile is not None:
            found |= await store.object_matches(
                ObjectKind.SOURCE, ("sensor_profile", "id"), [new.sensor_profile.id]
            )
    if new is not None and kind == ObjectKind.BINDING:
        adapter = new.adapter
        keys: set[str] = set()
        if adapter.ha_entity_id:
            keys |= await store.object_matches(
                ObjectKind.BINDING, ("adapter", "ha_entity_id"), [adapter.ha_entity_id]
            )
        if adapter.mqtt_topic:
            keys |= await store.object_matches(
                ObjectKind.BINDING, ("adapter", "mqtt_topic"), [adapter.mqtt_topic]
            )
        if adapter.kind == "scheduler":
            keys |= await store.object_matches(
                ObjectKind.BINDING, ("adapter", "kind"), ["scheduler"]
            )
        found |= {after.bindings[key].source_id for key in keys if key in after.bindings}
        target = after.sources.get(new.source_id)
        if target is not None:
            # duplicate_evidence: another bound source with the same physical key.
            found |= await store.object_matches(
                ObjectKind.SOURCE, ("physical_source_key",), [target.physical_source_key]
            )
        connectivity = connectivity or adapter.kind == "connectivity"
    if connectivity:
        found |= {
            item.source_id
            for item in after.synthesized.values()
            if item.adapter.kind == "connectivity"
        }
    return found


async def _surroundings(
    runtime: Runtime,
    before: RevisionPlan,
    after: RevisionPlan,
    kind: ObjectKind,
    key: str,
    old: Any,
    new: Any,
    touched: set[str],
) -> tuple[set[str], set[str], set[str], frozenset[str]]:
    """Readers, neighbours and monitoring dependencies; their identity is a precondition."""
    contracts, sources = _readers(before, after, touched)
    sources |= await _neighbours(runtime, kind, new, after, touched)
    dependencies = {
        dependency
        for plan in (before, after)
        for source in touched
        for dependency in plan.monitor_dependencies.get(source, ())
    }
    if kind == ObjectKind.DEPENDENCY:
        dependencies.add(key)
        sources |= {item.source_id for item in (old, new) if item is not None and item.source_id}
    sources &= after.sources.keys()
    dependencies &= after.dependencies.keys() | ({key} if new is not None else set())
    bindings = {
        binding.binding_id
        for source in touched
        for binding in after.source_bindings.get(source, ())
    }
    tokens = frozenset(
        {"contract:" + item for item in contracts}
        | {"source:" + item for item in sources}
        | {"binding:" + item for item in bindings}
        | {"dependency:" + item for item in dependencies}
    )
    return contracts, sources, dependencies, tokens


async def _immutable_source(runtime: Runtime, key: str, old: Any, new: Any) -> None:
    """Adopted sources keep type and unit; their value list may only grow.

    Compares with the active row (every save passes this rule, so it holds by
    induction) and, for a re-created identity, with its recorded history.
    """
    from .validation import ValidationIssue

    inferred = {"boolean": "bool", "numeric": "number", "text": "text"}

    def signature(row: Mapping[str, Any]) -> tuple[Any, Any, Any, set[Any]]:
        schema = row.get("value_schema") or {}
        return (
            row.get("source_type"),
            schema.get("type") or inferred.get(row.get("source_type", "")),
            schema.get("unit"),
            set(schema.get("value_catalog") or ()),
        )

    current = new.model_dump(mode="json")
    previous = (
        [old.model_dump(mode="json")]
        if old is not None
        else [
            {k: v for k, v in item.items() if k != "_registry_revision"}
            for item in await runtime.store.source_history(key, include_revision=True)
        ]
    )
    mine = signature(current)
    for row in previous:
        theirs = signature(row)
        if mine[:3] != theirs[:3]:
            code = "immutable_source_type"
        elif not theirs[3] <= mine[3]:
            code = "immutable_source_catalog"
        else:
            continue
        raise RegistryValidationError(
            [ValidationIssue(code=code, path="/value_schema", object_id=key, message=code)]
        )


async def preview_source_side(
    previews: ObjectPreviews,
    runtime: Runtime,
    target: ObjectKey,
    body: ObjectRequest,
    actor: dict[str, Any],
) -> dict[str, Any]:
    kind, key = target.kind, target.key
    model, identity, collection = MODELS[kind]
    config = runtime.config
    if config is None or config.fingerprint_version != 4:
        raise AuthoringError("registry_upgrade_required")
    before: RevisionPlan = runtime._structure(config)
    row = await runtime.store.get_object(target)
    if body.row_version != (row.version if row is not None else None):
        raise version_conflict(key, body.row_version, row.version if row else None)
    if body.delete == (body.payload is not None) or body.delete and row is None:
        raise AuthoringError("object_request_invalid")
    old = _current(before, kind, key)
    if (old is None) != (row is None):
        raise AuthoringError("object_projection_stale", object_id=key)
    payload: dict[str, Any] | None = None
    new: Any = None
    if body.payload is not None:
        payload = copy.deepcopy(body.payload)
        if payload.setdefault(identity, key) != key:
            raise AuthoringError("object_identity_mismatch", object_id=key)
        try:
            safe_document(payload)
        except ValueError, TypeError, AttributeError:
            raise AuthoringError("unsafe_document") from None
        if row is not None:
            payload = preserve_numbers(payload, row.payload)
            if payload == row.payload:
                raise AuthoringError("object_no_change", object_id=key)
        try:
            new = _parse_row(runtime, kind, payload)
        except ValidationError:
            _report_schema(runtime, collection, payload, key)
        except ValueError as error:
            # Freshness selection codes, e.g. freshness_template_missing.
            raise AuthoringError(
                str(error) if str(error).isidentifier() else "object_row_invalid",
                object_id=key,
            ) from None
    counters: Counter[str] = Counter()
    try:
        change = side_change(before, kind, key, old, new)
    except StructureConflict as error:
        raise AuthoringError(error.code, object_id=error.object_id) from None
    after = change.plan
    contracts, sources, dependencies, tokens = await _surroundings(
        runtime, before, after, kind, key, old, new, change.touched
    )
    area = contract_neighbourhood(after, "", None, extra_contracts=contracts, extra_sources=sources)
    area.dependencies |= dependencies
    targets = [
        item for item in _targets(area, after, "") if not (item.kind == kind and item.key == key)
    ]
    rows = await runtime.store.object_rows(targets) if targets else {}
    counters["validated_objects"] = area.size()
    counters["read_rows"] = len(rows) + 1
    active = runtime.state.peek("registry_revision", str(runtime.state.active_revision))
    assert active is not None
    subset = _subset_document(active["config"], rows, after.catalog_positions, "", None)
    subset[collection] = [row for row in subset[collection] if row[identity] != key]
    if payload is not None:
        subset[collection].insert(0, payload)
    from .validation import validate_document

    try:
        checked = validate_document(subset, runtime.types)
    except RegistryValidationError as error:
        raise RegistryValidationError(_relative(error.issues, key)) from None
    if payload is not None:
        new = getattr(checked, collection)[0]
        if kind == ObjectKind.SOURCE:
            await _immutable_source(runtime, key, old, new)
        _immutable_profile_and_catalog(runtime, before, kind, old, new)
        await _stored_profile(runtime, kind, new)
        change = side_change(before, kind, key, old, new)
    counters.update(change.counters)
    stored = new.model_dump(mode="json") if new is not None else None
    if stored is not None and kind == ObjectKind.SOURCE and new.value_schema is None:
        stored.pop("value_schema", None)
    affected = after.affected(change.touched)
    preview_id = previews.remember(
        actor,
        ObjectChange(target, row.version if row else None, stored, delete=new is None),
        {item: rows[item].version for item in rows},
        old,
        new,
        counters,
        runtime.clock.monotonic(),
        tokens,
    )
    before_row = row.payload if row is not None else {}
    after_row = stored or {}
    return {
        "preview_id": str(preview_id),
        "object_id": key,
        "operation": "delete" if new is None else "create" if old is None else "update",
        "row_version": row.version if row else None,
        "changed_fields": sorted(
            name
            for name in before_row.keys() | after_row.keys()
            if before_row.get(name) != after_row.get(name)
        ),
        "affected_contracts": sorted(affected & after.contract_rank.keys())[:100],
        "affected_count": len(affected & after.contract_rank.keys()),
        "affected_sources": sorted(affected & after.sources.keys())[:100],
        "findings": [],
    }


def _parse_row(runtime: Runtime, kind: ObjectKind, payload: dict[str, Any]) -> Any:
    """One row as its model; schema 4/5 sources resolve their freshness selection first."""
    if kind != ObjectKind.SOURCE:
        return MODELS[kind][0].model_validate(payload)
    active = runtime.state.peek("registry_revision", str(runtime.state.active_revision))
    assert active is not None
    config = active["config"]
    # The schema's own before-validator, applied to this single row.
    resolved = cast(Any, RegistryConfig).resolve_freshness(
        {
            "config_schema_version": config["config_schema_version"],
            "fingerprint_version": config.get("fingerprint_version", 1),
            "freshness_templates": config.get("freshness_templates", []),
            "sources": [payload],
        }
    )
    return Source.model_validate(resolved["sources"][0])


def _report_schema(runtime: Runtime, collection: str, payload: dict[str, Any], key: str) -> None:
    """Field-level codes for an invalid row, without reading any neighbour."""
    from .validation import ValidationIssue, validate_document

    active = runtime.state.peek("registry_revision", str(runtime.state.active_revision))
    assert active is not None
    document = {
        name: value
        for name, value in active["config"].items()
        if not isinstance(value, list) or name in {"sensor_kinds", "freshness_templates"}
    }
    for name in ("dependencies", "sources", "bindings", "contracts", "catalogs"):
        document[name] = []
    document[collection] = [payload]
    try:
        validate_document(document, runtime.types)
    except RegistryValidationError as error:
        # Only field findings: rules about absent neighbours do not apply here.
        schema = [issue for issue in error.issues if issue.code.startswith("schema.")]
        if schema:
            raise RegistryValidationError(_relative(schema, key)) from None
    raise RegistryValidationError(
        [ValidationIssue(code="schema.invalid", path="/", object_id=key, message="invalid")]
    )


def _immutable_profile_and_catalog(
    runtime: Runtime, plan: RevisionPlan, kind: ObjectKind, old: Any, new: Any
) -> None:
    if kind != ObjectKind.BINDING or new is None or new.transform is None:
        return
    position = plan.catalog_positions.get(new.transform.catalog_id or "")
    catalog = plan.config.catalogs[position] if position is not None else None
    if (
        catalog is not None
        and catalog.lifecycle == "retired"
        and (old is None or old.source_id != new.source_id or old.transform != new.transform)
    ):
        raise AuthoringError("version_retired", object_id=new.binding_id)


async def _stored_profile(runtime: Runtime, kind: ObjectKind, new: Any) -> None:
    from .model import semantic_fingerprint

    if kind != ObjectKind.SOURCE or new is None or new.sensor_profile is None:
        return
    profile = new.sensor_profile
    previous = await runtime.store.sensor_profile(profile.id, profile.version)
    if previous and semantic_fingerprint(previous) != semantic_fingerprint(
        preserve_numbers(profile.model_dump(mode="json"), previous)
    ):
        raise AuthoringError("immutable_definition_version", object_id=new.source_id)


def _mini(plan: RevisionPlan, sources: set[str]) -> RegistryConfig:
    """The sources' fingerprint inputs: monitored closure, bindings, dependencies, catalogs."""
    pending, found = list(sources), set()
    while pending:
        key = pending.pop()
        if key in found or key not in plan.sources:
            continue
        found.add(key)
        source = plan.sources[key]
        dependency = plan.dependencies.get(source.dependency_id)
        reference = source.sensor_profile.stuck.reference if source.sensor_profile else None
        pending += [
            ref
            for ref in (
                source.freshness.liveness_source,
                dependency.source_id if dependency else None,
                reference.ref if reference else None,
            )
            if ref
        ]
    bindings = [b for key in found for b in plan.source_bindings.get(key, ())]
    catalogs = {b.transform.catalog_id for b in bindings if b.transform and b.transform.catalog_id}
    return plan.config.model_copy(
        update={
            "sources": tuple(plan.sources[key] for key in sorted(found)),
            "bindings": tuple(bindings),
            "dependencies": tuple(
                plan.dependencies[d]
                for d in sorted({plan.sources[key].dependency_id for key in found})
            ),
            "contracts": (),
            "definitions": (),
            "catalogs": tuple(
                plan.config.catalogs[plan.catalog_positions[c]]
                for c in sorted(catalogs)
                if c in plan.catalog_positions
            ),
            "context_producers": (),
            "notifications": None,
        }
    )


async def save_source_side(
    runtime: Runtime,
    state: State,
    payload: SaveObject,
    preview: ObjectPreview,
    now: datetime,
    config: RegistryConfig,
    receipt_key: str,
    digest: str,
) -> dict[str, Any]:
    from .reconfiguration import same_ha_subscription
    from .runtime import EvaluationPlan, RegistryProjection

    kind, key = payload.target.kind, payload.target.key
    before: RevisionPlan = runtime._structure(config)
    if _current(before, kind, key) != preview.old:
        row = await runtime.store.get_object(payload.target)
        raise version_conflict(
            key, preview.change.expected_version, row.version if row is not None else None
        )
    try:
        change = side_change(before, kind, key, preview.old, preview.new)
    except StructureConflict as error:
        raise AuthoringError(error.code, object_id=error.object_id) from None
    after = change.plan
    _, _, _, tokens = await _surroundings(
        runtime, before, after, kind, key, preview.old, preview.new, change.touched
    )
    if tokens != preview.readers:
        # A reader, binding, monitor or uniqueness neighbour appeared or left after
        # the preview validated against it.
        raise AuthoringError("object_readers_changed", object_id=key)
    evaluation = runtime._evaluation_plan(runtime.state, config)
    affected = after.affected(change.touched)
    affected_sources = (affected & after.sources.keys()) | change.touched
    lineage = legacy_context_compatibility(
        _mini(after, affected_sources & after.sources.keys()), evaluation.types
    )
    source_fps = {k: lineage[k] for k in affected_sources if k in lineage}
    removed = {k for k in change.touched if k not in after.sources}
    refresh = {
        k: v
        for k, v in {**evaluation.refresh_fingerprints, **source_fps}.items()
        if k not in removed
    }
    fingerprints = {
        k: v for k, v in {**evaluation.fingerprints, **source_fps}.items() if k not in removed
    }
    # Lineage fingerprints follow every contract reader, enabled or not.
    readers: set[str] = set().union(
        *(after.contract_dependents.get(s, set()) for s in affected_sources),
        *(
            _closure(c, after.contract_dependents)
            for s in affected_sources
            for c in after.contract_dependents.get(s, set())
        ),
    )
    if readers:
        delta = contract_fingerprint_delta(
            after.selected(readers),
            contracts=ContractView(after),
            sources=after.sources,
            types=evaluation.types,
            fingerprint_version=config.fingerprint_version,
            current_refresh=refresh,
            lineage=lineage_types(change.config, runtime.types),
        )
        fingerprints.update(delta.context)
        refresh.update(delta.refresh)
    next_evaluation = EvaluationPlan(fingerprints, evaluation.types, after.order, refresh)
    collection = MODELS[kind][2]
    positions = getattr(
        before,
        {
            "sources": "source_positions",
            "bindings": "binding_positions",
            "dependencies": "dependency_positions",
        }[collection],
    )
    position = (
        positions[key] if preview.old is not None else len(getattr(before.config, collection))
    )
    state.project_registry(
        change.config,
        collection=collection,
        position=position,
        payload=preview.change.payload,
        delete=preview.new is None,
    )
    projection = RegistryProjection(change.config, after, next_evaluation, reuse_deadlines=True)

    def reevaluation() -> None:
        _forget_observations(state, before, after, change.touched)
        _reevaluate_sources(
            runtime, state, before, projection, evaluation, affected, affected_sources
        )

    result = await publish(
        runtime,
        state,
        key=key,
        receipt_key=receipt_key,
        digest=digest,
        preview=preview,
        actor=payload.actor,
        now=now,
        projection=projection,
        reevaluation=reevaluation,
        affected_count=len(affected & after.contract_rank.keys()),
    )
    if not same_ha_subscription(config, change.config):
        runtime.first_snapshot = False
    return result


def _forget_observations(
    state: State, before: RevisionPlan, after: RevisionPlan, touched: set[str]
) -> None:
    """Drop current observations whose observation identity changed (as activation does)."""
    old = observation_fingerprints(_mini(before, touched & before.sources.keys()))
    new = observation_fingerprints(_mini(after, touched & after.sources.keys()))
    for key in touched:
        if old.get(key) == new.get(key):
            continue
        for plan in (before, after):
            for binding in plan.source_bindings.get(key, ()):
                state.tables["source_observation_current"].pop(binding.binding_id, None)


def _reevaluate_sources(
    runtime: Runtime,
    state: State,
    before: RevisionPlan,
    projection: Any,
    old_evaluation: EvaluationPlan,
    affected: set[str],
    affected_sources: set[str],
) -> None:
    from .registry_objects import reevaluate

    after: RevisionPlan = projection.structure
    new_evaluation: EvaluationPlan = projection.evaluation
    for key in affected_sources:
        if f"sensor:{key}" not in after.profiled_sources:
            state.tables["service_state"].pop(f"sensor:{key}", None)
    incompatible = {
        key
        for key in affected_sources
        if old_evaluation.fingerprints.get(key) != new_evaluation.fingerprints.get(key)
    }
    runtime.deadline_hints.update(("source", key) for key in affected_sources)
    reevaluate(
        runtime,
        state,
        before,
        projection,
        old_evaluation,
        affected & after.contract_rank.keys(),
        set(),
        changed_sources=affected_sources & after.sources.keys(),
        incompatible_keys=incompatible,
    )
