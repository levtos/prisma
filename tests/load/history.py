"""Update and clean a large history while a writer keeps going; time its pages throughout."""

import asyncio
import json
import os
import statistics
from datetime import UTC, datetime, timedelta
from time import perf_counter

import asyncpg

from core_contracts.history import HistoryQuery
from core_contracts.history_care import SHORT, copies
from core_contracts.history_upgrade import INDEXES, ready_tables
from core_contracts.model import canonical
from core_contracts.persistence import PostgresStore

from .household import MIGRATIONS, database, progress

BEFORE = 15
CONTRACTS = 60
START = datetime(2026, 1, 1, tzinfo=UTC)
STEP_S = 2
WRITE_EVERY_S = 0.1

STAMP = "to_char(ts AT TIME ZONE 'UTC','YYYY-MM-DD\"T\"HH24:MI:SS\"Z\"')"
EVIDENCE = (
    "(SELECT jsonb_agg('v2:installation:epoch:binding.' || n || ':' || (seq-n) || ':'"
    " || md5((seq+n)::text)) FROM generate_series(1,6) AS n)"
)
# Seven of eight answers repeat the one before, as in a real household.
CONTRACT_ROWS = f"""INSERT INTO contract_state_history
SELECT seq || ':contract.' || seq%{CONTRACTS}, jsonb_build_object(
  'contract_id','contract.' || seq%{CONTRACTS},'publication_seq',seq,'epoch_id','e',
  'type',jsonb_build_object('id','load.type','version',1),'registry_revision',3,
  'computed_at',{STAMP},'published_at',{STAMP},'state_machine',NULL,
  'fields',jsonb_build_object('value',jsonb_build_object('status','valid','quality','healthy',
    'reasons','[]'::jsonb,'value',seq/({CONTRACTS}*8),'measured_at',{STAMP},'since_at',{STAMP},
    'evidence',{EVIDENCE}),'other',jsonb_build_object('status','valid','quality','healthy',
    'reasons','[]'::jsonb,'value','steady','measured_at',{STAMP},'since_at',{STAMP},
    'evidence',{EVIDENCE})))
FROM (SELECT seq,$3::timestamptz+seq*interval '{STEP_S} seconds' AS ts
      FROM generate_series($1::int,$2::int) AS seq) AS numbers"""
OBSERVATION_ROWS = f"""INSERT INTO source_observation_history
SELECT 'v2:installation:epoch:binding.' || seq%200 || ':' || seq || ':x', jsonb_build_object(
  'source_id','source.' || seq%200,'binding_id','binding.' || seq%200,'value_raw',seq%1000,
  'received_at',{STAMP},'observed_at',{STAMP},'ingest_seq',seq,'availability','online',
  'epoch_id','epoch','registry_revision',3,'transport','synthetic')
FROM (SELECT seq,$3::timestamptz+seq*interval '{STEP_S} seconds' AS ts
      FROM generate_series($1::int,$2::int) AS seq) AS numbers"""

PAGES = {
    "contracts": ("contract_state_history", {}),
    "one_contract": ("contract_state_history", {"contract_id": "contract.7"}),
    "one_contract_older": ("contract_state_history", {"contract_id": "contract.7", "until": START}),
    "observations": ("source_observation_history", {}),
    "one_source": ("source_observation_history", {"source_id": "source.7"}),
}


class Older(PostgresStore):
    """The app as it was before the time column."""

    def migration_files(self):
        return {k: v for k, v in super().migration_files().items() if k <= BEFORE}


async def fill(dsn: str, sql: str, rows: int) -> None:
    async def part(first: int, last: int) -> None:
        connection = await asyncpg.connect(dsn, ssl=False)
        try:
            await connection.execute("SET synchronous_commit=off")
            await connection.execute(sql, first, last, START, timeout=7200)
        finally:
            await connection.close()

    size = 100_000
    gate = asyncio.Semaphore(min(4, os.cpu_count() or 1))

    async def gated(first: int) -> None:
        async with gate:
            await part(first, min(rows, first + size - 1))

    async with asyncio.TaskGroup() as group:
        for first in range(1, rows + 1, size):
            group.create_task(gated(first))


async def pages(store: PostgresStore, rows: int) -> dict:
    result = {}
    for name, (table, query) in PAGES.items():
        if "until" in query:
            query = {**query, "until": START + timedelta(seconds=rows * STEP_S / 2)}
        took = []
        for _ in range(5):
            at = perf_counter()
            page = await store.history(table, HistoryQuery(limit=100, **query))
            took.append((perf_counter() - at) * 1000)
            assert page["items"], name
        result[name] = {
            "median_ms": round(statistics.median(took), 1),
            "first": page["items"][0]["id"],
            "last": page["items"][-1]["id"],
        }
    return result


async def sizes(connection) -> dict:
    rows = await connection.fetch(
        "SELECT relname AS name,pg_table_size(oid) AS data,pg_indexes_size(oid) AS indexes"
        " FROM pg_class WHERE relname=ANY($1::text[])",
        ["contract_state_history", SHORT, "source_observation_history", "cc_observation_index"],
    )
    return {
        row["name"]: {
            "table_mb": round(row["data"] / 1e6),
            "index_mb": round(row["indexes"] / 1e6),
        }
        for row in rows
    }


