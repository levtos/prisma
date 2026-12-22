"""Preview and save complete registry objects row by row (ADR 0035).

The preview validates only the edited object and its neighbourhood: its upstream
closure, its direct readers and their upstream closures. Global rules use the
maintained indexes of ``RevisionPlan``. Saving re-derives the structure delta
against the current plan (bounded by the same neighbourhood), checks the read
row versions in the writer transaction and re-evaluates only affected contracts.
"""

from __future__ import annotations

import copy
import re
from collections import Counter
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from datetime import datetime
from typing import TYPE_CHECKING, Any, cast
from uuid import UUID, uuid4

from pydantic import Field

from . import slots
from .editorial import EditorialWrite, put_current_contract
from .errors import AuthoringError, RegistryValidationError
from .ha_projection import retains_legacy_projection
from .model import Model, checksum
from .numeric_equivalence import preserve_numbers
from .object_storage import (
    ObjectChange,
    ObjectConflict,
    ObjectKey,
    ObjectKind,
    ObjectRow,
    ObjectWrite,
)
from .registry import (
    Contract,
    RegistryConfig,
    contract_fingerprint_delta,
    lineage_types,
    safe_document,
    template_classes,
)
from .revision_plan import ContractChange, RevisionPlan, StructureConflict, contract_change

if TYPE_CHECKING:
    from .persistence import State
    from .runtime import EvaluationPlan, Runtime

SOURCE_SIDE = frozenset({ObjectKind.SOURCE, ObjectKind.BINDING, ObjectKind.DEPENDENCY})
PREVIEW_LIMIT = 64
PREVIEW_SECONDS = 900
LISTED_CONTRACTS = 100


class ObjectRequest(Model):
    row_version: int | None = Field(default=None, ge=1, strict=True)
    payload: dict[str, Any] | None = None
    delete: bool = False
    editorial: EditorialWrite | None = None


class ObjectSave(Model):
    preview_id: UUID
    request_id: UUID


@dataclass(frozen=True)
class ObjectPreview:
    expires: float
    owner: str
    change: ObjectChange
    read_versions: dict[ObjectKey, int | None]
    old: Any
    new: Any
    readers: frozenset[str] = frozenset()
    editorial: EditorialWrite | None = None


@dataclass
class Neighbourhood:
    contracts: set[str] = field(default_factory=set)
    sources: set[str] = field(default_factory=set)
    bindings: set[str] = field(default_factory=set)
    dependencies: set[str] = field(default_factory=set)
    definitions: set[tuple[str, int]] = field(default_factory=set)
    catalogs: set[str] = field(default_factory=set)

    def size(self) -> int:
        return sum(
            len(items)
            for items in (
                self.contracts,
                self.sources,
                self.bindings,
                self.dependencies,
                self.definitions,
                self.catalogs,
            )
        )


def version_conflict(key: str, expected: int | None, actual: int | None) -> AuthoringError:
    return AuthoringError(
        "object_version_conflict", object_id=key, expected_version=expected, current_version=actual
    )


def _refs(contract: Contract) -> list[str]:
    refs = [item.ref for item in contract.inputs]
    if contract.refresh_plan:
        refs.append(contract.refresh_plan.trigger_ref)
        if contract.refresh_plan.stop_when:
            refs.append(contract.refresh_plan.stop_when.reference())
    return refs


