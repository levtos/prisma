"""Automatic b37 checkpoint and offline, transactional restore in the same database."""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
from typing import Any

import asyncpg

from .object_storage import OBJECT_TABLES

LOGGER = logging.getLogger(__name__)
SNAPSHOT_PREFIX = "cc_pre_b38_"
ARCHIVE_PREFIX = "b38_archive:"
RESTORE_RECEIPT = "b38_rollback_receipt"
B37_LAST_MIGRATION = 11
B38_OBJECT_MIGRATION = 12
MIGRATION_STATEMENT_TIMEOUT = 3600

# Fixed to b37's application-owned tables, in foreign-key insertion order.
B37_TABLES = (
    "cc_schema_migrations",
    "cc_meta",
    "publication",
    "runtime_epoch",
    "registry_revision",
    "registry_activation",
    "registry_draft",
    "contract_lifecycle",
    "contract_state_current",
    "contract_state_history",
    "source_observation_current",
    "source_observation_history",
    "node_state",
    "sm_instance",
    "sm_episode",
    "sm_transition",
    "deadline",
    "command_log",
    "history_gap",
    "diagnostic_event",
    "cc_observation_index",
    "cc_observation_rollup",
    "cc_evidence_watermark",
    "service_job",
    "service_state",
    "manual_request",
    "editorial_current",
    "editorial_draft",
    "catalog_content_revision",
    "catalog_entry_revision",
    "catalog_head",
    "catalog_sighting",
    "catalog_request",
    "catalog_import",
    "activation_receipt",
    "draft_continuation",
    "registry_draft_version",
    "title_sync_mapping",
    "cc_work_job",
    "cc_work_artifact",
    "cc_work_plan",
)


def identifier(value: str) -> str:
    return '"' + value.replace('"', '""') + '"'


async def _copy_tables(
    connection: asyncpg.Connection[Any], tables: tuple[str, ...], prefix: str
) -> None:
    for table in tables:
        source = (
            f"SELECT * FROM cc_meta WHERE left(key, {len(ARCHIVE_PREFIX)}) <> '{ARCHIVE_PREFIX}'"
            if table == "cc_meta"
            else f"TABLE {identifier(table)}"
        )
        status = await connection.execute(
            f"CREATE TABLE {identifier(prefix + table)} AS {source}",
            timeout=MIGRATION_STATEMENT_TIMEOUT,
        )
        LOGGER.info("b38_backup_table", extra={"table": table, "rows": int(status.split()[-1])})


async def backup_b37(connection: asyncpg.Connection[Any]) -> None:
    if not connection.is_in_transaction():
        raise RuntimeError("b38_backup_requires_transaction")
    versions = await connection.fetch("SELECT version FROM cc_schema_migrations ORDER BY version")
    if [row["version"] for row in versions] != list(range(1, B37_LAST_MIGRATION + 1)):
        raise ValueError("b38_backup_requires_b37_schema")
    await _copy_tables(connection, B37_TABLES, SNAPSHOT_PREFIX)


async def _restore_rows(connection: asyncpg.Connection[Any], table: str) -> None:
    fields = await connection.fetch(
        "SELECT attname FROM pg_attribute WHERE attrelid=to_regclass($1) AND attnum>0"
        " AND NOT attisdropped AND attgenerated='' ORDER BY attnum",
        table,
    )
    columns = ",".join(identifier(row["attname"]) for row in fields)
    await connection.execute(
        f"INSERT INTO {identifier(table)} ({columns}) OVERRIDING SYSTEM VALUE"
        f" SELECT {columns} FROM {identifier(SNAPSHOT_PREFIX + table)}",
        timeout=MIGRATION_STATEMENT_TIMEOUT,
    )