def pauses(writes: list[float]) -> dict:
    ordered = sorted(writes)
    return {
        "count": len(ordered),
        "median_ms": round(ordered[len(ordered) // 2], 1),
        "p99_ms": round(ordered[len(ordered) * 99 // 100], 1),
        "longest_ms": round(ordered[-1], 1),
    }


async def clean(store: PostgresStore, now: datetime, writes: list[float]) -> dict:
    """Both clean-ups as the owner starts them, with a copy of the stock to prove first."""
    care, results = store.care, {}
    care.now = lambda: now
    task = asyncio.create_task(store.complete_history(asyncio.sleep, lambda: False))
    try:
        while not care.active:
            await asyncio.sleep(0.1)
        for kind in ("copies", "duplicates"):
            for action, wanted in (("preview", "ready"), ("start", "done")):
                before, at = len(writes), perf_counter()
                body = {
                    "preview_at": care.entries.get(kind, {}).get("preview", {}).get("at"),
                    "backup_confirmed": True,
                    "space_confirmed": True,
                }
                await care.request(kind, action, body)
                while (entry := care.entries[kind])["state"] in {"checking", "running"}:
                    await asyncio.sleep(0.2)
                assert entry["state"] == wanted, entry
                results[f"{kind}_{action}"] = {
                    "seconds": round(perf_counter() - at),
                    "writes": pauses(writes[before:]),
                    **entry.get("preview", entry.get("result", {})),
                }
                progress(f"  {kind} {action}", results[f"{kind}_{action}"])
        assert not await copies(store.pool)
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
    return results


async def hurry(_: float) -> None:
    await asyncio.sleep(0)


async def run(rows: int, results: dict, *, paced: bool = True) -> None:
    observations = rows * 44 // 100
    async with database() as dsn:
        store = Older(dsn, MIGRATIONS, tls=False, object_storage=True)
        await store.open()
        try:
            progress(f"history: {rows} contract rows, {observations} observations")
            at = perf_counter()
            await fill(dsn, CONTRACT_ROWS, rows)
            await fill(dsn, OBSERVATION_ROWS, observations)
            await store.writer.execute("VACUUM ANALYZE", timeout=3600)
            progress(f"  filled in {perf_counter() - at:.0f} s")
            results.update(rows=rows, before=await pages(store, rows))
            results["sizes_before"] = await sizes(store.writer)
            progress("  before", {k: v["median_ms"] for k, v in results["before"].items()})
        finally:
            await store.close()

        store = PostgresStore(dsn, MIGRATIONS, tls=False, object_storage=True)
        at = perf_counter()
        await store.open()
        results["update_blocks_start_ms"] = round((perf_counter() - at) * 1000)
        writes: list[float] = []
        reads: list[float] = []
        finished = asyncio.Event()

        async def writer() -> None:
            number = rows
            while not finished.is_set():
                number += 1
                document = {
                    "contract_id": "contract.new",
                    "publication_seq": number,
                    "published_at": "2025-01-01T00:00:00Z",
                }
                at = perf_counter()
                async with store.writer.transaction():
                    await store.writer.execute(
                        "INSERT INTO contract_state_history(key,payload) VALUES ($1,$2::jsonb)",
                        f"{number}:contract.new",
                        canonical(document),
                    )
                    await store.writer.execute(
                        "INSERT INTO source_observation_history(key,payload) VALUES ($1,$2::jsonb)",
                        f"new:{number}",
                        canonical({"source_id": "new", "received_at": "2025-01-01T00:00:00Z"}),
                    )
                writes.append((perf_counter() - at) * 1000)
                await asyncio.sleep(WRITE_EVERY_S)

        async def reader() -> None:
            while not finished.is_set():
                at = perf_counter()
                await store.history("contract_state_history", HistoryQuery(limit=100))
                reads.append((perf_counter() - at) * 1000)
                await asyncio.sleep(5)

        async def show() -> None:
            while not finished.is_set():
                progress(
                    "  ",
                    json.dumps(store.history_progress),
                    f"slowest write {max(writes, default=0):.0f} ms",
                )
                await asyncio.sleep(20)

        try:
            async with asyncio.TaskGroup() as group:
                for task in (writer, reader, show):
                    group.create_task(task())
                at = perf_counter()
                await asyncio.sleep(1)
                await store.complete_history(asyncio.sleep if paced else hurry, lambda: False)
                results["background_s"] = round(perf_counter() - at)
                results["writes"] = pauses(writes)
                results["sizes_updated"] = await sizes(store.writer)
                results["updated"] = await pages(store, rows)
                await store.pool.execute(
                    "CREATE TABLE cc_pre_b38_contract_state_history AS SELECT key,payload"
                    " FROM contract_state_history",
                    timeout=3600,
                )
                results["clean"] = await clean(
                    store, START + timedelta(seconds=rows * STEP_S), writes
                )
                finished.set()
            assert await ready_tables(store.writer) == set(INDEXES)
            results["page_during_update_longest_ms"] = round(max(reads), 1)
            results["after"] = await pages(store, rows)
            results["sizes_after"] = await sizes(store.writer)
            for name, page in results["before"].items():
                found = results["updated"][name]
                assert (page["first"], page["last"]) == (found["first"], found["last"]), name
        finally:
            finished.set()
            await store.close()