def contract_neighbourhood(
    plan: RevisionPlan,
    key: str,
    new: Contract | None,
    *,
    extra_contracts: set[str] | frozenset[str] = frozenset(),
    extra_sources: set[str] | frozenset[str] = frozenset(),
) -> Neighbourhood:
    """Objects whose rules the edit can change, plus everything they reference."""
    from .declarative import all_rules
    from .declarative_models import ManagedCatalogRule
    from .registry import resolve_indexed_ref
    from .revision_plan import _Keys

    result = Neighbourhood()
    identities = _Keys(plan.contract_rank, {key} if new is not None else ())

    def contract(identity: str) -> Contract:
        if identity == key and new is not None:
            return new
        return plan.order[plan.contract_rank[identity]]

    def resolve(ref: str) -> tuple[str, str | None] | None:
        # Fresh resolution: a cached entry may predate a longer contract prefix.
        try:
            return resolve_indexed_ref(ref, source_ids=plan.sources, contract_ids=identities)
        except ValueError:
            return None  # reported by the subset validation

    def visit(identity: str) -> None:
        if identity in result.contracts:
            return
        result.contracts.add(identity)
        item = contract(identity)
        result.definitions.add((item.type_id, item.type_version))
        position = plan.definition_positions.get((item.type_id, item.type_version))
        if position is not None:
            # Managed catalog lookups in templates validate against their catalog.
            result.catalogs.update(
                rule.catalog_id
                for rule in all_rules(plan.config.definitions[position])
                if isinstance(rule, ManagedCatalogRule)
            )
        for ref in _refs(item):
            target = resolve(ref)
            if target is None:
                continue
            if target[1] is None:
                add_source(target[0])
            elif target[0] in plan.contract_rank or target[0] == key:
                visit(target[0])
        if item.refresh_plan:
            for target_source in item.refresh_plan.targets:
                if target_source in plan.sources:
                    add_source(target_source)

    def add_source(identity: str) -> None:
        pending = [identity]
        while pending:
            source_id = pending.pop()
            if source_id in result.sources or source_id not in plan.sources:
                continue
            result.sources.add(source_id)
            source = plan.sources[source_id]
            dependency = plan.dependencies.get(source.dependency_id)
            result.dependencies.add(source.dependency_id)
            for binding in plan.source_bindings.get(source_id, ()):
                result.bindings.add(binding.binding_id)
                if binding.transform is not None and binding.transform.catalog_id:
                    result.catalogs.add(binding.transform.catalog_id)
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

    if new is not None:
        visit(key)
    if key in plan.contract_rank:
        for reader in readers_of(plan, key):
            visit(reader)
    for identity in extra_contracts:
        visit(identity)
    for identity in extra_sources:
        add_source(identity)
    result.definitions &= plan.definition_positions.keys()
    result.catalogs &= plan.catalog_positions.keys()
    return result


def _subset_document(
    active: Mapping[str, Any],
    rows: Mapping[ObjectKey, ObjectRow],
    positions: Mapping[str, int],
    key: str,
    payload: dict[str, Any] | None,
) -> dict[str, Any]:
    collections = {
        "contracts": ObjectKind.CONTRACT,
        "sources": ObjectKind.SOURCE,
        "bindings": ObjectKind.BINDING,
        "dependencies": ObjectKind.DEPENDENCY,
        "definitions": ObjectKind.DEFINITION,
        "catalogs": ObjectKind.CATALOG,
    }
    document: dict[str, Any] = {
        name: value
        for name, value in active.items()
        if name not in collections and name != "catalog_classes"
    }
    for name, kind in collections.items():
        document[name] = [row.payload for target, row in rows.items() if target.kind == kind]
    # Map entries live in their own rows; validation needs the active catalog document.
    document["catalogs"] = [
        active["catalogs"][positions[row["catalog_id"]]] if row.get("kind") == "map" else row
        for row in document["catalogs"]
    ]
    if payload is not None:
        document["contracts"] = [payload] + [
            row for row in document["contracts"] if row["contract_id"] != key
        ]
    if any(row.get("kind") == "managed" for row in document["catalogs"]):
        document["catalog_classes"] = active.get("catalog_classes", [])
    if not document["definitions"]:
        document.pop("definitions")
    return document


