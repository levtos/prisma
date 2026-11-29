"""Automatic b37 checkpoint and offline, transactional restore in the same database."""

from __future__ import annotations

import argparse
import asyncio
import logging
import os
from typing import Any

import asyncpg

from .object_storage import OBJECT_TABLES

LOGGER = logging.getLogger(__name__)
SNAPSHOT_PREFIX = "cc_pre_b38_"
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
        status = await connection.execute(
            f"CREATE TABLE {identifier(prefix + table)} AS TABLE {identifier(table)}",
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


async def restore_b37(connection: asyncpg.Connection[Any]) -> int:
    """Preserve the b38 state, restore the b37 checkpoint and return the archive ID."""
    from .persistence import LOCK_ID

    async with connection.transaction():
        if not await connection.fetchval("SELECT pg_try_advisory_xact_lock($1)", LOCK_ID):
            raise ValueError("b38_restore_writer_running")
        if not await connection.fetchval("SELECT to_regclass($1)", SNAPSHOT_PREFIX + B37_TABLES[0]):
            raise ValueError("b38_restore_checkpoint_missing")
        ledger = await connection.fetch(
            "SELECT version,checksum FROM cc_schema_migrations ORDER BY version"
        )
        expected = list(range(1, B38_OBJECT_MIGRATION + 1))
        if [row["version"] for row in ledger] != expected:
            raise ValueError("b38_restore_requires_known_schema")
        saved = await connection.fetch(
            f"SELECT version,checksum FROM {SNAPSHOT_PREFIX}cc_schema_migrations ORDER BY version"
        )
        if saved != ledger[:B37_LAST_MIGRATION]:
            raise ValueError("b38_restore_checkpoint_mismatch")

        archive = await connection.fetchval("SELECT txid_current()")
        if not isinstance(archive, int):
            raise RuntimeError("b38_restore_archive_id_missing")
        await _copy_tables(connection, B37_TABLES + OBJECT_TABLES, f"cc_b38_{archive}_")
        await connection.execute(
            "TRUNCATE " + ", ".join(B37_TABLES), timeout=MIGRATION_STATEMENT_TIMEOUT
        )
        await connection.execute("DROP INDEX IF EXISTS cc_object_discovered_master")
        # The index is copied exactly, including rows whose original trigger would reinsert them.
        await connection.execute(
            "ALTER TABLE source_observation_history DISABLE TRIGGER cc_observation_insert"
        )
        for table in B37_TABLES:
            await _restore_rows(connection, table)
        await connection.execute(
            "ALTER TABLE source_observation_history ENABLE TRIGGER cc_observation_insert"
        )
        await connection.execute("DROP TABLE " + ", ".join(OBJECT_TABLES))
        for table in B37_TABLES:
            await connection.execute(
                f"ALTER TABLE {identifier(SNAPSHOT_PREFIX + table)}"
                f" RENAME TO {identifier(f'cc_b37_{archive}_' + table)}"
            )
        return archive


async def _restore_from_environment() -> int:
    connection = await asyncpg.connect(timeout=10)
    try:
        return await restore_b37(connection)
    finally:
        await connection.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Restore the automatic Wuschel b37 checkpoint.")
    parser.add_argument("--confirm", action="store_true", required=True)
    parser.parse_args()
    if not all(os.environ.get(name) for name in ("PGHOST", "PGDATABASE", "PGUSER")):
        parser.error("set PGHOST, PGDATABASE and PGUSER for the Wuschel database")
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
