"""Catalog classes as object rows (ADR 0035, #208).

A class or a new value is one class row. Templates and catalogs keep their
versions: the configuration resolves each template's value schema from the
class row (``registry.resolve_class_schemas``). Renaming or removing a value
also writes exactly the entry rows that carry it, in the same transaction.
A value that a catalog, template logic or contract names explicitly blocks
the save; the preview lists those places.
"""

from __future__ import annotations

import dataclasses
import json
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING, Any, cast
from uuid import UUID, uuid4

from pydantic import Field, ValidationError

from core_contracts import slots
from core_contracts.errors import AuthoringError
from core_contracts.model import Model, checksum
from core_contracts.object_storage import (
    ObjectChange,
    ObjectConflict,
    ObjectKey,
    ObjectKind,
    ObjectWrite,
)
from core_contracts.registry import (
    RegistryConfig,
    class_keys,
    contract_fingerprint_delta,
    lineage_types,
    registry_types,
)
from core_contracts.rules.catalog_models import CatalogClass, ClassKey, ManagedCatalog

if TYPE_CHECKING:
    from core_contracts.persistence import State
    from core_contracts.runtime import Runtime

PREVIEW_SECONDS = 900
PREVIEW_LIMIT = 64
LISTED = 100
REASON = "Klasse speichern"


class ClassRequest(Model):
    class_key: ClassKey
    row_version: int | None = Field(default=None, ge=1, strict=True)
    payload: dict[str, Any] | None = None
    delete: bool = False
    # Renamed enum values: old value -> new value; entries carrying it move along.
    value_renames: dict[ClassKey, ClassKey] = Field(default_factory=dict, max_length=64)


class ClassSave(Model):
    preview_id: UUID
    request_id: UUID


@dataclass(frozen=True)
class ClassPreview:
    expires: float
    owner: str
    request: ClassRequest | AssignmentRequest
    row_version: int | None
    entries: frozenset[tuple[str, str]]
    read_versions: dict[ObjectKey, int | None]


@dataclass(frozen=True)
class SaveClass:
    command: ClassSave
    actor: dict[str, Any]
    preview: ClassPreview | None


@dataclass(frozen=True)
class ClassPlan:
    """The configuration after the class change and everything it reaches."""

    config: RegistryConfig
    class_key: str
    target: ObjectKey
    stored: dict[str, Any] | None
    collection: str
    position: int
    old: CatalogClass | None
    new: CatalogClass | None
    catalogs: tuple[ManagedCatalog, ...]
    templates: tuple[str, ...]
    contracts: tuple[str, ...]
    cascade: dict[str, str | None]
    findings: tuple[dict[str, Any], ...]
    # Withdrawing a class from a catalog clears it from every entry carrying it.
    cascade_all: bool = False


class AssignmentRequest(Model):
    """Assign a class to a managed catalog or withdraw it; the catalog keeps its version."""

    catalog_id: str = Field(min_length=1, max_length=128)
    definition_version: int = Field(ge=1)
    class_key: ClassKey
    assigned: bool
    default: bool | int | str | None = None
    row_version: int | None = Field(default=None, ge=1, strict=True)


def _strings(node: Any) -> Iterator[str]:
    """String leaves of a template or parameter document, without schema copies."""
    if isinstance(node, dict):
        for name, item in node.items():
            # Map entries name their input value as a JSON-encoded key.
            try:
                decoded = json.loads(name)
            except ValueError:
                decoded = None
            if isinstance(decoded, str):
                yield decoded
            if name != "schema":
                yield from _strings(item)
    elif isinstance(node, list):
        for item in node:
            yield from _strings(item)
    elif isinstance(node, str):
        yield node