def _targets(area: Neighbourhood, plan: RevisionPlan, key: str) -> list[ObjectKey]:
    targets = [ObjectKey(ObjectKind.CONTRACT, item) for item in area.contracts if item != key]
    targets += [ObjectKey(ObjectKind.SOURCE, item) for item in area.sources]
    targets += [ObjectKey(ObjectKind.BINDING, item) for item in area.bindings]
    targets += [ObjectKey(ObjectKind.DEPENDENCY, item) for item in area.dependencies]
    targets += [
        ObjectKey(ObjectKind.DEFINITION, checksum([item[0], item[1]])) for item in area.definitions
    ]
    catalogs = plan.config.catalogs
    targets += [
        ObjectKey(
            ObjectKind.CATALOG,
            checksum([item, catalogs[plan.catalog_positions[item]].version]),
        )
        for item in area.catalogs
    ]
    return targets


def _retired(contract: Contract, prior: Contract | None, plan: RevisionPlan) -> bool:
    from .declarative import all_rules
    from .declarative_models import FormulaRule
    from .engines import FORMULA_SCHEMAS

    identity = (contract.type_id, contract.type_version)
    position = plan.definition_positions.get(identity)
    definition = plan.config.definitions[position] if position is not None else None
    retired = definition is not None and (
        definition.lifecycle == "retired"
        or any(
            isinstance(rule, FormulaRule)
            and FORMULA_SCHEMAS[rule.name, rule.version].lifecycle == "retired"
            for rule in all_rules(definition)
        )
    )
    return (
        contract.enabled
        and retired
        and (prior is None or not prior.enabled or (prior.type_id, prior.type_version) != identity)
    )


def _relative(issues: list[Any], key: str) -> list[Any]:
    """Subset indices are meaningless to callers; keep object id and relative path."""
    result = []
    for issue in issues:
        segments = issue.path.split("/")
        path = "/" + "/".join(segments[3:]) if len(segments) > 2 and segments[2].isdigit() else "/"
        result.append(issue.model_copy(update={"path": path, "object_id": issue.object_id or key}))
    return result


class ContractView(Mapping[str, Contract]):
    """Key access into the plan's order; enumeration would scan the inventory."""

    def __init__(self, plan: RevisionPlan) -> None:
        self.plan = plan
        self.reads: set[str] = set()

    def __getitem__(self, key: str) -> Contract:
        self.reads.add(key)
        return self.plan.order[self.plan.contract_rank[key]]

    def __contains__(self, key: object) -> bool:
        return key in self.plan.contract_rank

    def __iter__(self) -> Iterator[str]:
        raise AssertionError("contract view enumerated the inventory")

    def __len__(self) -> int:
        return len(self.plan.contract_rank)


