"""One-time, loss-checked conversion from the active b37 documents."""

from __future__ import annotations

import hashlib
import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import asyncpg

from .b38_backup import B38_OBJECT_MIGRATION, MIGRATION_STATEMENT_TIMEOUT, backup_b37
from .model import canonical, checksum
from .object_storage import DEFAULT_CHANGE_RETENTION_DAYS, ObjectKind

LOGGER = logging.getLogger(__name__)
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


@dataclass(frozen=True)
class MigrationResult:
    active_revision: int
    counts: dict[str, int]
    archived_drafts: tuple[tuple[str, int | None], ...]


def _key(item: dict[str, Any], fields: tuple[str, ...]) -> str:
    if len(fields) == 1:
        return str(item[fields[0]])
    return checksum([item[field] for field in fields])


async def _verify_rows(
    connection: asyncpg.Connection[Any],
    table: str,
    expected: dict[str, str],
    *,
    catalog_key: str | None = None,
) -> None:
    query = f"SELECT key,payload FROM {table}"
    rows = (
        await connection.fetch(query, timeout=MIGRATION_STATEMENT_TIMEOUT)
        if catalog_key is None
        else await connection.fetch(
            query + " WHERE catalog_key=$1", catalog_key, timeout=MIGRATION_STATEMENT_TIMEOUT
        )
    )
    if len(rows) != len(expected) or any(
        expected.get(row["key"]) != checksum(json.loads(row["payload"])) for row in rows
    ):
        raise ValueError("object_migration_integrity_failure")


async def _copy_entries(
    connection: asyncpg.Connection[Any],
    catalog_key: str,
    entries: dict[str, Any],
    version: int,
) -> int:
    if entries:
        await connection.executemany(
            "INSERT INTO cc_object_catalog_entry (catalog_key,key,row_version,payload)"
            " VALUES ($1,$2,$3,$4)",
            [(catalog_key, key, version, canonical(payload)) for key, payload in entries.items()],
            timeout=MIGRATION_STATEMENT_TIMEOUT,
        )
    await _verify_rows(
        connection,
        ObjectKind.CATALOG_ENTRY.table,
        {key: checksum(payload) for key, payload in entries.items()},
        catalog_key=catalog_key,
    )
    return len(entries)


async def _copy_configuration(
    connection: asyncpg.Connection[Any], config: dict[str, Any], revision: int
) -> dict[str, int]:
    counts = dict.fromkeys((kind.value for kind in ObjectKind), 0)
    remaining = dict(config)
    collections = []
    for field, kind, fields in COLLECTIONS:
        if field in remaining:
            collections.append(field)
        rows = []
        expected = {}
        for position, source in enumerate(remaining.pop(field, ())):
            key = _key(source, fields)
            payload = dict(source)
            if kind == ObjectKind.CATALOG and source["kind"] == "map":
                counts[ObjectKind.CATALOG_ENTRY] += await _copy_entries(
                    connection, key, payload.pop("entries"), revision
                )
            rows.append((key, revision, position, canonical(payload)))
            expected[key] = checksum(payload)
        if rows:
            await connection.executemany(
                f"INSERT INTO {kind.table} (key,row_version,position,payload) VALUES ($1,$2,$3,$4)",
                rows,
                timeout=MIGRATION_STATEMENT_TIMEOUT,
            )
        await _verify_rows(connection, kind.table, expected)
        counts[kind] = len(rows)
        LOGGER.info("b38_migrate_objects", extra={"object_kind": kind.value, "rows": len(rows)})
    settings = {
        "values": remaining,
        "collections": collections,
        "change_retention_days": DEFAULT_CHANGE_RETENTION_DAYS,
    }
    await connection.execute(
        "INSERT INTO cc_object_settings (key,row_version,payload) VALUES ('settings',$1,$2)",
        revision,
        canonical(settings),
    )
    await _verify_rows(connection, ObjectKind.SETTINGS.table, {"settings": checksum(settings)})
    counts[ObjectKind.SETTINGS] = 1
    return counts


async def _copy_catalog_heads(connection: asyncpg.Connection[Any], revision: int) -> int:
    count = 0
    expected = {}
    async for row in connection.cursor("SELECT key,payload FROM catalog_head", prefetch=1):
        key = row["key"]
        header = json.loads(row["payload"])
        entries = header.pop("entries")
        copied = await _copy_entries(connection, key, entries, revision)
        count += copied
        await connection.execute(
            "INSERT INTO cc_object_catalog_state (key,payload) VALUES ($1,$2)",
            key,
            canonical(header),
        )
        expected[key] = checksum(header)
        LOGGER.info("b38_migrate_catalog_entries", extra={"rows": copied})
    await _verify_rows(connection, "cc_object_catalog_state", expected)
    return count


async def prepare_object_storage(
    connection: asyncpg.Connection[Any], schema: Path
) -> MigrationResult | None:
    """Build b38 storage at cutover, with the old writer already excluded."""
    sql = schema.read_text(encoding="utf-8").replace("\r\n", "\n")
    digest = hashlib.sha256(sql.encode()).hexdigest()
    async with connection.transaction(isolation="repeatable_read"):
        from .persistence import LOCK_ID

        if not await connection.fetchval("SELECT pg_try_advisory_xact_lock($1)", LOCK_ID):
            raise ValueError("object_migration_writer_running")
        applied = await connection.fetchval(
            "SELECT checksum FROM cc_schema_migrations WHERE version=$1", B38_OBJECT_MIGRATION
        )
        if applied is not None:
            if applied != digest:
                raise ValueError("migration_checksum_mismatch")
            return None

        LOGGER.info("b38_migration_started")
        # A fresh database has neither a prior application state nor a rollback target.
        runtime = await connection.fetchval("SELECT value FROM cc_meta WHERE key='runtime'")
        if runtime is not None:
            await backup_b37(connection)
        revision = json.loads(runtime)["active_revision"] if runtime is not None else 0
        raw = await connection.fetchval(
            "SELECT payload FROM registry_revision WHERE key=$1", str(revision)
        )
        if raw is None and revision:
            raise ValueError("object_migration_active_revision_missing")
        config = {} if raw is None else json.loads(raw)["config"]

        await connection.execute(sql)
        counts = await _copy_configuration(connection, config, revision)
        counts[ObjectKind.CATALOG_ENTRY] += await _copy_catalog_heads(connection, revision)
        await connection.execute(
            "INSERT INTO cc_object_state (registry_version) VALUES ($1)", revision
        )
        await connection.execute(
            "INSERT INTO cc_schema_migrations VALUES ($1,$2)", B38_OBJECT_MIGRATION, digest
        )
        archived = await connection.fetch(
            "UPDATE registry_draft"
            " SET payload=jsonb_set(payload,'{lifecycle}','\"archived\"')"
            " WHERE COALESCE(payload->>'lifecycle','open')='open'"
            " RETURNING key,payload->>'base_revision' AS base_revision"
        )
        drafts = tuple(
            sorted(
                (
                    row["key"],
                    int(row["base_revision"]) if row["base_revision"] is not None else None,
                )
                for row in archived
            )
        )
        LOGGER.info(
            "b38_migration_verified", extra={"revision": revision, "rows": sum(counts.values())}
        )
        for draft_id, base_version in drafts:
            LOGGER.info(
                "b38_draft_archived", extra={"draft_id": draft_id, "revision": base_version}
            )
    return MigrationResult(revision, counts, drafts)