def plan_change(config: RegistryConfig, request: ClassRequest) -> ClassPlan:
    """Validate a class change against the configuration; no reads, no writes."""
    key = request.class_key
    classes = {item.class_key: item for item in config.catalog_classes}
    old = classes.get(key)
    if request.delete == (request.payload is not None) or request.delete and old is None:
        raise AuthoringError("object_request_invalid", object_id=key)
    new: CatalogClass | None = None
    if request.payload is not None:
        if request.payload.setdefault("class_key", key) != key:
            raise AuthoringError("object_identity_mismatch", object_id=key)
        try:
            new = CatalogClass.model_validate(request.payload)
        except ValidationError, ValueError:
            raise AuthoringError("catalog_class_invalid", object_id=key) from None
        if old is not None and new == old:
            raise AuthoringError("object_no_change", object_id=key)
    old_values = set(old.values or {}) if old is not None and old.kind == "enum" else set()
    new_values = set(new.values or {}) if new is not None and new.kind == "enum" else set()
    removed = old_values - new_values
    renames = dict(request.value_renames)
    if (
        not set(renames) <= removed
        or not set(renames.values()) <= new_values - old_values
        or len(set(renames.values())) != len(renames)
    ):
        raise AuthoringError("catalog_class_rename_invalid", object_id=key)
    cascade: dict[str, str | None] = {value: renames.get(value) for value in sorted(removed)}

    assigning = [
        catalog
        for catalog in config.catalogs
        if isinstance(catalog, ManagedCatalog)
        and (
            key in catalog.assigned_classes
            or key == "light_look"
            and catalog.catalog_id == "media.appletv_titles"
            and catalog.class_assignments
            and new is not None
        )
    ]
    templates = [
        definition
        for definition in config.definitions
        if key in class_keys(definition.model_dump(mode="json"))
    ]
    template_ids = {(item.type_id, item.type_version) for item in templates}
    contracts = [c for c in config.contracts if (c.type_id, c.type_version) in template_ids]
    findings: list[dict[str, Any]] = []
    if new is None or old is not None and new.kind != old.kind:
        code = "catalog_class_in_use"
        findings += [
            {"code": code, "kind": "catalog", "object_id": catalog.catalog_id}
            for catalog in assigning
        ]
        findings += [
            {"code": code, "kind": "template", "object_id": f"{t.type_id}@{t.type_version}"}
            for t in templates
        ]
    gone = set(removed)
    for catalog in assigning:
        for assignment in catalog.class_assignments:
            if assignment.class_key != key:
                continue
            named = {assignment.default, *assignment.title_catalog_mapping.values()}
            findings += [
                {
                    "code": "catalog_class_value_in_use",
                    "kind": "catalog",
                    "object_id": catalog.catalog_id,
                    "value": value,
                }
                for value in sorted(gone & {v for v in named if isinstance(v, str)})
            ]
    for template in templates:
        used = gone & set(_strings(template.model_dump(mode="json")))
        findings += [
            {
                "code": "catalog_class_value_in_use",
                "kind": "template",
                "object_id": f"{template.type_id}@{template.type_version}",
                "value": value,
            }
            for value in sorted(used)
        ]
    for contract in contracts:
        used = gone & set(_strings(contract.parameters))
        findings += [
            {
                "code": "catalog_class_value_in_use",
                "kind": "contract",
                "object_id": contract.contract_id,
                "value": value,
            }
            for value in sorted(used)
        ]

    rows = list(config.catalog_classes)
    position = next((i for i, item in enumerate(rows) if item.class_key == key), len(rows))
    if new is None:
        rows.pop(position)
    elif old is None:
        rows.append(new)
    else:
        rows[position] = new
    resolved = {item.class_key: item for item in rows}
    catalogs: list[Any] = list(config.catalogs)
    changed: list[ManagedCatalog] = []
    if new is not None and not findings:
        for index, catalog in enumerate(catalogs):
            if catalog in assigning:
                updated = catalog.model_copy()
                try:
                    updated.resolve_assignments(resolved)
                except ValueError:
                    raise AuthoringError("catalog_class_invalid", object_id=key) from None
                catalogs[index] = updated
                changed.append(updated)
    updated_config = config.model_copy(
        update={"catalog_classes": tuple(rows), "catalogs": tuple(catalogs)}
    )
    return ClassPlan(
        config=updated_config,
        class_key=key,
        target=ObjectKey(ObjectKind.CATALOG_CLASS, key),
        stored=new.model_dump(mode="json") if new is not None else None,
        collection="catalog_classes",
        position=position,
        old=old,
        new=new,
        catalogs=tuple(changed),
        templates=tuple(f"{t.type_id}@{t.type_version}" for t in templates),
        contracts=tuple(sorted(c.contract_id for c in contracts)),
        cascade=cascade,
        findings=tuple(findings),
    )