class ObjectPreviews:
    def __init__(self) -> None:
        self.plans: dict[UUID, ObjectPreview] = {}
        self.last_counters: Counter[str] = Counter()

    def remember(
        self,
        actor: dict[str, Any],
        change: ObjectChange,
        versions: dict[ObjectKey, int | None],
        old: Any,
        new: Any,
        counters: Counter[str],
        now: float,
        readers: frozenset[str] = frozenset(),
    ) -> UUID:
        self.plans = {item: plan for item, plan in self.plans.items() if plan.expires > now}
        if len(self.plans) >= PREVIEW_LIMIT:
            raise AuthoringError("object_preview_limit")
        preview_id = uuid4()
        self.plans[preview_id] = ObjectPreview(
            now + PREVIEW_SECONDS, checksum(actor), change, versions, old, new, readers
        )
        self.last_counters = counters
        return preview_id

    async def preview(
        self, runtime: Runtime, target: ObjectKey, body: ObjectRequest, actor: dict[str, Any]
    ) -> dict[str, Any]:
        if body.editorial is not None:
            ref = body.editorial.object
            if (
                target.kind != ObjectKind.CONTRACT
                or ref.kind != "contract"
                or ref.id != target.key
                or body.delete
                or body.editorial.draft_id is not None
            ):
                raise AuthoringError("editorial_scope_conflict")
            current = runtime.state.peek("editorial_current", ref.key)
            version = current["editorial_version"] if current else 0
            if version != body.editorial.expected_editorial_version:
                raise AuthoringError("editorial_version_conflict", object_id=target.key)
        if target.kind in SOURCE_SIDE:
            from .registry_sources import preview_source_side

            return await preview_source_side(self, runtime, target, body, actor)
        if target.kind != ObjectKind.CONTRACT:
            raise AuthoringError("object_kind_unsupported")
        key = target.key
        config = runtime.config
        if config is None or config.fingerprint_version != 4:
            raise AuthoringError("registry_upgrade_required")
        plan: RevisionPlan = runtime._structure(config)
        # Plan and active document come from the same committed revision.
        active = runtime.state.peek("registry_revision", str(runtime.state.active_revision))
        assert active is not None
        row: ObjectRow | None = await runtime.store.get_object(target)
        if body.row_version != (row.version if row is not None else None):
            raise version_conflict(key, body.row_version, row.version if row else None)
        if body.delete == (body.payload is not None) or body.delete and row is None:
            raise AuthoringError("object_request_invalid")
        old = plan.order[plan.contract_rank[key]] if key in plan.contract_rank else None
        if (old is None) != (row is None):
            raise AuthoringError("object_projection_stale", object_id=key)
        payload: dict[str, Any] | None = None
        if body.payload is not None:
            payload = copy.deepcopy(body.payload)
            if payload.setdefault("contract_id", key) != key:
                raise AuthoringError("object_identity_mismatch", object_id=key)
            try:
                safe_document(payload)
            except ValueError, TypeError, AttributeError:
                raise AuthoringError("unsafe_document") from None
            if row is not None:
                payload = preserve_numbers(payload, row.payload)
            if row is not None and payload == row.payload:
                raise AuthoringError("object_no_change", object_id=key)
        counters: Counter[str] = Counter()
        draft = _parsed(payload)
        area = contract_neighbourhood(plan, key, draft)
        counters["validated_objects"] = area.size() + (payload is not None)
        # The class rows behind the template's value schema are preconditions too:
        # a changed class value makes this preview stale (ADR 0035, #208).
        classes = sorted(
            set().union(
                *(template_classes(config, item) for item in (old, draft) if item is not None)
            )
        )
        targets = _targets(area, plan, key) if area.size() else []
        targets += [ObjectKey(ObjectKind.CATALOG_CLASS, item) for item in classes]
        rows = await runtime.store.object_rows(targets) if targets else {}
        counters["read_rows"] = len(rows) + 1
        new: Contract | None = None
        if payload is not None:
            subset = _subset_document(active["config"], rows, plan.catalog_positions, key, payload)
            from .validation import validate_document

            try:
                checked = validate_document(subset, runtime.types)
            except RegistryValidationError as error:
                raise RegistryValidationError(_relative(error.issues, key)) from None
            new = checked.contracts[0]
            if _retired(new, old, plan):
                raise AuthoringError("version_retired", object_id=key)
        try:
            change: ContractChange = contract_change(plan, old, new)
        except StructureConflict as error:
            raise AuthoringError(error.code, object_id=error.object_id) from None
        counters.update(change.counters)
        now = runtime.clock.monotonic()
        self.plans = {item: plan for item, plan in self.plans.items() if plan.expires > now}
        if len(self.plans) >= PREVIEW_LIMIT:
            raise AuthoringError("object_preview_limit")
        preview_id = uuid4()
        stored = new.model_dump(mode="json") if new is not None else None
        self.plans[preview_id] = ObjectPreview(
            now + PREVIEW_SECONDS,
            checksum(actor),
            ObjectChange(target, row.version if row else None, stored, delete=new is None),
            {item: rows[item].version for item in rows},
            old,
            new,
            readers_of(plan, key) if old is not None else frozenset(),
            body.editorial,
        )
        self.last_counters = counters
        affected = sorted(change.affected)
        before = old.model_dump(mode="json") if old is not None else {}
        after = stored or {}
        fields = sorted(
            name for name in before.keys() | after.keys() if before.get(name) != after.get(name)
        )
        return {
            "preview_id": str(preview_id),
            "object_id": key,
            "operation": "delete" if new is None else "create" if old is None else "update",
            "row_version": row.version if row else None,
            "changed_fields": fields,
            "field_changes": [
                {"field": name, "before": before.get(name), "after": after.get(name)}
                for name in fields
            ],
            "affected_contracts": affected[:LISTED_CONTRACTS],
            "affected_count": len(affected),
            "findings": [],
        }


