"""Give older history rows a real time column while the app keeps writing.

The migration only adds the empty column. This fills it block by block, returns the space
of the replaced row versions as it goes, builds the indexes without blocking writers and
declares the column complete. Every step can be interrupted and picked up again; until a
table is complete, queries keep using the time inside the document.
"""

import logging
from collections.abc import Awaitable, Callable
from time import perf_counter
from typing import Any

import asyncpg

from .errors import failure_details
from .history import CONTRACT_SQL

LOGGER = logging.getLogger(__name__)

HISTORY_TIME_MIGRATION = 16
SOURCE_SQL = "payload->>'source_id'"
CONTRACT_TIME = f"(({CONTRACT_SQL}), at DESC)"
# Equal times are rare, so the key stays out: PostgreSQL sorts the few ties itself.
INDEXES: dict[str, dict[str, str]] = {
    "contract_state_history": {
        "contract_history_time": "(at DESC)",
        "contract_history_contract_time": CONTRACT_TIME,
        "contract_history_sequence": (
            "((payload->>'contract_id'), ((payload->>'publication_seq')::bigint) DESC)"
        ),
    },
    "source_observation_history": {
        "observation_history_time": "(at DESC)",
        "observation_history_source_time": f"(({SOURCE_SQL}), at DESC)",
    },
    **{
        table: {f"{table}_time": "(at DESC)", f"{table}_contract_time": CONTRACT_TIME}
        for table in ("sm_transition", "sm_episode", "deadline", "command_log")
    },
    "history_gap": {"history_gap_time": "(at DESC)"},
    "diagnostic_event": {
        "diagnostic_event_time": "(at DESC)",
        "diagnostic_event_contract_time": CONTRACT_TIME,
    },
}
# Replaced by a smaller index with the same leading columns.
REPLACED_INDEXES = {"contract_state_history": ("contract_history_latest",)}
DROP_DIRECTORY_TRIGGER = (
    "DROP TRIGGER IF EXISTS cc_observation_insert ON source_observation_history"
)
SMALL_BLOCKS = 512  # 4 MiB
BLOCKS = 256  # 2 MiB of table per step, so a row lock lasts milliseconds
VACUUM_SHARE = 20  # give space back after each twentieth of the table
STATEMENT_TIMEOUT = 3600
REST = 2.0  # idle twice as long as the last step worked
RETRY_S = 60.0

Pause = Callable[[], Awaitable[None]]
Sleep = Callable[[float], Awaitable[None]]
Report = Callable[[str, float], None]


async def ready_tables(connection: Any) -> set[str]:
    """Tables whose time column is complete and whose indexes are usable."""
    rows = await connection.fetch(
        "SELECT c.relname AS name, array_agg(i.relname::text) FILTER (WHERE x.indisvalid) AS indexes"
        " FROM pg_class c JOIN pg_attribute a ON a.attrelid=c.oid AND a.attname='at'"
        " AND a.attnotnull AND NOT a.attisdropped"
        " JOIN pg_index x ON x.indrelid=c.oid JOIN pg_class i ON i.oid=x.indexrelid"
        " WHERE c.oid=ANY(SELECT to_regclass(name) FROM unnest($1::text[]) AS name) GROUP BY c.oid",
        list(INDEXES),
    )
    return {row["name"] for row in rows if INDEXES[row["name"]].keys() <= set(row["indexes"] or ())}


async def upgrade_small(connection: Any) -> None:
    """New and small databases are complete before the first query, in one short step."""
    ready = await ready_tables(connection)
    for table, indexes in INDEXES.items():
        blocks = await connection.fetchval(
            "SELECT pg_relation_size(to_regclass($1))/current_setting('block_size')::bigint", table
        )
        if table in ready or blocks > SMALL_BLOCKS:
            continue
        statements = [
            f"UPDATE {table} SET at=public.cc_history_time(payload) WHERE at IS NULL",
            f"ALTER TABLE {table} VALIDATE CONSTRAINT {table}_at_set",
            *(
                f"DROP INDEX IF EXISTS {name}"
                for name in (*indexes, *REPLACED_INDEXES.get(table, ()))
            ),
            *(f"CREATE INDEX {name} ON {table} {columns}" for name, columns in indexes.items()),
            f"ALTER TABLE {table} ALTER COLUMN at SET NOT NULL",
        ]
        if table == "source_observation_history":
            statements.append(DROP_DIRECTORY_TRIGGER)
        async with connection.transaction():
            await connection.execute(";".join(statements), timeout=STATEMENT_TIMEOUT)