def plan_assignment(config: RegistryConfig, request: AssignmentRequest) -> ClassPlan:
    """A class assignment is one catalog row; withdrawing clears only entries carrying it."""
    from .managed_catalog import head_key

    key = request.class_key
    position = next(
        (
            index
            for index, item in enumerate(config.catalogs)
            if isinstance(item, ManagedCatalog)
            and (item.catalog_id, item.version) == (request.catalog_id, request.definition_version)
        ),
        None,
    )
    if position is None:
        raise AuthoringError("catalog_definition_missing", object_id=request.catalog_id)
    catalog = cast(ManagedCatalog, config.catalogs[position])
    classes = {item.class_key: item for item in config.catalog_classes}
    if key not in classes:
        raise AuthoringError("catalog_class_invalid", object_id=key)
    present = [item for item in catalog.class_assignments if item.class_key == key]
    if request.assigned == bool(present) and not (
        request.assigned and present and present[0].default != request.default
    ):
        raise AuthoringError("object_no_change", object_id=key)
    if request.assigned and request.default is not None:
        try:
            classes[key].validate_value(request.default)
        except ValueError:
            raise AuthoringError("catalog_class_invalid", object_id=key) from None
    assignments = [
        item.model_dump(mode="json") for item in catalog.class_assignments if item.class_key != key
    ]
    if request.assigned:
        kept = present[0].model_dump(mode="json") if present else {}
        row = {**kept, "class_key": key}
        row.pop("default", None)
        if request.default is not None:
            row["default"] = request.default
        assignments.append(row)
    findings: list[dict[str, Any]] = []
    templates = [
        definition
        for definition in config.definitions
        if any(
            node.get("catalog_id") == catalog.catalog_id and node.get("class_key") == key
            for node in _lookups(definition.model_dump(mode="json"))
        )
    ]
    if not request.assigned:
        findings += [
            {
                "code": "catalog_class_in_use",
                "kind": "template",
                "object_id": f"{t.type_id}@{t.type_version}",
            }
            for t in templates
        ]
        if not assignments:
            # A named-class catalog keeps at least one class.
            findings.append(
                {
                    "code": "catalog_class_required",
                    "kind": "catalog",
                    "object_id": catalog.catalog_id,
                }
            )
    try:
        updated = ManagedCatalog.model_validate(
            {**catalog.model_dump(mode="json"), "class_assignments": assignments}
        )
        updated.resolve_assignments(classes)
    except ValueError:
        raise AuthoringError("catalog_class_invalid", object_id=key) from None
    catalogs = list(config.catalogs)
    catalogs[position] = updated
    template_ids = {(t.type_id, t.type_version) for t in templates}
    return ClassPlan(
        config=config.model_copy(update={"catalogs": tuple(catalogs)}),
        class_key=key,
        target=ObjectKey(ObjectKind.CATALOG, head_key(catalog)),
        stored=updated.model_dump(mode="json"),
        collection="catalogs",
        position=position,
        old=None,
        new=None,
        catalogs=(updated,),
        templates=tuple(f"{t.type_id}@{t.type_version}" for t in templates),
        contracts=tuple(
            sorted(
                c.contract_id
                for c in config.contracts
                if (c.type_id, c.type_version) in template_ids
            )
        ),
        cascade={},
        findings=tuple(findings),
        cascade_all=not request.assigned,
    )


def _lookups(node: Any) -> Iterator[dict[str, Any]]:
    if isinstance(node, dict):
        if node.get("op") == "managed_catalog_lookup":
            yield node
        for item in node.values():
            yield from _lookups(item)
    elif isinstance(node, list):
        for item in node:
            yield from _lookups(item)


def plan_request(config: RegistryConfig, request: ClassRequest | AssignmentRequest) -> ClassPlan:
    if isinstance(request, AssignmentRequest):
        return plan_assignment(config, request)
    return plan_change(config, request.model_copy(deep=True))


