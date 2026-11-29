"""Versioned configuration rows and transactional writes for ADR 0035."""

from __future__ import annotations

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