async def upgrade_table(connection: Any, table: str, pause: Pause, report: Report) -> None:
    """Fill, index and complete one table. ``connection`` must not be in a transaction."""

    async def run(sql: str, *values: Any) -> str:
        return str(await connection.execute(sql, *values, timeout=STATEMENT_TIMEOUT))

    async def brief(sql: str) -> None:
        """A change of the catalog that must never queue in front of the writer."""
        while True:
            try:
                async with connection.transaction():
                    await connection.execute("SET LOCAL lock_timeout='250ms'")
                    await connection.execute(sql)
                return
            except asyncpg.LockNotAvailableError:
                await pause()

    # Rows written after the migration already carry their time, so the first length suffices.
    blocks = await connection.fetchval(
        "SELECT pg_relation_size(to_regclass($1))/current_setting('block_size')::bigint", table
    )
    since_vacuum = changed = 0
    for start in range(0, blocks, BLOCKS):
        status = await run(
            f"UPDATE {table} SET at=public.cc_history_time(payload) WHERE at IS NULL"
            f" AND ctid>='({start},0)'::tid AND ctid<'({start + BLOCKS},0)'::tid"
        )
        done = int(status.rsplit(" ", 1)[-1])
        changed += done
        since_vacuum += BLOCKS if done else 0
        if since_vacuum * VACUUM_SHARE >= max(blocks, BLOCKS * VACUUM_SHARE):
            await run(f"VACUUM (INDEX_CLEANUP ON, TRUNCATE OFF) {table}")
            since_vacuum = 0
        report("fill", min(1.0, (start + BLOCKS) / blocks))
        await pause()
    report("index", 0.0)
    await run(f"ALTER TABLE {table} VALIDATE CONSTRAINT {table}_at_set")
    for position, (name, columns) in enumerate(INDEXES[table].items(), 1):
        valid = await connection.fetchval(
            "SELECT indisvalid FROM pg_index WHERE indexrelid=to_regclass($1)", name
        )
        if valid is False:  # left behind by an interrupted build
            await run(f"DROP INDEX CONCURRENTLY {name}")
        if not valid:
            await run(f"CREATE INDEX CONCURRENTLY {name} ON {table} {columns}")
        report("index", position / len(INDEXES[table]))
        await pause()
    # Proven by the validated constraint: this changes the catalog and reads no row.
    await brief(f"ALTER TABLE {table} ALTER COLUMN at SET NOT NULL")
    for name in REPLACED_INDEXES.get(table, ()):
        await run(f"DROP INDEX CONCURRENTLY IF EXISTS {name}")
    await run(f"VACUUM (ANALYZE) {table}")
    if table == "source_observation_history":
        # Queries no longer need the separate directory of observations. It stays as it is
        # until its owner clears it; only new rows stop being listed twice.
        await brief(DROP_DIRECTORY_TRIGGER)
    LOGGER.info("history_time_completed", extra={"table": table, "rows": changed})


async def complete_history(
    connect: Callable[[], Awaitable[Any]],
    sleep: Sleep,
    busy: Callable[[], bool],
    report: Callable[[dict[str, Any] | None], None],
) -> None:
    """Complete all tables beside the running app; a lost connection only delays it."""
    while True:
        connection = None
        try:
            connection = await connect()
            ready = await ready_tables(connection)
            for table in (name for name in INDEXES if name not in ready):
                worked_since = perf_counter()

                async def pause() -> None:
                    nonlocal worked_since
                    await sleep(max(0.02, (perf_counter() - worked_since) * REST))
                    while busy():
                        await sleep(5)
                    worked_since = perf_counter()

                def progress(step: str, share: float, table: str = table) -> None:
                    report({"table": table, "step": step, "percent": round(share * 100)})

                LOGGER.info("history_time_started", extra={"table": table})
                await upgrade_table(connection, table, pause, progress)
            report(None)
            return
        except (TimeoutError, asyncpg.PostgresError, asyncpg.InterfaceError, OSError) as error:
            LOGGER.warning("history_time_retry", extra=failure_details(error))
            await sleep(RETRY_S)
        finally:
            if connection is not None:
                connection.terminate()
