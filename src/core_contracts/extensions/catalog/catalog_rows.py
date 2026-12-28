"""Catalog entry rows over preview and save (ADR 0035, #208).

The row path replaces ``managed_catalog.prepare`` in object storage mode. It
reads only the edited entries, their masters and their children (stored rows
via the master index, discovered sightings via the sighting index). The plan
validates that subgraph, writes exactly the changed entry rows plus the catalog
state row, projects the in-memory head and reevaluates only the contracts that
looked up an affected key, all in one commit.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import TYPE_CHECKING, Any, Literal, cast
from uuid import UUID, uuid4

from pydantic import Field, model_validator

from core_contracts import slots
from core_contracts.errors import AuthoringError
from core_contracts.model import Model, checksum
from core_contracts.object_storage import ObjectChange, ObjectConflict, ObjectKey, ObjectKind
from core_contracts.rules.catalog_models import EntryChange, ManagedCatalog
from core_contracts.text_rules import normalize_key

from .scope_defaults import ScopeDefaultChange, plan_defaults

if TYPE_CHECKING:
    from core_contracts.persistence import State
    from core_contracts.registry import RegistryConfig
    from core_contracts.runtime import Runtime

PREVIEW_LIMIT = 64
EXPANSION_LIMIT = 1000
PREVIEW_SECONDS = 900
OPTIONAL_FIELDS = (
    "reviewed_at",
    "hidden_at",
    "tc_metadata",
    "display_metadata",
    "catalog_metadata",
    "media_kind_override",
    "app_override",
    "season_override",
    "episode_override",
)


class RowsRead(Model):
    catalog_id: str
    definition_version: int = Field(ge=1)
    identities: tuple[str, ...] = Field(min_length=1, max_length=500)


async def read_rows(runtime: Runtime, body: RowsRead) -> dict[str, Any]:
    """Many titles as the editor reads one, so a selection needs no request per title."""
    from .managed_catalog import definition, head_key, row_entry_view

    if getattr(runtime.store, "object_storage", False) is not True:
        raise AuthoringError("catalog_rows_unavailable")
    catalog = definition(runtime.config, body.catalog_id, body.definition_version)
    found = await runtime.store.catalog_editor_rows_many(head_key(catalog), body.identities)
    items = []
    for key, rows in zip(body.identities, found, strict=True):
        view = row_entry_view(rows, catalog, key)
        items.append({"identity": key, "entry": view["entry"], "row_version": view["row_version"]})
    return {"items": items}


class TidyRead(Model):
    catalog_id: str
    definition_version: int = Field(ge=1)
    view: Literal["deleted", "suggested"]
    offset: int = Field(default=0, ge=0, strict=True)


def tidy_rows(runtime: Runtime, body: TidyRead) -> dict[str, Any]:
    """Deleted titles, and recorded texts that look like no title (#365 points 19 and 20)."""
    from .catalog_playback import recordable
    from .managed_catalog import definition, head, head_key

    catalog = definition(runtime.config, body.catalog_id, body.definition_version)
    catalog_key = head_key(catalog)
    entries = head(runtime.state, catalog)["entries"]
    sightings = {
        row["identity"]: row
        for row in runtime.state.tables["catalog_sighting"].values()
        if row["catalog"] == catalog_key
    }
    items = []
    for key in entries.keys() | sightings.keys():
        entry, sighting = entries.get(key, {}), sightings.get(key, {})
        row = {**sighting, **entry}
        if body.view == "deleted":
            if not entry.get("deleted"):
                continue
        elif entry.get("tombstone") or recordable(
            row.get("media_type", ""), row.get("signal_type", ""), row.get("key", "")
        ):
            continue
        shown = {
            **(sighting.get("display_metadata") or {}),
            **(entry.get("display_metadata") or {}),
        }
        items.append(
            {
                "identity": key,
                "title": entry.get("display_name") or shown.get("title") or row.get("key", ""),
                "artist": shown.get("artist", ""),
                "last_seen": sighting.get("last_seen", ""),
            }
        )
    items.sort(key=lambda item: (item["title"].casefold(), item["identity"]))
    return {"items": items[body.offset : body.offset + 100], "total": len(items)}


class RowsRequest(Model):
    catalog_id: str
    definition_version: int = Field(ge=1)
    reason: str = Field(min_length=1, max_length=256)
    changes: tuple[EntryChange, ...] = Field(default=(), max_length=1000)
    defaults: tuple[ScopeDefaultChange, ...] = Field(default=(), max_length=100)
    # Versions of the rows the editor opened; omitted keys use the preview's read.
    row_versions: dict[str, int | None] = Field(default_factory=dict, max_length=1000)

    @model_validator(mode="after")
    def has_changes(self) -> RowsRequest:
        if not self.changes and not self.defaults:
            raise ValueError("catalog_empty_change")
        return self


class RowsSave(Model):
    preview_id: UUID
    request_id: UUID


@dataclass(frozen=True)
class Context:
    """Rows and sightings around the edit; sightings are read, never preconditions."""

    versions: dict[str, int | None]
    children: frozenset[str]
    discovered: dict[str, dict[str, Any]]


@dataclass(frozen=True)
class RowsPlan:
    catalog_key: str
    old_revision: int
    revision: int
    rows: dict[str, dict[str, Any]]
    affected: list[str]
    affected_traces: list[str] | None
    counters: Counter[str] = field(default_factory=Counter)
    scope_defaults: dict[str, Any] | None = None
    default_diffs: list[dict[str, Any]] = field(default_factory=list)
    title_diffs: dict[str, Any] = field(default_factory=dict)
    additional_title_diffs: int = 0
    inherited_diff_digest: str = ""


@dataclass(frozen=True)
class RowsPreview:
    expires: float
    owner: str
    request: RowsRequest
    plan: RowsPlan
    expected: dict[str, int | None]
    children: frozenset[str]


class _View:
    """Entry lookups for ``effective``/``semantic``: overlay, head, discovered sighting."""

    def __init__(
        self, *layers: Mapping[str, Any], sightings: Mapping[str, Any] | None = None
    ) -> None:
        self.layers = layers
        self.sightings = layers[-1] if sightings is None else sightings

    def get(self, key: str, default: Any = None) -> Any:
        for layer in self.layers:
            if key in layer:
                return layer[key]
        return default

    def sighted(self, key: str) -> Mapping[str, Any]:
        """What only the sighting knows; a saved entry does not carry it."""
        return cast(Mapping[str, Any], self.sightings.get(key, {}))

    def __contains__(self, key: object) -> bool:
        return any(key in layer for layer in self.layers)

    def __getitem__(self, key: str) -> Any:
        value = self.get(key, _MISSING)
        if value is _MISSING:
            raise KeyError(key)
        return value


_MISSING = object()


def identity_of(change: EntryChange) -> str:
    from .managed_catalog import identity

    return identity(change.scope, change.media_type, change.signal_type, change.key)


def masters_of(changes: Iterable[EntryChange]) -> set[str]:
    from .managed_catalog import identity

    return {
        identity(change.scope, change.media_type, change.signal_type, change.master_key)
        for change in changes
        if change.master_key
    }


def title_view(
    entries: _View, key: str, catalog: ManagedCatalog, defaults: dict[str, Any]
) -> dict[str, Any]:
    from .managed_catalog import class_view, effective
    from .media_metadata import app_view, media_view, numbered

    row = entries.get(key, {})
    master = row.get("master_identity")
    legacy = {}
    if not catalog.class_assignments:
        value, complete, _ = effective(entries, key, catalog, preferences=defaults)
        legacy = {
            "effective_classification": value,
            "legacy_origin": ("inherited" if master else "explicit") if complete else "default",
        }
    kind = media_view(row, entries.get(master, {}) if master else {})
    number = numbered(row).get("catalog_metadata") or row.get("catalog_metadata") or {}
    return {
        "app": app_view(
            {**row, "played_via": entries.sighted(key).get("played_via")}, kind["media_kind"]
        ).get("shown_app_name"),
        "season": number.get("media_season"),
        "episode": number.get("media_episode"),
        "title": row.get("display_name")
        or (row.get("display_metadata") or {}).get("title")
        or row.get("key"),
        "master": master,
        "master_title": (
            entries[master].get("display_name")
            or (entries[master].get("display_metadata") or {}).get("title")
            or entries[master]["key"]
        )
        if master and master in entries
        else None,
        "artist": (row.get("display_metadata") or {}).get("artist"),
        "reviewed": bool(row.get("reviewed_at")),
        "deleted": bool(row.get("deleted")),
        **legacy,
        **class_view(entries, key, catalog, preferences=defaults),
        **kind,
    }


def scope_effects(
    state: Any,
    catalog: ManagedCatalog,
    before: _View,
    after: _View,
    previous: dict[str, Any],
    current: dict[str, Any],
    differences: list[dict[str, Any]],
) -> set[str]:
    """Include contracts reading a title or app that has no saved row yet."""
    from .managed_catalog import head_key, meaning, trace_key

    catalog_key = head_key(catalog)
    targets = {(change["scope"], change["app"]) for change in differences}
    effects = set()
    for root in state.tables["node_state"].values():
        for item in root.get("catalog_lookups", {}).values():
            if item["catalog"] != catalog_key:
                continue
            key = item["key"]
            sighting = state.peek("catalog_sighting", f"{catalog_key}:{key}") or {}
            row = before.get(key, sighting)
            scope = item.get("scope") or row.get("scope", "")
            app = item.get("app") or (row.get("catalog_metadata") or {}).get("app_id", "")
            if scope and (scope, app) not in targets and (scope, "") not in targets:
                continue
            class_key = item.get("class_key")
            selected = item.get("selected", key)
            if key in after:
                selected = key
            if not scope or meaning(
                before,
                item.get("selected", key),
                catalog,
                class_key,
                preferences=previous,
                scope=scope,
                app=app,
            ) != meaning(
                after, selected, catalog, class_key, preferences=current, scope=scope, app=app
            ):
                effects.add(trace_key(key, class_key))
    return effects


def inherited_changes(
    state: Any,
    catalog: ManagedCatalog,
    before: _View,
    after: _View,
    previous: dict[str, Any],
    current: dict[str, Any],
    differences: list[dict[str, Any]],
    direct: set[str],
) -> tuple[int, str, dict[str, Any]]:
    from .managed_catalog import discovered_entry, head, head_key

    targets = {(change["scope"], change["app"]) for change in differences}
    if not targets:
        return 0, "", {}
    catalog_key = head_key(catalog)
    saved = head(state, catalog)["entries"]
    discovered = {
        row["identity"]: discovered_entry(row)
        for row in state.tables["catalog_sighting"].values()
        if row["catalog"] == catalog_key
    }
    examples: dict[str, Any] = {}
    digests = []
    for key in sorted((saved.keys() | discovered.keys()) - direct):
        stored, source = saved.get(key, {}), discovered.get(key, {})
        row = stored or source
        if row["tombstone"] or (row.get("tc_metadata") or {}).get("is_alias"):
            continue
        scope = row["scope"]
        metadata = source.get("catalog_metadata") or row.get("catalog_metadata") or {}
        app = metadata.get("app_id") or (row["key"] if row["signal_type"] == "app" else "")
        if (scope, app) not in targets and (scope, "") not in targets:
            continue
        if (parent := row.get("master_identity")) and not stored:
            target = before.get(parent, discovered.get(parent, {}))
            if not target or target.get("tombstone"):
                row = {**row, "master_identity": None}
        leaf = {key: {**row, **({"catalog_metadata": metadata} if metadata else {})}}
        old = title_view(_View(leaf, *before.layers, discovered), key, catalog, previous)
        new = title_view(_View(leaf, *after.layers, discovered), key, catalog, current)
        if old != new:
            digests.append(checksum([key, old, new]))
            if len(examples) < 100:
                examples[key] = {"before": old, "after": new}
    return len(digests), checksum(digests), examples


async def gather(runtime: Runtime, catalog_key: str, request: RowsRequest) -> Context:
    """Indexed reads: direct row versions, stored children and discovered sightings."""
    store = runtime.store
    direct = {identity_of(change) for change in request.changes}
    masters = masters_of(request.changes)
    # The current masters of the edited rows and sightings: a variant may leave them.
    head = runtime.state.peek("catalog_head", catalog_key) or {}
    entries = head.get("entries", {})
    old_masters = {
        master
        for key in direct
        for row in (
            entries.get(key),
            runtime.state.peek("catalog_sighting", f"{catalog_key}:{key}"),
        )
        if row and (master := row.get("master_identity"))
    }
    # Versions of every row the plan may write, including an auto-saved master.
    rows = await store.object_rows(
        [ObjectKey(ObjectKind.CATALOG_ENTRY, key, catalog_key) for key in sorted(direct | masters)]
    )
    versions: dict[str, int | None] = dict.fromkeys(direct | masters)
    for target, row in rows.items():
        versions[target.key] = row.version
    children = await store.catalog_children(catalog_key, sorted(direct))
    discovered: dict[str, dict[str, Any]] = {}
    lookups = direct | masters | old_masters
    child_sightings = await store.sighting_children(catalog_key, sorted(lookups))
    for row in child_sightings:
        discovered[row["identity"]] = row
    for key in lookups:
        sighting = runtime.state.peek("catalog_sighting", f"{catalog_key}:{key}")
        if sighting:
            discovered[key] = sighting
    if any(change.deleted for change in request.changes):
        # Everything under a deleted title is written too, so its version is checked.
        below = sorted((set(children) | discovered.keys()) - versions.keys())
        found = await store.object_rows(
            [ObjectKey(ObjectKind.CATALOG_ENTRY, key, catalog_key) for key in below]
        )
        versions.update(dict.fromkeys(below))
        for target, row in found.items():
            versions[target.key] = row.version
    return Context(versions, frozenset(children), discovered)


def compute(
    state: Any,
    catalog: ManagedCatalog,
    request: RowsRequest,
    context: Context,
    *,
    limit: int = EXPANSION_LIMIT,
) -> RowsPlan:
    """``managed_catalog.prepare`` restricted to the edited subgraph."""
    from .managed_catalog import (
        definition_digest,
        discovered_entry,
        effective,
        head,
        head_key,
        meaning,
        trace_key,
    )
    from .media_metadata import KINDS_ABOVE, kind_fits, media_view

    old = head(state, catalog)
    if old["definition_digest"] != definition_digest(catalog):
        raise AuthoringError("catalog_definition_conflict")
    if catalog.lifecycle == "retired":
        raise AuthoringError("catalog_retired")
    previous_defaults = old.get("scope_defaults", {})
    defaults, default_diffs = plan_defaults(catalog, previous_defaults, request.defaults)
    entries: Mapping[str, Any] = old["entries"]
    discovered = {
        key: discovered_entry(row) for key, row in context.discovered.items() if key not in entries
    }
    before_view = _View(entries, discovered, sightings=context.discovered)
    changes = list(request.changes)
    requested = {identity_of(change) for change in changes}

    def add(key: str, deleted: bool) -> None:
        kept = {k: v for k, v in before_view[key].items() if k in EntryChange.model_fields}
        changes.append(
            EntryChange.model_validate({**kept, "tombstone": deleted, "deleted": deleted})
        )
        requested.add(key)

    for change in request.changes:
        key = identity_of(change)
        if change.deleted:
            # Deleting a main title takes everything under it; the preview names each.
            for child in sorted((set(context.children) | discovered.keys()) - requested):
                row = before_view.get(child, {})
                if row.get("master_identity") == key and not row.get("tombstone"):
                    add(child, True)
        elif entries.get(key, {}).get("deleted") and change.master_key:
            # Bringing a part back brings its deleted main title back too.
            parent = next(iter(masters_of([change])))
            if parent not in requested and entries.get(parent, {}).get("deleted"):
                add(parent, False)
    for change in request.changes:
        if change.master_key:
            parent = next(iter(masters_of([change])))
            if parent not in entries and parent not in requested and parent in discovered:
                changes.append(
                    EntryChange.model_validate(
                        {
                            key: value
                            for key, value in discovered[parent].items()
                            if key in EntryChange.model_fields
                        }
                    )
                )
                requested.add(parent)
    rows: dict[str, dict[str, Any]] = {}
    for change in changes:
        row = change.model_dump(mode="json")
        key = identity_of(change)
        current = entries.get(key, {})
        for optional in OPTIONAL_FIELDS:
            if optional not in change.model_fields_set:
                cached = current if optional in current else discovered.get(key, {})
                if optional in cached:
                    row[optional] = cached[optional]
        if not normalize_key(change.key):
            raise AuthoringError("catalog_key_empty")
        if key in rows:
            raise AuthoringError("catalog_duplicate_change")
        if (
            change.classification is not None
            and change.classification not in catalog.classification_schema.values
        ):
            raise AuthoringError("catalog_class_invalid")
        if "class_values" not in change.model_fields_set:
            if old_values := current.get("class_values"):
                row["class_values"] = old_values
        try:
            catalog.validate_classes(
                row.get("class_values", {}), existing=current.get("class_values", {})
            )
        except ValueError:
            raise AuthoringError("catalog_class_invalid") from None
        if change.master_key and change.classification is not None:
            raise AuthoringError("catalog_variant_override")
        if catalog.class_assignments and change.classification is not None:
            raise AuthoringError("catalog_named_classes_required")
        row["master_identity"] = next(iter(masters_of([change]))) if change.master_key else None
        row["normalized_key"] = normalize_key(change.key)
        rows[key] = row
    after_view = _View(rows, entries, discovered, sightings=context.discovered)
    candidates = (
        set(rows)
        | set(context.children)
        | {key for key, row in discovered.items() if row.get("master_identity") in rows}
    )
    try:
        for key in sorted(candidates):
            row = after_view.get(key)
            if row and not row["tombstone"]:
                parent = row.get("master_identity")
                if parent == key:
                    raise ValueError("catalog_master_invalid")
                if parent and parent != before_view.get(key, {}).get("master_identity"):
                    child_app = (row.get("catalog_metadata") or {}).get("app_id")
                    parent_row = after_view.get(parent, {})
                    parent_app = (parent_row.get("catalog_metadata") or {}).get("app_id")
                    child_kind = media_view(row, {})["media_kind"]
                    parent_kind = media_view(parent_row, {})["media_kind"]
                    # A music video or trailer often comes from another app than its song or film.
                    across = child_kind != parent_kind and parent_kind in KINDS_ABOVE.get(
                        child_kind, ()
                    )
                    if child_app and parent_app and child_app != parent_app and not across:
                        raise ValueError("catalog_master_scope_mismatch")
                    if not kind_fits(child_kind, parent_kind):
                        raise ValueError("catalog_master_scope_mismatch")
                effective(cast(dict[str, Any], after_view), key, catalog)
        traces = {
            trace_key(key, class_key)
            for key in candidates
            for class_key in (None, *catalog.assigned_classes)
            if repr(meaning(after_view, key, catalog, class_key, preferences=defaults))
            != repr(meaning(before_view, key, catalog, class_key, preferences=previous_defaults))
        }
    except ValueError as error:
        raise AuthoringError(
            str(error) if str(error).isidentifier() else "catalog_invalid"
        ) from None
    if len({item.partition(".")[0] for item in traces}) > limit:
        raise AuthoringError("catalog_expansion_limit")
    if default_diffs:
        traces |= scope_effects(
            state, catalog, before_view, after_view, previous_defaults, defaults, default_diffs
        )
    changed = {key: row for key, row in rows.items() if row != entries.get(key)}
    title_diffs = {
        key: {"before": before, "after": after}
        for key in sorted(candidates)
        if (before := title_view(before_view, key, catalog, previous_defaults))
        != (after := title_view(after_view, key, catalog, defaults))
    }
    inherited_count, inherited_digest, inherited_examples = inherited_changes(
        state,
        catalog,
        before_view,
        after_view,
        previous_defaults,
        defaults,
        default_diffs,
        candidates,
    )
    counters: Counter[str] = Counter(
        {
            "direct_rows": len(rows),
            "read_children": len(context.children),
            "read_sightings": len(context.discovered),
            "validated_entries": len(candidates),
            "written_entry_rows": len(changed),
        }
    )
    return RowsPlan(
        head_key(catalog),
        old["revision"],
        old["revision"] + bool(changed or default_diffs),
        changed,
        sorted({item.partition(".")[0] for item in traces}),
        sorted(traces) if catalog.class_assignments else None,
        counters,
        defaults if default_diffs else None,
        default_diffs,
        {**title_diffs, **inherited_examples},
        inherited_count - len(inherited_examples),
        inherited_digest,
    )


class RowsPreviews:
    def __init__(self) -> None:
        self.plans: dict[UUID, RowsPreview] = {}
        self.last_counters: Counter[str] = Counter()

    async def preview(
        self, runtime: Runtime, body: RowsRequest, actor: dict[str, Any]
    ) -> dict[str, Any]:
        from .managed_catalog import definition, head_key

        if getattr(runtime.store, "object_storage", False) is not True:
            raise AuthoringError("catalog_rows_unavailable")
        catalog = definition(runtime.config, body.catalog_id, body.definition_version)
        context = await gather(runtime, head_key(catalog), body)
        plan = compute(runtime.state, catalog, body, context)
        expected = {
            key: body.row_versions.get(key, version) if key in body.row_versions else version
            for key, version in context.versions.items()
            if key in plan.rows
        }
        for key, version in expected.items():
            if version != context.versions.get(key):
                raise AuthoringError(
                    "object_version_conflict",
                    object_id=key,
                    expected_version=version,
                    current_version=context.versions.get(key),
                )
        now = runtime.clock.monotonic()
        self.plans = {item: plan for item, plan in self.plans.items() if plan.expires > now}
        if len(self.plans) >= PREVIEW_LIMIT:
            raise AuthoringError("catalog_preview_limit")
        preview_id = uuid4()
        self.plans[preview_id] = RowsPreview(
            now + PREVIEW_SECONDS, checksum(actor), body, plan, expected, context.children
        )
        self.last_counters = plan.counters
        from .managed_catalog import affected_contracts

        contracts = sorted(affected_contracts(runtime.state, plan_result(plan)))
        return {
            "preview_id": str(preview_id),
            "catalog": plan.catalog_key,
            "changed": sorted(plan.rows)[:100],
            "changed_count": len(plan.rows) + len(plan.default_diffs),
            "affected_keys": len(plan.affected),
            "affected_contracts": contracts[:100],
            "affected_contract_count": len(contracts),
            "counters": dict(plan.counters),
            "defaults": plan.default_diffs,
            "title_diffs": dict(list(plan.title_diffs.items())[:100]),
            "title_diff_count": len(plan.title_diffs) + plan.additional_title_diffs,
        }


def plan_result(plan: RowsPlan) -> dict[str, Any]:
    return {
        "catalog": plan.catalog_key,
        "content_revision": plan.revision,
        "changed": len(plan.rows) + len(plan.default_diffs),
        "affected_keys": plan.affected,
        **({"affected_traces": plan.affected_traces} if plan.affected_traces is not None else {}),
    }


@dataclass(frozen=True)
class SaveRows:
    request: RowsSave
    actor: dict[str, Any]
    preview: RowsPreview | None


async def save(
    runtime: Runtime,
    state: State,
    operation: str,
    payload: SaveRows,
    now: datetime,
    config: RegistryConfig | None,
) -> dict[str, Any]:

    from .managed_catalog import definition

    owner = checksum(payload.actor)
    digest = checksum([str(payload.request.preview_id), owner])
    receipt_key = "catalog-rows:" + str(payload.request.request_id)
    if previous := await runtime.store.get("activation_receipt", receipt_key):
        if previous["request_digest"] != digest:
            raise AuthoringError("request_identity_conflict")
        return cast(dict[str, Any], previous["result"])
    preview = payload.preview
    if (
        preview is None
        or preview.expires <= runtime.clock.monotonic()
        or preview.owner != owner
        or config is None
    ):
        raise AuthoringError("catalog_preview_conflict")
    catalog = definition(config, preview.request.catalog_id, preview.request.definition_version)
    context = await gather(runtime, preview.plan.catalog_key, preview.request)
    for key, version in sorted(preview.expected.items()):
        if context.versions.get(key) != version:
            # A real change of the same row: name it with both versions.
            raise AuthoringError(
                "object_version_conflict",
                object_id=key,
                expected_version=version,
                current_version=context.versions.get(key),
            )
    if context.children != preview.children:
        changed_children = sorted(context.children ^ preview.children)
        raise AuthoringError("catalog_variants_changed", object_id=changed_children[0])
    plan = compute(state, catalog, preview.request, context)
    if plan.rows != preview.plan.rows:
        # Only a discovered master that vanished can still change the plan.
        differing = sorted(
            key
            for key in plan.rows.keys() | preview.plan.rows.keys()
            if plan.rows.get(key) != preview.plan.rows.get(key)
        )
        raise AuthoringError("catalog_preview_stale", object_id=differing[0])
    if (
        plan.default_diffs != preview.plan.default_diffs
        or plan.title_diffs != preview.plan.title_diffs
        or plan.inherited_diff_digest != preview.plan.inherited_diff_digest
    ):
        raise AuthoringError("catalog_preview_stale")
    return await publish_rows(
        runtime,
        state,
        config,
        catalog,
        plan,
        expected=preview.expected,
        actor=payload.actor,
        now=now,
        request_id=str(payload.request.request_id),
        reason=preview.request.reason,
        receipt=("activation_receipt", receipt_key, {"request_digest": digest}),
    )


async def publish_rows(
    runtime: Runtime,
    state: State,
    config: RegistryConfig,
    catalog: ManagedCatalog,
    plan: RowsPlan,
    *,
    expected: Mapping[str, int | None],
    actor: Any,
    now: datetime,
    request_id: str,
    reason: str,
    receipt: tuple[str, str, dict[str, Any]],
) -> dict[str, Any]:
    """Write planned rows, history, head projection and reevaluation in one commit."""
    result = plan_result(plan)
    if not plan.rows and not plan.default_diffs:
        return result
    await publish_many(
        runtime,
        state,
        config,
        [(catalog, plan, expected)],
        actor=actor,
        now=now,
        request_id=request_id,
        reason=reason,
        receipt=receipt,
        result=result,
    )
    return result


def stage_rows(
    state: State,
    plans: Sequence[tuple[ManagedCatalog, RowsPlan, Mapping[str, int | None]]],
    *,
    request_id: str,
    actor: Any,
    now: datetime,
    reason: str,
) -> tuple[list[ObjectChange], list[tuple[str, dict[str, Any]]], list[dict[str, Any]]]:
    """Stage planned rows, their history and head projections on the writer fork.

    Returns the row changes, the catalog head states and the lookup effects.
    """
    from .managed_catalog import head

    changes: list[ObjectChange] = []
    states: list[tuple[str, dict[str, Any]]] = []
    effects = []
    for catalog, plan, expected in plans:
        if not plan.rows and not plan.default_diffs:
            continue
        old = head(state, catalog)
        revision_key = f"{plan.catalog_key}:{plan.revision}"
        state.tables["catalog_content_revision"][revision_key] = {
            "catalog": plan.catalog_key,
            "revision": plan.revision,
            "parent_revision": old["revision"],
            "request_id": request_id,
            "actor": actor,
            "at": now.isoformat(),
            "reason": reason,
            "changed": sorted(plan.rows),
            "affected": plan.affected,
            **({"scope_defaults": plan.default_diffs} if plan.default_diffs else {}),
        }
        for key, row in plan.rows.items():
            state.tables["catalog_entry_revision"][f"{revision_key}:{key}"] = {
                "catalog": plan.catalog_key,
                "revision": plan.revision,
                "identity": key,
                "entry": row,
            }
        # The truth path keeps one in-memory head; only the edited keys change.
        updated = {
            **old,
            "revision": plan.revision,
            "entries": {**old["entries"], **plan.rows},
            **({"scope_defaults": plan.scope_defaults} if plan.scope_defaults is not None else {}),
        }
        state.tables["catalog_head"][plan.catalog_key] = updated
        states.append(
            (
                plan.catalog_key,
                {k: v for k, v in updated.items() if k != "entries"},
            )
        )
        changes += [
            ObjectChange(
                ObjectKey(ObjectKind.CATALOG_ENTRY, key, plan.catalog_key),
                expected.get(key),
                row,
            )
            for key, row in sorted(plan.rows.items())
        ]
        if plan.affected:
            effects.append(plan_result(plan))
    return changes, states, effects


async def publish_many(
    runtime: Runtime,
    state: State,
    config: RegistryConfig,
    plans: Sequence[tuple[ManagedCatalog, RowsPlan, Mapping[str, int | None]]],
    *,
    actor: Any,
    now: datetime,
    request_id: str,
    reason: str,
    receipt: tuple[str, str, dict[str, Any]],
    result: dict[str, Any],
    receipts: Callable[[dict[str, Any]], None] | None = None,
) -> None:
    """Rows of one or more catalogs, their history and head projections, the
    reevaluation of contracts that looked up an affected key and the receipt
    commit together. The caller's ``result`` gains the publication sequence;
    ``receipts`` stages further receipts with the final result."""
    from core_contracts.object_storage import ObjectWrite

    from .managed_catalog import affected_contracts, invalidate

    table, receipt_key, record = receipt
    try:
        changes, states, effects = stage_rows(
            state, plans, request_id=request_id, actor=actor, now=now, reason=reason
        )
        if not changes and not states:
            return
        projection = runtime.stage_counter_projection(state, config)
        if effects:
            selected: set[str] = set()
            latches = runtime.latches
            for effect in effects:
                selected |= affected_contracts(state, effect)
                latches = invalidate(state, effect, latches)
            failures = runtime._evaluate(
                state,
                config,
                origin="revision",
                initial_latches=latches,
                affected_contracts=selected,
                projected=True,
            )
            if failures:
                raise AuthoringError("catalog_evaluation_failed")
        result["publication_seq"] = state.publication_seq
        state.tables[table][receipt_key] = {**record, "result": result}
        if receipts is not None:
            receipts(result)
        await runtime._commit(
            state,
            publication=bool(effects),
            object_write=ObjectWrite(
                tuple(changes), actor or {}, now, catalog_states=tuple(states), advance=not changes
            ),
            registry_projection=projection,
        )
    except ObjectConflict as error:
        _discard(runtime, state)
        raise AuthoringError(
            "object_version_conflict",
            object_id=error.target.key,
            expected_version=error.expected_version,
            current_version=error.actual_version,
        ) from error
    except BaseException:
        _discard(runtime, state)
        raise
    runtime.revision_changed.set()
    runtime.mqtt_revision_changed.set()


def estimate(
    state: Any, config: Any, request: Any, *, limit: int = EXPANSION_LIMIT
) -> dict[str, Any]:
    """Plan-time estimate without database reads (title sync preview).

    Uses only in-memory rows and sightings of the requested keys; the apply
    step gathers variants and versions and is authoritative.
    """
    from .managed_catalog import definition, head_key

    catalog = definition(config, request.catalog_id, request.definition_version)
    key = head_key(catalog)
    rows_request = RowsRequest.model_construct(
        catalog_id=request.catalog_id,
        definition_version=request.definition_version,
        reason=request.reason,
        changes=tuple(request.changes),
        row_versions={},
    )
    discovered = {}
    for identity in {identity_of(c) for c in request.changes} | masters_of(request.changes):
        sighting = state.peek("catalog_sighting", f"{key}:{identity}")
        if sighting and (sighting.get("master_key") or sighting.get("hierarchy_master")):
            discovered[identity] = sighting
    plan = compute(state, catalog, rows_request, Context({}, frozenset(), discovered), limit=limit)
    return plan_result(plan)


async def family_keys(runtime: Runtime, state: State, catalog: Any, request: Any) -> set[str]:
    """Keys a promote or group can reach: the selection, its masters and their
    stored or discovered variants, read over the master indexes."""
    from .managed_catalog import head_key

    key = head_key(catalog)
    entries = (state.peek("catalog_head", key) or {}).get("entries", {})
    selected = set(request.identities) | ({request.master} if request.master else set())
    roots = set(selected)
    for identity in selected:
        for row in (entries.get(identity), state.peek("catalog_sighting", f"{key}:{identity}")):
            if row and (master := row.get("master_identity")):
                roots.add(master)
    children: set[str] = await runtime.store.catalog_children(key, sorted(roots))
    sightings = await runtime.store.sighting_children(key, sorted(roots))
    return roots | children | {str(row["identity"]) for row in sightings}


async def legacy_write(
    runtime: Runtime,
    state: State,
    config: RegistryConfig | None,
    operation: str,
    request: Any,
    actor: Any,
    now: datetime,
    digest: str,
    care: bool,
) -> dict[str, Any]:
    """The existing catalog routes on row storage (entries editor, care, title pages).

    The precondition stays the catalog content revision the editor opened (a
    configuration value); no sighting digest. Row versions read in the writer
    protect the transaction itself.
    """
    from .managed_catalog import affected_contracts, definition, head, head_key

    if config is None:
        raise ValueError("catalog_definition_missing")
    catalog = definition(config, request.catalog_id, request.definition_version)
    if head(state, catalog)["revision"] != request.expected_content_revision:
        raise ValueError("catalog_content_conflict")
    rows_request = RowsRequest.model_construct(
        catalog_id=request.catalog_id,
        definition_version=request.definition_version,
        reason=request.reason,
        changes=tuple(request.changes),
        row_versions={},
    )
    try:
        context = await gather(runtime, head_key(catalog), rows_request)
        plan = compute(state, catalog, rows_request, context)
    except AuthoringError as error:
        # The existing routes answer field findings with their known 400 codes.
        raise ValueError(error.code) from None
    if operation == "catalog_preview":
        from .managed_catalog import invalidate

        effects: list[dict[str, str]] = []
        result = plan_result(plan)
        direct = affected_contracts(runtime.state, result)
        if care and direct:
            invalidate(state, result, runtime.latches, effects)
        # Dependent contracts follow from the maintained index, not a graph walk.
        affected = runtime._structure(config).affected(direct) if direct else set()
        return {
            "affected_keys": len(plan.affected),
            "affected_contracts": len(affected),
            **(
                {
                    "context_effects": effects,
                    "changes": [row.model_dump(mode="json") for row in request.changes],
                    "timings_ms": {},
                }
                if care
                else {}
            ),
        }
    if not plan.rows:
        # A no-op still answers repeats with its first result (legacy behaviour).
        result = {**plan_result(plan), "publication_seq": state.publication_seq}
        state.tables["catalog_request"][request.request_id] = {"digest": digest, "result": result}
        await runtime._commit(state)
        return result
    return await publish_rows(
        runtime,
        state,
        config,
        catalog,
        plan,
        expected={key: context.versions.get(key) for key in plan.rows},
        actor=actor,
        now=now,
        request_id=request.request_id,
        reason=request.reason,
        receipt=("catalog_request", request.request_id, {"digest": digest}),
    )


def _discard(runtime: Runtime, state: State) -> None:
    """Nothing of an uncommitted save may outlive it in runtime caches."""
    if state.active_revision != runtime.state.active_revision:
        runtime._plans.pop(runtime._evaluation_key(state), None)
    runtime.pending_latches = None
    runtime.pending_refresh.clear()


slots.OPERATIONS["catalog_rows_save"] = slots.Operation(save, state="catalog", early=False)