def _parsed(payload: dict[str, Any] | None) -> Contract | None:
    """The neighbourhood of an invalid draft is still derived; validation reports it."""
    from pydantic import ValidationError

    if payload is None:
        return None
    try:
        return Contract.model_validate(payload)
    except ValidationError:
        return None


@dataclass(frozen=True)
class SaveObject:
    target: ObjectKey
    request: ObjectSave
    actor: dict[str, Any]
    preview: ObjectPreview | None


def stage_contract(
    runtime: Runtime,
    state: State,
    change: ContractChange,
    stored: Any,
    key: str,
    old_position: int | None,
) -> tuple[Any, EvaluationPlan]:
    """Project the delta into the writer state with an incrementally derived evaluation."""
    from .runtime import EvaluationPlan, RegistryProjection

    config = runtime.config
    assert config is not None
    evaluation = runtime._evaluation_plan(runtime.state, config)
    plan = change.plan
    if change.lineage:
        delta = contract_fingerprint_delta(
            plan.selected(change.lineage),
            contracts=ContractView(plan),
            sources=plan.sources,
            types=evaluation.types,
            fingerprint_version=config.fingerprint_version,
            current_refresh=evaluation.refresh_fingerprints,
            lineage=lineage_types(change.config, runtime.types),
        )
        fingerprints = {**evaluation.fingerprints, **delta.context}
        refresh = {**evaluation.refresh_fingerprints, **delta.refresh}
    else:
        fingerprints = {k: v for k, v in evaluation.fingerprints.items() if k != key}
        refresh = {k: v for k, v in evaluation.refresh_fingerprints.items() if k != key}
    next_evaluation = EvaluationPlan(fingerprints, evaluation.types, plan.order, refresh)
    deleted = change.position is None
    position = old_position if deleted else change.position
    assert position is not None
    state.project_registry(
        change.config, collection="contracts", position=position, payload=stored, delete=deleted
    )
    return RegistryProjection(
        change.config, plan, next_evaluation, reuse_deadlines=True
    ), evaluation


def reevaluate(
    runtime: Runtime,
    state: State,
    before: RevisionPlan,
    projection: Any,
    old_evaluation: EvaluationPlan,
    affected: set[str],
    removed: set[str],
    *,
    changed_sources: set[str] | None = None,
    incompatible_keys: set[str] | frozenset[str] = frozenset(),
    initial_latches: dict[str, Any] | None = None,
) -> set[str]:
    """Preserve compatible stored contexts, then evaluate only affected contracts.

    Runs on the writer state that already carries the projected revision, so
    configuration, values and receipt commit together (like an activation).
    """
    from .reconfiguration import (
        apply_context_effects,
        contract_context_effects,
        migrate_fingerprint,
    )

    new_evaluation: EvaluationPlan = projection.evaluation
    config: RegistryConfig = projection.config
    plan: RevisionPlan = projection.structure
    latches: dict[str, Any] = runtime.latches if initial_latches is None else initial_latches
    existing = sorted((affected | removed) & before.contract_rank.keys())
    state.detach_rows("node_state", existing)
    effects = []
    for key in existing:
        contract = before.order[before.contract_rank[key]]
        node = state.tables["node_state"].get(key, {})
        changed = {
            item.name
            for item in contract.inputs
            if old_evaluation.refresh_fingerprints.get(before.references[item.ref][0])
            != new_evaluation.refresh_fingerprints.get(before.references[item.ref][0])
        }
        effects += contract_context_effects(
            contract,
            node,
            stored=old_evaluation.fingerprints.get(key),
            old_context=old_evaluation.fingerprints.get(key),
            new_context=new_evaluation.fingerprints.get(key),
            changed_inputs=changed,
            definition=old_evaluation.types.get(contract.type_id, contract.type_version).definition
            or {},
            latches=latches,
        )
    incompatible = set(incompatible_keys) | removed
    for key in existing:
        old_fp, new_fp = old_evaluation.fingerprints.get(key), new_evaluation.fingerprints.get(key)
        stored = state.tables["node_state"].get(key)
        if old_fp != new_fp or not stored or stored.get("fingerprint") != old_fp:
            incompatible.add(key)
        elif old_fp is not None and new_fp is not None:
            migrate_fingerprint(stored, old_fp, new_fp)
    if effects or incompatible:
        latches = {
            name: bucket
            for name, bucket in latches.items()
            if name.partition(":")[0] not in incompatible
        }
    apply_context_effects(state, effects, latches)
    for key in existing:
        contract = before.order[before.contract_rank[key]]
        node = state.tables["node_state"].get(key, {})
        current = None if key in removed else new_evaluation.fingerprints.get(key)
        # As in an activation: removed, disabled or redefined producers are disposed.
        if contract.enabled and (current is None or node.get("fingerprint") != current):
            runtime._dispose(contract, node, state)
            node.pop("trace", None)
    runtime._structures[id(config)] = plan
    runtime._cache_evaluation(state, new_evaluation)
    return runtime._evaluate(
        state,
        config,
        origin="revision",
        reassessment=True,
        initial_latches=latches,
        affected_contracts=affected,
        changed_sources=changed_sources,
        removed_contracts=removed,
        projected=True,
    )


