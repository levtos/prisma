"""Draft activation and import as one multi-object save on row storage (ADR 0035, #208).

Templates keep their versioned drafts, and imports stay a multi-change with
preview. On row storage their activation writes exactly the changed objects:
configuration rows that differ from the active ones, the settings row when a
document value changed, and the managed catalog entries an import or class
migration staged, together with their head states, in one transaction.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from .model import canonical
from .object_storage import COLLECTIONS, ObjectChange, ObjectKey, ObjectKind, ObjectWrite
from .registry import RegistryConfig, storage_document

if TYPE_CHECKING:
    from .persistence import State
    from .runtime import Runtime


def object_key(item: dict[str, Any], fields: tuple[str, ...]) -> str:
    from .model import checksum

    if len(fields) == 1:
        return str(item[fields[0]])
    return checksum([item[field] for field in fields])


def configuration_rows(
    document: dict[str, Any], field: str, fields: tuple[str, ...]
) -> dict[str, Any]:
    rows = {}
    for item in document.get(field, ()):
        payload = dict(item)
        if field == "catalogs" and payload.get("kind") == "map":
            payload.pop("entries", None)
        rows[object_key(item, fields)] = payload
    return rows


def ordered(before: RegistryConfig | None, after: RegistryConfig) -> RegistryConfig:
    """Order collections as storage reloads them: kept rows first, new rows appended."""
    if before is None:
        return after
    update = {}
    for field, _, fields in COLLECTIONS:
        old = [object_key(item.model_dump(mode="json"), fields) for item in getattr(before, field)]
        items = {
            object_key(item.model_dump(mode="json"), fields): item for item in getattr(after, field)
        }
        kept = [items[key] for key in old if key in items]
        added = [item for key, item in items.items() if key not in set(old)]
        if kept + added != list(getattr(after, field)):
            update[field] = tuple(kept + added)
    return after.model_copy(update=update) if update else after


async def activation_write(
    runtime: Runtime,
    state: State,
    before: RegistryConfig | None,
    after: RegistryConfig,
    actor: dict[str, Any],
    now: Any,
) -> ObjectWrite:
    """Row changes between the active and the activated configuration."""
    old_document = storage_document(before) if before is not None else {}
    new_document = storage_document(after)
    # Insertion order is document order: storage appends new rows in this order,
    # exactly as ``ordered`` projects them.
    targets: dict[ObjectKey, Any] = {}
    map_scopes: set[str] = set()
    for field, kind, fields in COLLECTIONS:
        old_rows = configuration_rows(old_document, field, fields)
        new_rows = configuration_rows(new_document, field, fields)
        for key, payload in new_rows.items():
            if canonical(old_rows.get(key)) != canonical(payload):
                targets[ObjectKey(kind, key)] = payload
        for key in old_rows.keys() - new_rows.keys():
            targets[ObjectKey(kind, key)] = None
        if field == "catalogs":
            # Map catalogs keep their entries as rows without a head state.
            old_maps = {
                object_key(item, fields): item.get("entries") or {}
                for item in old_document.get(field, ())
                if item.get("kind") == "map"
            }
            new_maps = {
                object_key(item, fields): item.get("entries") or {}
                for item in new_document.get(field, ())
                if item.get("kind") == "map"
            }
            for scope in old_maps.keys() | new_maps.keys():
                old_entries, new_entries = old_maps.get(scope, {}), new_maps.get(scope, {})
                for key, value in new_entries.items():
                    if canonical(old_entries.get(key)) != canonical(value):
                        targets[ObjectKey(ObjectKind.CATALOG_ENTRY, key, scope)] = value
                for key in old_entries.keys() - new_entries.keys():
                    targets[ObjectKey(ObjectKind.CATALOG_ENTRY, key, scope)] = None
                if old_entries != new_entries:
                    map_scopes.add(scope)
    collections = [field for field, _, _ in COLLECTIONS if field in new_document]
    values = {key: value for key, value in new_document.items() if key not in collections}
    settings_key = ObjectKey(ObjectKind.SETTINGS, "settings")
    settings = await runtime.store.get_object(settings_key)
    if settings is None:
        raise ValueError("object_storage_settings_missing")
    if settings.payload.get("values") != values or settings.payload.get("collections") != (
        collections
    ):
        targets[settings_key] = {**settings.payload, "values": values, "collections": collections}

    # Managed catalog contents staged by the activation (import, class migration).
    previous_heads = runtime.state.tables["catalog_head"]
    states: list[tuple[str, dict[str, Any]]] = []
    for head_key in sorted(state.dirty_keys("catalog_head")):
        head = state.tables["catalog_head"].get(head_key)
        if head is None:
            raise ValueError("object_activation_head_removed")
        old_entries = (previous_heads.get(head_key) or {}).get("entries", {})
        new_entries = head["entries"]
        for key, row in new_entries.items():
            if old_entries.get(key) != row:
                targets[ObjectKey(ObjectKind.CATALOG_ENTRY, key, head_key)] = row
        for key in old_entries.keys() - new_entries.keys():
            targets[ObjectKey(ObjectKind.CATALOG_ENTRY, key, head_key)] = None
        states.append((head_key, {k: v for k, v in head.items() if k != "entries"}))

    rows = await runtime.store.object_rows(sorted(targets)) if targets else {}
    changes = tuple(
        ObjectChange(
            target,
            rows[target].version if target in rows else None,
            payload,
            delete=payload is None,
        )
        for target, payload in targets.items()
        if payload is not None or target in rows
    )
    # A draft without row changes (editorial only, same content) still activates a
    # new configuration version, as on the document path.
    return ObjectWrite(
        changes,
        actor,
        now,
        catalog_states=tuple(states),
        map_scopes=tuple(sorted(map_scopes)),
        advance=True,
    )
