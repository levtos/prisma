"""Production object store, including restore of a lost response after restart."""

import pytest

from core_contracts.blueprint_changes import HUMAN, execute
from core_contracts.clock import FakeClock
from core_contracts.persistence import PostgresStore
from core_contracts.runtime import Runtime
from core_contracts.testing.contract_types import type_registry

from .conftest import activate
from .test_blueprint import SOURCE, commit, install_inputs
from .test_core import NOW
from .test_postgres import MIGRATIONS
from .test_postgres import database as database

pytestmark = pytest.mark.postgres


async def test_blueprint_restart(database, config):
    binding = install_inputs(config)
    legacy = PostgresStore(database, MIGRATIONS, tls=False)
    await legacy.open()
    runtime = Runtime(legacy, FakeClock(NOW), type_registry())
    try:
        await runtime.start()
        await activate(runtime, config)
    finally:
        await runtime.stop()
        await legacy.close()

    async def open_runtime():
        store = PostgresStore(database, MIGRATIONS, tls=False, object_storage=True)
        await store.open()
        rt = Runtime(store, FakeClock(NOW), type_registry())
        await rt.start()
        return rt, store

    runtime, store = await open_runtime()
    try:
        runtime.clock.advance(1)  # distinguish activation from the preceding restore gap
        plan = await execute(runtime, "preview", {"source": SOURCE, "bindings": [binding]}, HUMAN)
        request = commit(plan)
        receipt = await execute(runtime, "activate", request, HUMAN)
        assert await store.writer.fetchval("SELECT count(*) FROM extension_version") == 1
        from tests.test_blueprint_evaluation import END, START, event
        from tests.test_blueprint_replay import replay

        await runtime.submit("observation", event(runtime, "start", START, 1))
        await runtime.submit("observation", event(runtime, "end", END, 2))
        comparison = await replay(runtime)
        assert comparison["compared"] == 3 and comparison["complete"]
        assert comparison["changed"] == 0
    finally:
        await runtime.stop()
        await store.close()
    runtime, store = await open_runtime()
    try:
        assert await execute(runtime, "activate", request, HUMAN) == receipt
        assert (await execute(runtime, "uses", {"target": plan["target"]}, HUMAN))["contracts"] == [
            "demo.phases"
        ]
        assert runtime.state.active_revision == receipt["revision"]
    finally:
        await runtime.stop()
        await store.close()
