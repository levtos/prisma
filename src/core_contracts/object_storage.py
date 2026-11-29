"""Versioned configuration rows and transactional writes for ADR 0035."""

from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Any

import asyncpg

from .model import canonical

DEFAULT_CHANGE_RETENTION_DAYS = 30


class ObjectKind(StrEnum):
    CONTRACT = "contract"
    SOURCE = "source"
    BINDING = "binding"
    DEPENDENCY = "dependency"
    CATALOG = "catalog"
    CATALOG_CLASS = "catalog_class"
    CATALOG_ENTRY = "catalog_entry"
    SENSOR_KIND = "sensor_kind"
    FRESHNESS_TEMPLATE = "freshness_template"
    DEFINITION = "definition"
    CONTEXT_PRODUCER = "context_producer"
    SETTINGS = "settings"

    @property
    def table(self) -> str:
        return f"cc_object_{self.value}"


OBJECT_TABLES = (
    "cc_object_state",
    "cc_object_catalog_state",
    "cc_object_change",
    *(kind.table for kind in ObjectKind),
)

COLLECTIONS: tuple[tuple[str, ObjectKind, tuple[str, ...]], ...] = (
    ("dependencies", ObjectKind.DEPENDENCY, ("dependency_id",)),
    ("sources", ObjectKind.SOURCE, ("source_id",)),
    ("bindings", ObjectKind.BINDING, ("binding_id",)),
    ("contracts", ObjectKind.CONTRACT, ("contract_id",)),
    ("catalogs", ObjectKind.CATALOG, ("catalog_id", "version")),
    ("catalog_classes", ObjectKind.CATALOG_CLASS, ("class_key",)),
    ("definitions", ObjectKind.DEFINITION, ("type_id", "type_version")),
    ("sensor_kinds", ObjectKind.SENSOR_KIND, ("sensor_kind",)),
    ("freshness_templates", ObjectKind.FRESHNESS_TEMPLATE, ("template_id",)),
    ("context_producers", ObjectKind.CONTEXT_PRODUCER, ("producer_id",)),
)


@dataclass(frozen=True, order=True)
class ObjectKey:
    kind: ObjectKind
    key: str
    scope: str = ""

    def __post_init__(self) -> None:
        if (self.kind == ObjectKind.CATALOG_ENTRY) != bool(self.scope):
            raise ValueError("invalid_object_scope")


@dataclass(frozen=True)
class ObjectRow:
    version: int
    payload: Any


@dataclass(frozen=True)
class ObjectChange:
    target: ObjectKey
    expected_version: int | None
    payload: Any = None
    delete: bool = False


class ObjectConflict(ValueError):
    def __init__(
        self, target: ObjectKey, expected_version: int | None, actual_version: int | None
    ) -> None:
        super().__init__("object_version_conflict")
        self.target = target
        self.expected_version = expected_version
        self.actual_version = actual_version


async def read_object(connection: asyncpg.Connection[Any], target: ObjectKey) -> ObjectRow | None:
    arguments = (target.scope, target.key) if target.scope else (target.key,)
    predicate = "catalog_key=$1 AND key=$2" if target.scope else "key=$1"
    row = await connection.fetchrow(
        f"SELECT row_version,payload FROM {target.kind.table} WHERE {predicate}", *arguments
    )
    return None if row is None else ObjectRow(row["row_version"], json.loads(row["payload"]))


async def load_registry_document(connection: asyncpg.Connection[Any]) -> dict[str, Any]:
    """Assemble a startup/export document from a consistent database snapshot."""
    settings = await read_object(connection, ObjectKey(ObjectKind.SETTINGS, "settings"))
    if settings is None:
        raise ValueError("object_storage_settings_missing")
    document: dict[str, Any] = dict(settings.payload["values"])
    fields = set(settings.payload["collections"])
    map_entries = await connection.fetch(
        "SELECT e.catalog_key,e.key,e.payload FROM cc_object_catalog_entry AS e"
        " JOIN cc_object_catalog AS c ON c.key=e.catalog_key WHERE c.payload->>'kind'='map'"
    )
    entries = await asyncio.to_thread(_group_entries, map_entries)
    query = " UNION ALL ".join(
        f"SELECT '{field}' AS collection,key,payload,position FROM {kind.table}"
        for field, kind, _ in COLLECTIONS
    )
    rows = await connection.fetch(query + " ORDER BY collection,position,key")
    for field in fields:
        document[field] = []
    for row in rows:
        field = row["collection"]
        payload = json.loads(row["payload"])
        if field == "catalogs" and payload["kind"] == "map":
            payload["entries"] = entries.get(row["key"], {})
        document.setdefault(field, []).append(payload)
    return document