def readers_of(plan: RevisionPlan, key: str) -> frozenset[str]:
    return frozenset(
        (plan.contract_dependents.get(key, set()) | plan.refresh_readers.get(key, set())) - {key}
    )


async def publish(
    runtime: Runtime,
    state: State,
    *,
    key: str,
    receipt_key: str,
    digest: str,
    preview: ObjectPreview,
    actor: dict[str, Any],
    now: datetime,
    projection: Any,
    reevaluation: Any,
    affected_count: int,
) -> dict[str, Any]:
    """Commit row, change log, projection, reevaluated values and receipt at once."""
    result = {
        "object_id": key,
        "row_version": state.active_revision,
        "affected_contracts": affected_count,
    }
    state.tables["activation_receipt"][receipt_key] = {"request_digest": digest, "result": result}
    try:
        if preview.editorial is not None:
            put_current_contract(runtime, state, preview.editorial, actor)
        reevaluation()
        await runtime._commit(
            state,
            publication=True,
            object_versions=preview.read_versions,
            object_write=ObjectWrite((preview.change,), actor, now),
            registry_projection=projection,
        )
    except ObjectConflict as error:
        runtime._plans.pop(runtime._evaluation_key(state), None)
        runtime.pending_latches = None
        runtime.pending_refresh.clear()
        raise version_conflict(
            error.target.key, error.expected_version, error.actual_version
        ) from error
    except BaseException:
        # Never keep an evaluation plan for a revision number that did not commit.
        runtime._plans.pop(runtime._evaluation_key(state), None)
        runtime.pending_latches = None
        runtime.pending_refresh.clear()
        raise
    runtime.revision_changed.set()
    runtime.mqtt_revision_changed.set()
    return result


