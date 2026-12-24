"""A database lost while a report is being read must not lose the report silently."""

import asyncpg
import pytest

from .test_runtime import obs
from .test_toolbox_matrix import answer, install


def report(runtime, roles, value, sequence):
    return obs(runtime, value).model_copy(
        update={
            "binding_id": "binding." + roles["minutes"].removeprefix("source."),
            "source_id": roles["minutes"],
            "ingest_seq": sequence,
        }
    )


@pytest.mark.parametrize(
    "lost",
    [asyncpg.ConnectionDoesNotExistError("closed"), ConnectionResetError(), OSError()],
    ids=["closed", "reset", "socket"],
)
async def test_a_failed_read_holds_the_report_back_until_recovery(runtime, config, lost):
    # Blueprint contracts read their report history before storing a new one.
    roles, _ = await install(runtime, config, "transform")
    await runtime.submit("observation", report(runtime, roles, 2, 1))
    assert answer(runtime) == 120

    async def fail(*args, **kwargs):
        raise lost

    read, runtime.store.get = runtime.store.get, fail
    runtime.clock.advance(1)
    runtime.ingest(report(runtime, roles, 3, 2))
    await runtime.queue.join()
    assert not runtime.persistence, "the app must learn that the database is gone"

    runtime.store.get = read
    await runtime.submit("recover")
    assert runtime.persistence and answer(runtime) == 180
    assert "db_outage" in {row["reason"] for row in await runtime.store.rows("history_gap")}


async def test_stopping_without_a_database_still_ends_cleanly(runtime, config):
    await install(runtime, config, "transform")

    async def fail(*args, **kwargs):
        raise ConnectionResetError

    # Nothing has noticed the loss yet: stopping is the first write to run into it.
    runtime.store.commit = fail
    await runtime.stop()
    assert runtime.task.done() and not runtime.persistence
