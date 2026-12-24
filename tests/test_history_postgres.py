"""Stored history: same answers as before, whatever its form, age or size."""

import json
from datetime import timedelta

import asyncpg
import pytest

from core_contracts import history_upgrade, persistence
from core_contracts.clock import FakeClock
from core_contracts.history import HISTORY_TABLES, HistoryQuery, timestamp
from core_contracts.history_upgrade import INDEXES, ready_tables, upgrade_table
from core_contracts.model import canonical
from core_contracts.persistence import PostgresStore

from .load.household import MIGRATIONS, START, build, closed, opened, report_minutes
from .test_postgres import database  # noqa: F401

pytestmark = pytest.mark.postgres


async def nothing():
    pass


async def everything(store, table, **query):
    """All pages of one query, small enough that page borders fall between equal times."""
    items, cursor = [], None
    while True:
        page = await store.history(table, HistoryQuery(limit=7, cursor=cursor, **query))
        items += page["items"]
        cursor = page["next_cursor"]
        if cursor is None:
            return items


async def test_confirmations_are_read_as_the_rows_that_were_published(database, monkeypatch):  # noqa: F811
    published = {}
    original = persistence.shorten_history

    def recorded(changes, bases):
        published.update(changes.upserts.get("contract_state_history", {}))
        return original(changes, bases)

    monkeypatch.setattr(persistence, "shorten_history", recorded)
    clock = FakeClock(START)
    await build(database, clock, 20, 12)
    runtime, store = await opened(database, clock)
    try:
        for number in range(6):
            clock.advance(5)
            await report_minutes(runtime, 2 if number != 3 else 4, number + 2)
        stored = await store.writer.fetch("SELECT key,payload FROM contract_state_history")
        full = {row["key"] for row in stored}
        short = await store.writer.fetchval("SELECT count(*) FROM contract_confirmation")
        assert short > 20
        assert len(published.keys() - full) == short

        def same(rows, expected):
            assert [canonical(row) for row in rows] == [canonical(row) for row in expected]

        documents = {row["key"]: json.loads(row["payload"]) for row in stored} | published
        ordered = sorted(
            documents.items(), key=lambda pair: (timestamp(pair[1]), pair[0]), reverse=True
        )
        same(
            await everything(store, "contract_state_history"),
            [{"id": key, **row} for key, row in ordered],
        )
        one = "load.consumer"
        mine = [(key, row) for key, row in ordered if row["contract_id"] == one]
        assert any(key not in full for key, _ in mine)
        since, until = timestamp(mine[-2][1]), timestamp(mine[1][1])
        same(
            await everything(
                store, "contract_state_history", contract_id=one, since=since, until=until
            ),
            [{"id": k, **row} for k, row in mine if since <= timestamp(row) <= until],
        )
        by_sequence = sorted((row for _, row in mine), key=lambda row: row["publication_seq"])
        same(await store.rows("contract_state_history", contract_id=one), by_sequence[::-1])
        same(
            await store.replay_page(one, START, 3, by_sequence[-1]["publication_seq"]),
            [row for row in by_sequence if row["publication_seq"] > 3],
        )
        assert await store.replay_evidence([*documents, "missing"], contracts=True) == documents
        for key in list(published)[-3:]:
            assert await store.get("contract_state_history", key) == published[key]
    finally:
        await closed(runtime, store)


def older(monkeypatch):
    """The schema as it was before the time column."""
    original = PostgresStore.migration_files
    monkeypatch.setattr(
        PostgresStore,
        "migration_files",
        lambda self: {k: v for k, v in original(self).items() if k < 16},
    )
    return lambda: monkeypatch.setattr(PostgresStore, "migration_files", original)


async def seed(connection, rows):
    """Synthetic history; every tenth pair shares its time."""
    await connection.execute(
        """INSERT INTO contract_state_history
           SELECT seq || ':c' || seq%7, jsonb_build_object(
               'contract_id','c' || seq%7,'publication_seq',seq,'epoch_id','e',
               'published_at',to_char(ts AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS"Z"'),
               'computed_at',to_char(ts AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS"Z"'),
               'fields',jsonb_build_object('value',jsonb_build_object('value',seq,'note',repeat(md5(seq::text),8))))
           FROM (SELECT seq,'2026-01-01T00:00:00Z'::timestamptz+(seq-seq%2)*interval '1 second' AS ts
                 FROM generate_series(1,$1::int) AS seq) AS rows""",
        rows,
        timeout=300,
    )
    await connection.execute(
        """INSERT INTO source_observation_history
           SELECT 'v2:i:e:b:' || seq || ':x', jsonb_build_object('source_id','s' || seq%5,
               'received_at',to_char(('2026-01-01T00:00:00Z'::timestamptz+seq*interval '1 second')
                   AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS"Z"'),'value_raw',seq)
           FROM generate_series(1,$1::int) AS seq""",
        rows,
        timeout=300,
    )
    for number, name in enumerate(("sm_episode", "deadline")):
        await connection.execute(
            f"INSERT INTO {name} VALUES ('old',$1::jsonb),('new',$2::jsonb)",
            canonical({"episode_id": "ep", "created_at": "2026-01-02T00:00:00Z"}),
            canonical(
                {"contract_id": "c1", "episode_id": "x", "created_at": "2026-01-03T00:00:00Z"}
            ),
        )
    await connection.execute(
        "INSERT INTO sm_transition VALUES ('t',$1::jsonb)",
        canonical({"contract_id": "c1", "episode_id": "ep", "at": "2026-01-02T00:00:00Z"}),
    )


