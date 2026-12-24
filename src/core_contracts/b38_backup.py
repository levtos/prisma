"""Copy of the b37 tables, taken once before their conversion to rows."""

from __future__ import annotations

import logging
from typing import Any

import asyncpg

LOGGER = logging.getLogger(__name__)
SNAPSHOT_PREFIX = "cc_pre_b38_"
ARCHIVE_PREFIX = "b38_archive:"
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
