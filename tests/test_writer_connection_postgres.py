"""One connection carries one statement: every user of the writer waits for its turn (#338)."""

import asyncio
import logging

import asyncpg
import pytest

from core_contracts.clock import FakeClock, SystemClock
from core_contracts.errors import interface_text
from core_contracts.history import HistoryQuery
from core_contracts.retention import RetentionPolicy

from .load.household import START, build, closed, opened
from .test_postgres import database  # noqa: F401

pytestmark = pytest.mark.postgres
rest = SystemClock().sleep


@pytest.fixture
async def household(database):  # noqa: F811
    clock = FakeClock(START)
    await build(database, clock, 20, 12)
    runtime, store = await opened(database, clock)
    yield runtime, store, clock
    await closed(runtime, store)


async def test_an_idle_tick_waits_for_background_work(household, caplog):
    """The look at the writer lock, clean-ups and retention at once never break off."""
    runtime, store, clock = household
    policy = RetentionPolicy(raw_days=7, rollup_days=30)

    async def sleep(_seconds):
        await rest(0)

    async def background():
        for _ in range(8):
            await store.complete_history(sleep, lambda: False)

    async def retention():
        for _ in range(8):
            await store.maintain_history(runtime.state, clock.now_utc(), policy)

    async def ticks():
        for _ in range(40):
            await runtime.submit("tick")

    async def metadata():
        for number in range(30):
            await store.put_metadata("synthetic", {"number": number})
            assert (await store.metadata("synthetic"))["number"] <= number

    async def loads():
        for _ in range(4):
            await store.load()

    with caplog.at_level(logging.WARNING):
        await asyncio.wait_for(
            asyncio.gather(background(), retention(), ticks(), metadata(), loads()), 60
        )
    assert runtime.persistence
    assert not [row for row in caplog.records if row.msg == "history_gap"]
    page = await store.history("history_gap", HistoryQuery(limit=200))
    assert "db_outage" not in {row["reason"] for row in page["items"]}


async def test_a_commit_uses_the_connection_it_already_holds(household):
    runtime, store, _ = household
    await asyncio.wait_for(store.commit(runtime.state.clone()), 10)
    assert not store._mutex.locked()


async def test_two_statements_at_once_are_named_without_their_contents(household):
    _, store, _ = household
    running = asyncio.create_task(store.writer.execute("SELECT pg_sleep(0.2)"))
    await rest(0.05)
    with pytest.raises(asyncpg.InterfaceError) as caught:
        await store.writer.fetchval("SELECT 'private'")
    await running
    assert interface_text(caught.value) == "another operation is in progress"
    secret = asyncpg.InterfaceError("invalid input for query argument $1: 'private title'")
    assert interface_text(secret) == "unlisted"
    assert interface_text(ValueError("private")) is None
