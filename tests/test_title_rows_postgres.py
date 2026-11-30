"""Title sync on row storage writes only changed entries (#208)."""

from pathlib import Path

import pytest

from core_contracts.clock import FakeClock
from core_contracts.extensions.catalog.managed_catalog import head
from core_contracts.persistence import PostgresStore
from core_contracts.runtime import Runtime
from core_contracts.testing.contract_types import type_registry

from .conftest import activate
from .test_beta_media_import import document
from .test_core import NOW
from .test_postgres import database as database
from .test_title_sync import apply, inspect, mapping, observed

pytestmark = pytest.mark.postgres
MIGRATIONS = Path(__file__).resolve().parents[1] / "migrations"


async def test_title_page_writes_exactly_the_changed_entries(database, config):
    rows = [observed(f"Synthetic title {index:04}") for index in range(300)]
    legacy = PostgresStore(database, MIGRATIONS, tls=False)
    await legacy.open()
    runtime = Runtime(legacy, FakeClock(NOW), type_registry())
    try:
        await runtime.start()
        await activate(runtime, document(config))
        seeded = await apply(runtime, await inspect(runtime, rows, mapping()))
        assert seeded["complete"]
    finally:
        await runtime.stop()
        await legacy.close()

    store = PostgresStore(database, MIGRATIONS, tls=False, object_storage=True)
    await store.open()
    runtime = Runtime(store, FakeClock(NOW), type_registry())
    try:
        await runtime.start()
        catalog = runtime.config.catalogs[0]
        before = head(runtime.state, catalog)["revision"]
        for index in (7, 150, 299):
            rows[index] = {**rows[index], "hidden_at": "2032-02-01T00:00:00Z"}
        plan = await inspect(runtime, rows)
        assert plan["can_apply"], plan["errors"]
        # Each synthetic title yields two entries (as the legacy path counts too).
        assert plan["changed_targets"] == 6
        result = await apply(runtime, plan)
        assert result["changed"] == 6
        assert await store.writer.fetchval("SELECT count(*) FROM cc_object_change") == 6
        assert head(runtime.state, catalog)["revision"] == before + 1
        assert len(head(runtime.state, catalog)["entries"]) == 600
        # Nothing changed: the second page applies without writing a row.
        again = await apply(runtime, await inspect(runtime, rows))
        assert again["changed"] == 0
        assert await store.writer.fetchval("SELECT count(*) FROM cc_object_change") == 6
    finally:
        await runtime.stop()
        await store.close()