QUERIES = (
    ("contract_state_history", {"since": START - timedelta(hours=11, minutes=50)}),
    ("contract_state_history", {"contract_id": "c3", "until": START - timedelta(hours=11)}),
    ("source_observation_history", {"source_id": "s2", "until": START - timedelta(hours=11)}),
    ("sm_episode", {"contract_id": "c1"}),
    ("deadline", {"contract_id": "c1"}),
    ("sm_transition", {}),
)


async def test_older_rows_get_their_time_in_steps_and_every_page_stays_the_same(
    database,  # noqa: F811
    monkeypatch,
):
    newest = older(monkeypatch)
    store = PostgresStore(database, MIGRATIONS, tls=False, object_storage=True)
    await store.open()
    await seed(store.writer, 700)
    before = [await everything(store, table, **query) for table, query in QUERIES]
    assert all(before) and len(before[3]) == len(before[4]) == 2
    await store.close()

    newest()
    monkeypatch.setattr(history_upgrade, "SMALL_BLOCKS", -1)
    monkeypatch.setattr(history_upgrade, "BLOCKS", 4)
    store = PostgresStore(database, MIGRATIONS, tls=False, object_storage=True)
    await store.open()
    helper = await asyncpg.connect(database, ssl=False)
    try:
        assert not await ready_tables(helper)
        steps = 0

        async def interrupted():
            nonlocal steps
            steps += 1
            if steps == 5:
                raise ConnectionError

        with pytest.raises(ConnectionError):
            await upgrade_table(helper, "contract_state_history", interrupted, lambda *_: None)
        missing = "SELECT count(*) FROM contract_state_history WHERE at IS NULL"
        assert 0 < await helper.fetchval(missing) < 700
        # Half done, the answers do not change; new rows already carry their time.
        assert [await everything(store, t, **q) for t, q in QUERIES] == before
        left = await helper.fetchval(missing)
        await helper.execute(
            "INSERT INTO contract_state_history VALUES ('900:late',$1::jsonb)",
            canonical({"contract_id": "late", "published_at": "2025-01-01T00:00:00Z"}),
        )
        assert await helper.fetchval(missing) == left

        await helper.execute(  # an aborted concurrent build leaves an invalid index
            "CREATE INDEX contract_history_time ON contract_state_history (at DESC)"
        )
        await helper.execute(
            "UPDATE pg_index SET indisvalid=false WHERE indexrelid='contract_history_time'::regclass"
        )
        for table in INDEXES:
            await upgrade_table(helper, table, nothing, lambda *_: None)
        assert await ready_tables(helper) == set(INDEXES)
        assert await helper.fetchval(missing) == 0
        assert [await everything(store, t, **q) for t, q in QUERIES] == before
        assert await store._timed("contract_state_history")
        assert await helper.fetchval("SELECT count(*) FROM cc_observation_index") == 700
    finally:
        await helper.close()
        await store.close()


async def test_a_page_reads_the_index_and_not_the_stock(database):  # noqa: F811
    store = PostgresStore(database, MIGRATIONS, tls=False, object_storage=True)
    await store.open()
    seen = []

    async def blocks(table, query):
        captured = {}

        class Recorder:
            async def fetch(self, sql, *values):
                captured.setdefault("page", (sql, values))
                return await store.writer.fetch(sql, *values)

            fetchval = staticmethod(store.writer.fetchval)

        pool, store.pool = store.pool, Recorder()
        try:
            await store.history(table, HistoryQuery(limit=100, **query))
        finally:
            store.pool = pool
        sql, values = captured["page"]
        plan = json.loads(
            await store.writer.fetchval(f"EXPLAIN (ANALYZE,BUFFERS,FORMAT JSON) {sql}", *values)
        )[0]["Plan"]
        assert "Seq Scan" not in json.dumps(
            [node for node in walk(plan) if node.get("Relation Name") == table]
        ), (table, query)
        return plan["Shared Hit Blocks"] + plan["Shared Read Blocks"]

    def walk(node):
        yield {k: v for k, v in node.items() if k != "Plans"}
        for child in node.get("Plans", ()):
            yield from walk(child)

    try:
        assert await ready_tables(store.writer) == set(INDEXES)
        for rows in (2000, 20000):
            await store.writer.execute("TRUNCATE contract_state_history, sm_episode, deadline")
            await store.writer.execute("TRUNCATE sm_transition")
            await store.writer.execute("TRUNCATE source_observation_history CASCADE")
            await seed(store.writer, rows)
            await store.writer.execute("ANALYZE")
            seen.append(
                [
                    await blocks("contract_state_history", {}),
                    await blocks("contract_state_history", {"contract_id": "c3"}),
                    await blocks("source_observation_history", {}),
                    await blocks("source_observation_history", {"source_id": "s2"}),
                ]
            )
        small, large = seen
        # Ten times the rows may cost another index level or two, not ten times the pages.
        assert all(b <= a + 40 for a, b in zip(small, large, strict=True)), seen
    finally:
        await store.close()


def test_every_unbounded_history_has_a_time_index():
    assert set(HISTORY_TABLES.values()) - INDEXES.keys() == {
        "registry_revision",
        "registry_activation",
    }