async def _archive_rows(
    connection: asyncpg.Connection[Any],
    archive: int,
    version: str,
    tables: tuple[str, ...],
    prefix: str = "",
) -> None:
    # b37's setup rejects additional tables and schemas. Keep the archived
    # data under reserved metadata keys so both b37 startup modes can reopen.
    for table in tables:
        key = f"{ARCHIVE_PREFIX}{archive}:{version}:{table}"
        source = identifier(prefix + table)
        fields = await connection.fetch(
            "SELECT attname,format_type(atttypid,atttypmod) AS type FROM pg_attribute"
            " WHERE attrelid=to_regclass($1) AND attnum>0 AND NOT attisdropped ORDER BY attnum",
            prefix + table,
        )
        where = (
            f"WHERE left(src.key, {len(ARCHIVE_PREFIX)}) <> '{ARCHIVE_PREFIX}'"
            if table == "cc_meta"
            else ""
        )
        status = await connection.execute(
            "INSERT INTO pg_temp.b38_recovery_archive (key,value)"
            f" SELECT $1 || ':' || row_number() OVER ()::text,to_jsonb(src) FROM {source} AS src {where}",
            key,
            timeout=MIGRATION_STATEMENT_TIMEOUT,
        )
        await connection.execute(
            "INSERT INTO pg_temp.b38_recovery_archive (key,value) VALUES ($1,$2::jsonb)",
            key,
            json.dumps(
                {"rows": int(status.rsplit(" ", 1)[-1]), "columns": [dict(row) for row in fields]}
            ),
        )