def compile_findings(runtime: Runtime, plan: ClassPlan) -> list[dict[str, Any]]:
    """The templates must compile against the new class rows before anything is saved."""
    try:
        registry_types(plan.config, runtime.types)
    except (ValidationError, ValueError, TypeError) as error:
        code = error.errors()[0]["msg"] if isinstance(error, ValidationError) else str(error)
        return [
            {
                "code": "catalog_class_template_invalid",
                "kind": "template",
                "object_id": ", ".join(plan.templates),
                "detail": code[:200],
            }
        ]
    return []


async def range_findings(runtime: Runtime, plan: ClassPlan) -> list[dict[str, Any]]:
    """A narrowed integer range may not strand stored entry values."""
    from .managed_catalog import head, head_key
    from .scope_defaults import validate_scope_defaults

    for catalog in plan.catalogs:
        try:
            validate_scope_defaults(catalog, head(runtime.state, catalog).get("scope_defaults", {}))
        except ValueError:
            return [
                {
                    "code": "catalog_class_value_in_use",
                    "kind": "catalog",
                    "object_id": catalog.catalog_id,
                }
            ]

    old, new = plan.old, plan.new
    if old is None or new is None or old.kind != "integer" or new.kind != "integer":
        return []
    assert new.minimum is not None and new.maximum is not None
    assert old.minimum is not None and old.maximum is not None
    if new.minimum <= old.minimum and new.maximum >= old.maximum:
        return []
    count = await runtime.store.class_values_outside(
        [head_key(c) for c in plan.catalogs], new.class_key, new.minimum, new.maximum
    )
    return (
        [{"code": "catalog_class_value_in_use", "kind": "entries", "count": count}] if count else []
    )


async def cascade_keys(runtime: Runtime, plan: ClassPlan) -> set[tuple[str, str]]:
    from .managed_catalog import head_key

    keys = [head_key(c) for c in plan.catalogs]
    if plan.cascade_all:
        return cast(
            set[tuple[str, str]], await runtime.store.class_key_entries(keys, plan.class_key)
        )
    if not plan.cascade or plan.new is None:
        return set()
    values = [
        value
        for value, rename in plan.cascade.items()
        if plan.class_key != "light_look" or rename is not None
    ]
    if not values:
        return set()
    return cast(
        set[tuple[str, str]],
        await runtime.store.class_value_entries(keys, plan.class_key, values),
    )


class ClassPreviews:
    def __init__(self) -> None:
        self.plans: dict[UUID, ClassPreview] = {}

    async def preview(
        self,
        runtime: Runtime,
        body: ClassRequest | AssignmentRequest,
        actor: dict[str, Any],
    ) -> dict[str, Any]:
        if getattr(runtime.store, "object_storage", False) is not True:
            raise AuthoringError("object_storage_required")
        config = runtime.config
        if config is None or config.fingerprint_version != 4:
            raise AuthoringError("registry_upgrade_required")
        plan = plan_request(config, body)
        row = await runtime.store.get_object(plan.target)
        current = row.version if row is not None else None
        if body.row_version != current:
            from core_contracts.registry_objects import version_conflict

            raise version_conflict(plan.target.key, body.row_version, current)
        findings = [*plan.findings, *await range_findings(runtime, plan)]
        if not findings:
            findings += compile_findings(runtime, plan)
        entries = await cascade_keys(runtime, plan) if not findings else set()
        result: dict[str, Any] = {
            "class_key": body.class_key,
            "operation": "assign"
            if isinstance(body, AssignmentRequest) and body.assigned
            else "withdraw"
            if isinstance(body, AssignmentRequest)
            else "delete"
            if plan.new is None
            else "create"
            if plan.old is None
            else "update",
            "row_version": current,
            "catalogs": [c.catalog_id for c in plan.catalogs],
            "templates": list(plan.templates),
            "contracts": list(plan.contracts[:LISTED]),
            "contract_count": len(plan.contracts),
            "entries": len(entries),
            "renamed_values": {k: v for k, v in plan.cascade.items() if v is not None},
            "removed_values": sorted(k for k, v in plan.cascade.items() if v is None),
            "findings": findings,
            "can_save": not findings,
        }
        if findings:
            return result
        now = runtime.clock.monotonic()
        self.plans = {k: v for k, v in self.plans.items() if v.expires > now}
        if len(self.plans) >= PREVIEW_LIMIT:
            raise AuthoringError("object_preview_limit")
        preview_id = uuid4()
        from .managed_catalog import head_key

        targets = {
            ObjectKey(ObjectKind.CATALOG_ENTRY, identity, scope) for scope, identity in entries
        }
        targets.update(
            ObjectKey(ObjectKind.CATALOG, head_key(catalog)) for catalog in plan.catalogs
        )
        if isinstance(body, AssignmentRequest):
            targets.add(ObjectKey(ObjectKind.CATALOG_CLASS, body.class_key))
        targets.discard(plan.target)
        rows = await runtime.store.object_rows(list(targets)) if targets else {}
        versions = {target: rows[target].version if target in rows else None for target in targets}
        self.plans[preview_id] = ClassPreview(
            now + PREVIEW_SECONDS,
            checksum(actor),
            body.model_copy(deep=True),
            current,
            frozenset(entries),
            versions,
        )
        return {**result, "preview_id": str(preview_id)}