def _group_entries(rows: list[asyncpg.Record]) -> dict[str, dict[str, Any]]:
    entries: dict[str, dict[str, Any]] = {}
    for row in rows:
        entries.setdefault(row["catalog_key"], {})[row["key"]] = json.loads(row["payload"])
    return entries


async def load_catalog_snapshot(
    connection: asyncpg.Connection[Any],
) -> dict[str, dict[str, Any]]:
    """Populate the truth path's managed catalog cache once at startup."""
    rows = await connection.fetch(
        """SELECT h.key,h.payload,
                  COALESCE((
                      SELECT json_object_agg(e.key,e.payload)
                      FROM cc_object_catalog_entry AS e WHERE e.catalog_key=h.key
                  ), '{}'::json) AS entries
           FROM cc_object_catalog_state AS h"""
    )
    return await asyncio.to_thread(_decode_catalog_snapshot, rows)


def _decode_catalog_snapshot(rows: list[asyncpg.Record]) -> dict[str, dict[str, Any]]:
    return {
        row["key"]: {**json.loads(row["payload"]), "entries": json.loads(row["entries"])}
        for row in rows
    }


async def _store(
    connection: asyncpg.Connection[Any], target: ObjectKey, version: int, payload: str | None
) -> None:
    if target.scope:
        if payload is None:
            await connection.execute(
                "DELETE FROM cc_object_catalog_entry WHERE catalog_key=$1 AND key=$2",
                target.scope,
                target.key,
            )
        else:
            await connection.execute(
                "INSERT INTO cc_object_catalog_entry (catalog_key,key,row_version,payload)"
                " VALUES ($1,$2,$3,$4) ON CONFLICT (catalog_key,key) DO UPDATE"
                " SET row_version=EXCLUDED.row_version,payload=EXCLUDED.payload",
                target.scope,
                target.key,
                version,
                payload,
            )
    elif payload is None:
        await connection.execute(f"DELETE FROM {target.kind.table} WHERE key=$1", target.key)
    else:
        await connection.execute(
            f"INSERT INTO {target.kind.table} (key,row_version,payload) VALUES ($1,$2,$3)"
            " ON CONFLICT (key) DO UPDATE"
            " SET row_version=EXCLUDED.row_version,payload=EXCLUDED.payload",
            target.key,
            version,
            payload,
        )


async def apply_object_changes(
    connection: asyncpg.Connection[Any],
    changes: list[ObjectChange],
    *,
    actor: dict[str, Any],
    now: datetime,
) -> int:
    """Apply the sealed plan's row effects, leaving the outer commit to the writer."""
    if not connection.is_in_transaction():
        raise RuntimeError("object_changes_require_writer_transaction")
    if len({change.target for change in changes}) != len(changes):
        raise ValueError("duplicate_object_change")

    # The savepoint keeps the batch atomic if the caller converts a conflict to a receipt.
    async with connection.transaction():
        current = await connection.fetchval(
            "SELECT registry_version FROM cc_object_state WHERE singleton FOR UPDATE"
        )
        if not isinstance(current, int):
            raise RuntimeError("object_storage_not_initialized")
        version = current + 1
        log = []
        actor_json = canonical(actor)
        for change in changes:
            target = change.target
            row = await read_object(connection, target)
            actual = row.version if row is not None else None
            if actual != change.expected_version:
                raise ObjectConflict(target, change.expected_version, actual)
            before = None if row is None else canonical(row.payload)
            after = None if change.delete else canonical(change.payload)
            if before != after:
                await _store(connection, target, version, after)
                log.append(
                    (
                        version,
                        target.kind.value,
                        target.scope,
                        target.key,
                        now,
                        actor_json,
                        before,
                        after,
                    )
                )
        if not log:
            return current
        await connection.executemany(
            "INSERT INTO cc_object_change"
            " (registry_version,kind,scope,key,changed_at,actor,before,after)"
            " VALUES ($1,$2,$3,$4,$5,$6,$7,$8)",
            log,
        )
        await connection.execute(
            "UPDATE cc_object_state SET registry_version=$1 WHERE singleton", version
        )
        return version