async def save(
    runtime: Runtime,
    state: State,
    operation: str,
    payload: SaveObject,
    now: datetime,
    config: RegistryConfig | None,
) -> dict[str, Any]:
    if getattr(runtime.store, "object_storage", False) is not True:
        raise AuthoringError("object_preview_conflict")
    owner = checksum(payload.actor)
    key = payload.target.key
    digest = checksum([payload.target.kind.value, key, str(payload.request.preview_id), owner])
    receipt_key = "object-save:" + str(payload.request.request_id)
    if previous := await runtime.store.get("activation_receipt", receipt_key):
        if previous["request_digest"] != digest:
            raise AuthoringError("request_identity_conflict")
        return cast(dict[str, Any], previous["result"])
    preview = payload.preview
    if (
        preview is None
        or preview.expires <= runtime.clock.monotonic()
        or preview.owner != owner
        or preview.change.target != payload.target
        or config is None
    ):
        raise AuthoringError("object_preview_conflict")
    if payload.target.kind in SOURCE_SIDE:
        from .registry_sources import save_source_side

        return await save_source_side(
            runtime, state, payload, preview, now, config, receipt_key, digest
        )
    before: RevisionPlan = runtime._structure(config)
    current = before.order[before.contract_rank[key]] if key in before.contract_rank else None
    if current != preview.old:
        row = await runtime.store.get_object(payload.target)
        raise version_conflict(
            key, preview.change.expected_version, row.version if row is not None else None
        )
    if readers_of(before, key) != preview.readers:
        # A reader appeared or left after the preview validated its field rules.
        raise AuthoringError("object_readers_changed", object_id=key)
    try:
        change = contract_change(before, preview.old, preview.new)
    except StructureConflict as error:
        raise AuthoringError(error.code, object_id=error.object_id) from None
    old_position = before.contract_positions.get(key)
    projection, old_evaluation = stage_contract(
        runtime, state, change, preview.change.payload, key, old_position
    )
    removed = (
        {key}
        if preview.old is not None
        and preview.old.enabled
        and (preview.new is None or not preview.new.enabled)
        else set()
    )
    return await publish(
        runtime,
        state,
        key=key,
        receipt_key=receipt_key,
        digest=digest,
        preview=preview,
        actor=payload.actor,
        now=now,
        projection=projection,
        reevaluation=lambda: reevaluate(
            runtime,
            state,
            before,
            projection,
            old_evaluation,
            change.affected - removed,
            removed,
        ),
        affected_count=len(change.affected | removed),
    )


slots.OPERATIONS["registry_object_save"] = slots.Operation(save, state="live")


IDENTITY_COLLECTIONS = {
    "contract": ("contracts", "contract_id"),
    "source": ("sources", "source_id"),
    "binding": ("bindings", "binding_id"),
    "dependency": ("dependencies", "dependency_id"),
    "definition": ("definitions", "type_id"),
}
IDENTIFIER = re.compile(r"[a-zA-Z][a-zA-Z0-9_-]*(?:\.[a-zA-Z0-9_-]+)*")


class IdentityRequest(Model):
    identifier: str = Field(min_length=1, max_length=128)


class IdentitySave(Model):
    preview_id: UUID
    request_id: UUID


@dataclass(frozen=True)
class IdentityPreview:
    owner: str
    kind: str
    key: str
    old: str
    new: str
    revision: int
    expires: float


def identity_key(kind: str, key: str) -> str:
    return kind + ":" + key


def current_identifier(state: State, kind: str, key: str) -> str:
    row = state.peek("registry_identity", identity_key(kind, key))
    return cast(str, row["identifier"]) if row else key


def earlier_identifiers(state: State, kind: str, key: str) -> list[str]:
    """Names that still lead to this object besides the current one (stored case-folded)."""
    target, current = identity_key(kind, key), current_identifier(state, kind, key)
    aliases = dict.items(dict.__getitem__(state.tables, "registry_alias"))
    names = {name for name, alias in aliases if alias["identity"] == target}
    if current != key:
        names.add(key)
    return sorted(name for name in names if name.casefold() != current.casefold())


def resolve_identifier(state: State, kind: str, key: str) -> str:
    alias = state.peek("registry_alias", key.casefold())
    if alias is None:
        return key
    stored_kind, _, stable_key = alias["identity"].partition(":")
    return cast(str, stable_key) if stored_kind == kind else key


def check_identifier(
    state: State, config: RegistryConfig, kind: str, key: str, requested: str
) -> None:
    if not IDENTIFIER.fullmatch(requested):
        raise AuthoringError("identity_invalid")
    field, attribute = IDENTITY_COLLECTIONS[kind]
    if not any(getattr(row, attribute) == key for row in getattr(config, field)):
        raise AuthoringError("identity_missing")
    alias = state.peek("registry_alias", requested.casefold())
    if alias is not None and alias["identity"] != identity_key(kind, key):
        raise AuthoringError("identity_taken")
    if any(
        getattr(row, attr).casefold() == requested.casefold()
        and (group != field or getattr(row, attr) != key)
        for group, attr in IDENTITY_COLLECTIONS.values()
        for row in getattr(config, group)
    ):
        raise AuthoringError("identity_taken")