async def restore_b37(
    connection: asyncpg.Connection[Any], *, expected_installation_id: str | None = None
) -> int:
    """Preserve the b38 state, restore the b37 checkpoint and return the archive ID."""
    from .persistence import LOCK_ID

    async with connection.transaction():
        if not await connection.fetchval("SELECT pg_try_advisory_xact_lock($1)", LOCK_ID):
            raise ValueError("b38_restore_writer_running")
        checkpoint = await connection.fetchval(
            "SELECT to_regclass($1)", SNAPSHOT_PREFIX + B37_TABLES[0]
        )
        if not checkpoint and not await connection.fetchval("SELECT to_regclass('cc_meta')"):
            raise ValueError("b38_restore_checkpoint_missing")
        current_identity = await connection.fetchval(
            "SELECT value #>> '{}' FROM cc_meta WHERE key='installation_id'"
        )
        if expected_installation_id is not None and current_identity != expected_installation_id:
            raise ValueError("b38_restore_installation_mismatch")
        ledger = await connection.fetch(
            "SELECT version,checksum FROM cc_schema_migrations ORDER BY version"
        )
        versions = [row["version"] for row in ledger]
        if not checkpoint:
            if versions == list(range(1, B37_LAST_MIGRATION + 1)):
                previous = await connection.fetchval(
                    "SELECT (value->>'archive')::bigint FROM cc_meta WHERE key=$1",
                    RESTORE_RECEIPT,
                )
                if isinstance(previous, int):
                    return previous
            raise ValueError("b38_restore_checkpoint_missing")
        expected = list(range(1, B38_OBJECT_MIGRATION + 1))
        from .persistence import DISPLAY_TABLES, EXTENSION_TABLES, IDENTITY_TABLES

        extra: tuple[str, ...] = ()
        if versions == [*expected, 13, 14, 15]:
            extra = EXTENSION_TABLES + IDENTITY_TABLES + DISPLAY_TABLES
        elif versions == [*expected, 13, 14]:
            extra = EXTENSION_TABLES + IDENTITY_TABLES
        elif versions == [*expected, 13]:
            extra = EXTENSION_TABLES
        elif versions != expected:
            raise ValueError("b38_restore_requires_known_schema")
        saved = await connection.fetch(
            f"SELECT version,checksum FROM {SNAPSHOT_PREFIX}cc_schema_migrations ORDER BY version"
        )
        if saved != ledger[:B37_LAST_MIGRATION]:
            raise ValueError("b38_restore_checkpoint_mismatch")
        saved_identity = await connection.fetchval(
            f"SELECT value #>> '{{}}' FROM {SNAPSHOT_PREFIX}cc_meta WHERE key='installation_id'"
        )
        if saved_identity != current_identity:
            raise ValueError("b38_restore_installation_mismatch")

        archive = await connection.fetchval("SELECT txid_current()")
        if not isinstance(archive, int):
            raise RuntimeError("b38_restore_archive_id_missing")
        await connection.execute(
            "CREATE TEMP TABLE b38_recovery_archive (LIKE cc_meta) ON COMMIT DROP"
        )
        await connection.execute(
            "INSERT INTO pg_temp.b38_recovery_archive SELECT * FROM cc_meta"
            " WHERE left(key, length($1))=$1",
            ARCHIVE_PREFIX,
            timeout=MIGRATION_STATEMENT_TIMEOUT,
        )
        await _archive_rows(connection, archive, "b38", B37_TABLES + OBJECT_TABLES + extra)
        await _archive_rows(connection, archive, "b37", B37_TABLES, SNAPSHOT_PREFIX)
        await connection.execute(
            "TRUNCATE " + ", ".join(B37_TABLES), timeout=MIGRATION_STATEMENT_TIMEOUT
        )
        await connection.execute("DROP INDEX IF EXISTS cc_object_discovered_master")
        await connection.execute(
            "DROP INDEX IF EXISTS cc_object_sighting_search_terms, cc_object_sighting_catalog_identity"
        )
        # The index is copied exactly, including rows whose original trigger would reinsert them.
        await connection.execute(
            "ALTER TABLE source_observation_history DISABLE TRIGGER cc_observation_insert"
        )
        for table in B37_TABLES:
            await _restore_rows(connection, table)
        await connection.execute(
            "ALTER TABLE source_observation_history ENABLE TRIGGER cc_observation_insert"
        )
        await connection.execute(
            "INSERT INTO cc_meta SELECT * FROM pg_temp.b38_recovery_archive ON CONFLICT DO NOTHING",
            timeout=MIGRATION_STATEMENT_TIMEOUT,
        )
        await connection.execute(
            "INSERT INTO cc_meta (key,value) VALUES ($1,jsonb_build_object('archive',$2::bigint))"
            " ON CONFLICT (key) DO UPDATE SET value=EXCLUDED.value",
            RESTORE_RECEIPT,
            archive,
        )
        await connection.execute(
            "DROP TABLE "
            + ", ".join(
                (*extra, *OBJECT_TABLES, *(SNAPSHOT_PREFIX + table for table in B37_TABLES))
            )
        )
        await connection.execute(
            "DROP FUNCTION IF EXISTS public.cc_b38_catalog_sighting_grams(jsonb)"
        )
        await connection.execute(
            "DROP FUNCTION IF EXISTS public.cc_b38_catalog_grams(text), public.cc_b38_catalog_search(jsonb)"
        )
        return archive


async def _restore_from_environment() -> int:
    connection = await asyncpg.connect(timeout=10)
    try:
        return await restore_b37(connection)
    finally:
        await connection.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Restore the automatic Prisma b37 checkpoint.")
    parser.add_argument("--confirm", action="store_true", required=True)
    parser.parse_args()
    if not all(os.environ.get(name) for name in ("PGHOST", "PGDATABASE", "PGUSER")):
        parser.error("set PGHOST, PGDATABASE and PGUSER for the Prisma database")
    try:
        archive_id = asyncio.run(_restore_from_environment())
    except ValueError as error:
        if str(error).startswith("b38_restore_"):
            parser.exit(1, f"{error}\n")
        parser.exit(1, "b38_restore_failed\n")
    except (asyncpg.PostgresError, OSError, TimeoutError) as error:
        parser.exit(1, f"b38_restore_failed ({type(error).__name__})\n")
    print(f"b37_restored archive={archive_id}")


if __name__ == "__main__":
    main()