def _readers(plan: Any, contracts: set[str]) -> set[str]:
    """Contracts whose fingerprint follows the changed schema: users and their readers."""
    pending, found = list(contracts), set()
    while pending:
        key = pending.pop()
        if key in found:
            continue
        found.add(key)
        pending += plan.contract_dependents.get(key, ())
    return found


async def save(
    runtime: Runtime,
    state: State,
    operation: str,
    payload: SaveClass,
    now: datetime,
    config: RegistryConfig | None,
) -> dict[str, Any]:
    """Class row, cascaded entry rows, head states, projection and values in one commit."""
    from core_contracts.registry_objects import ContractView, reevaluate, version_conflict
    from core_contracts.rules.catalog_models import EntryChange

    from .catalog_rows import RowsRequest, _discard, compute, gather, stage_rows
    from .managed_catalog import affected_contracts, definition_digest, head, head_key, invalidate

    if getattr(runtime.store, "object_storage", False) is not True:
        raise AuthoringError("object_storage_required")
    owner = checksum(payload.actor)
    preview = payload.preview
    request_id = str(payload.command.request_id)
    digest = checksum(["catalog_class", str(payload.command.preview_id), owner])
    receipt_key = "class-save:" + request_id
    if previous := await runtime.store.get("activation_receipt", receipt_key):
        if previous["request_digest"] != digest:
            raise AuthoringError("request_identity_conflict")
        return cast(dict[str, Any], previous["result"])
    if (
        preview is None
        or preview.expires <= runtime.clock.monotonic()
        or preview.owner != owner
        or config is None
    ):
        raise AuthoringError("object_preview_conflict")
    request = preview.request
    key = request.class_key
    target = (
        ObjectKey(ObjectKind.CATALOG, checksum([request.catalog_id, request.definition_version]))
        if isinstance(request, AssignmentRequest)
        else ObjectKey(ObjectKind.CATALOG_CLASS, key)
    )
    row = await runtime.store.get_object(target)
    current_version = row.version if row is not None else None
    if current_version != preview.row_version:
        raise version_conflict(target.key, preview.row_version, current_version)
    # A usage that appeared in the current revision since the preview can block.
    plan = plan_request(config, request)
    findings = [*plan.findings, *await range_findings(runtime, plan)]
    if not findings:
        findings += compile_findings(runtime, plan)
    if findings:
        raise AuthoringError(findings[0]["code"], object_id=key, findings=findings)
    stored = plan.stored
    changes = [ObjectChange(plan.target, preview.row_version, stored, delete=stored is None)]
    try:
        # Each catalog that assigns the class records the new definition digest.
        states: dict[str, dict[str, Any]] = {}
        for catalog in plan.catalogs:
            current = state.tables["catalog_head"].get(head_key(catalog))
            if current is None:
                continue
            digest_now = definition_digest(catalog)
            if current["definition_digest"] != digest_now:
                updated = {**current, "definition_digest": digest_now}
                state.tables["catalog_head"][head_key(catalog)] = updated
                states[head_key(catalog)] = {k: v for k, v in updated.items() if k != "entries"}
        plans = []
        found = await cascade_keys(runtime, plan)
        if found != preview.entries:
            raise AuthoringError("catalog_preview_stale", object_id=key)
        for catalog in plan.catalogs:
            ck = head_key(catalog)
            entries = head(state, catalog)["entries"]
            rows = []
            for catalog_key, identity in sorted(found):
                row = entries.get(identity) if catalog_key == ck else None
                # Tombstones are rewritten too: startup validates every stored value.
                if row is None:
                    continue
                values = dict(row.get("class_values", {}))
                old_value = values.get(key)
                if plan.cascade_all and key in values:
                    values.pop(key)
                elif old_value not in plan.cascade:
                    continue
                elif plan.cascade[old_value] is None:
                    values.pop(key)
                else:
                    values[key] = plan.cascade[old_value]
                change = {f: row[f] for f in EntryChange.model_fields if f in row}
                rows.append(EntryChange.model_validate({**change, "class_values": values}))
            if not rows:
                continue
            rows_request = RowsRequest.model_construct(
                catalog_id=catalog.catalog_id,
                definition_version=catalog.version,
                reason=REASON,
                changes=tuple(rows),
                row_versions={},
            )
            context = await gather(runtime, ck, rows_request)
            computed = compute(state, catalog, rows_request, context, limit=len(rows) + 1000)
            expected = {
                k: preview.read_versions.get(
                    ObjectKey(ObjectKind.CATALOG_ENTRY, k, ck), context.versions.get(k)
                )
                for k in computed.rows
            }
            plans.append((catalog, computed, expected))
        entry_changes, entry_states, effects = stage_rows(
            state, plans, request_id=request_id, actor=payload.actor, now=now, reason=REASON
        )
        changes += entry_changes
        states.update(dict(entry_states))

        state.project_registry(
            plan.config,
            collection=plan.collection,
            position=plan.position,
            payload=stored,
            delete=stored is None,
        )
        before = runtime._structure(config)
        after = dataclasses.replace(before, config=plan.config)
        evaluation = runtime._evaluation_plan(runtime.state, config)
        types = registry_types(plan.config, runtime.types)
        readers = _readers(after, set(plan.contracts))
        fingerprints = dict(evaluation.fingerprints)
        refresh = dict(evaluation.refresh_fingerprints)
        if readers:
            delta = contract_fingerprint_delta(
                after.selected(readers),
                contracts=ContractView(after),
                sources=after.sources,
                types=types,
                fingerprint_version=plan.config.fingerprint_version,
                current_refresh=refresh,
                lineage=lineage_types(plan.config, runtime.types),
            )
            fingerprints.update(delta.context)
            refresh.update(delta.refresh)
        projection = runtime.registry_projection(plan.config, after, types, fingerprints, refresh)
        latches = runtime.latches
        selected: set[str] = set()
        for effect in effects:
            selected |= affected_contracts(state, effect)
            latches = invalidate(state, effect, latches)
        affected = (readers | selected) & after.contract_rank.keys()
        reevaluate(
            runtime,
            state,
            before,
            projection,
            evaluation,
            affected,
            set(),
            initial_latches=latches,
        )
        result = {
            "class_key": key,
            "row_version": state.active_revision,
            "changed_entries": len(entry_changes),
            "affected_contracts": len(affected),
            "publication_seq": state.publication_seq,
        }
        state.tables["activation_receipt"][receipt_key] = {
            "request_digest": digest,
            "result": result,
        }
        await runtime._commit(
            state,
            publication=True,
            object_versions=preview.read_versions,
            object_write=ObjectWrite(
                tuple(changes), payload.actor, now, catalog_states=tuple(states.items())
            ),
            registry_projection=projection,
        )
    except ObjectConflict as error:
        _discard(runtime, state)
        raise version_conflict(
            error.target.key, error.expected_version, error.actual_version
        ) from error
    except BaseException:
        _discard(runtime, state)
        raise
    runtime.revision_changed.set()
    runtime.mqtt_revision_changed.set()
    return result


slots.OPERATIONS["catalog_class_save"] = slots.Operation(save, state="catalog", early=False)