class IdentityPreviews:
    def __init__(self) -> None:
        self.plans: dict[UUID, IdentityPreview] = {}

    def preview(
        self, runtime: Runtime, actor: dict[str, Any], kind: str, key: str, requested: str
    ) -> dict[str, Any]:
        state, config = runtime.state, runtime.config
        if config is None:
            raise AuthoringError("identity_missing")
        old = current_identifier(state, kind, key)
        if old == requested:
            raise AuthoringError("identity_same")
        check_identifier(state, config, kind, key, requested)
        now = runtime.clock.monotonic()
        self.plans = {key: plan for key, plan in self.plans.items() if plan.expires > now}
        if len(self.plans) >= PREVIEW_LIMIT:
            raise AuthoringError("object_preview_limit")
        preview_id = uuid4()
        self.plans[preview_id] = IdentityPreview(
            checksum(actor), kind, key, old, requested, state.active_revision, now + PREVIEW_SECONDS
        )
        plan = runtime._structure(config)
        users: set[str] = set()
        if kind in {"contract", "source"}:
            users.update(
                plan.contract_names.get(reader, reader)
                for reader in plan.dependents.get(key, set())
                | plan.contract_dependents.get(key, set())
                | plan.refresh_readers.get(key, set())
            )
        if kind == "source":
            users.update(
                current_identifier(state, "binding", binding.binding_id)
                for binding in plan.source_bindings.get(key, ())
            )
            users.update(plan.monitor_dependencies.get(key, ()))
        if kind == "dependency":
            users.update(plan.dependency_users.get(key, ()))
        if kind == "definition":
            users.update(
                c.display_name or c.contract_id for c in config.contracts if c.type_id == key
            )
        return {
            "preview_id": str(preview_id),
            "old": old,
            "new": requested,
            "users": sorted(users),
            "keeps_projection": kind == "contract"
            and retains_legacy_projection(config.contracts[plan.contract_positions[key]]),
        }


async def save_identity(
    runtime: Runtime,
    state: State,
    operation: str,
    payload: tuple[str, str, IdentitySave, dict[str, Any], IdentityPreview | None],
    now: datetime,
    config: RegistryConfig | None,
) -> dict[str, Any]:
    kind, key, request, actor, preview = payload
    owner = checksum(actor)
    digest = checksum([kind, key, str(request.preview_id), owner])
    receipt_key = "identity:" + str(request.request_id)
    if previous := await runtime.store.get("activation_receipt", receipt_key):
        if previous["request_digest"] != digest:
            raise AuthoringError("request_identity_conflict")
        return cast(dict[str, Any], previous["result"])
    if (
        config is None
        or preview is None
        or preview.owner != owner
        or (preview.kind, preview.key) != (kind, key)
        or preview.expires <= runtime.clock.monotonic()
        or preview.revision != state.active_revision
        or preview.old != current_identifier(state, kind, key)
    ):
        raise AuthoringError("identity_preview_conflict")
    check_identifier(state, config, kind, key, preview.new)
    target = identity_key(kind, key)
    state.tables["registry_identity"][target] = {"identifier": preview.new}
    state.tables["registry_alias"][preview.new.casefold()] = {"identity": target}
    result = {"identifier": preview.new, "previous_identifier": preview.old}
    state.tables["activation_receipt"][receipt_key] = {"request_digest": digest, "result": result}
    runtime._audit(
        state, "registry_identity_changed", {"_actor": actor}, object_kind=kind, **result
    )
    await runtime._commit(state)
    return result


slots.OPERATIONS["registry_identity_save"] = slots.Operation(save_identity, state="live")
