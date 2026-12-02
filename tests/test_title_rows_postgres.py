"""Title sync on row storage writes only changed entries (#208)."""

from pathlib import Path
from uuid import uuid4

import pytest

from core_contracts.clock import FakeClock
from core_contracts.extensions.catalog.managed_catalog import head, head_key
from core_contracts.persistence import PostgresStore
from core_contracts.runtime import Runtime
from core_contracts.testing.contract_types import type_registry

from .conftest import activate
from .test_beta_media_import import document
from .test_core import NOW
from .test_postgres import database as database
from .test_title_sync import apply, inspect, mapping, observed
from .test_workbench_api import api_client

pytestmark = pytest.mark.postgres
MIGRATIONS = Path(__file__).resolve().parents[1] / "migrations"


async def test_title_page_writes_exactly_the_changed_entries(
    database, config, aiohttp_client, tmp_path, monkeypatch, record_property
):
    from core_contracts.object_storage import ObjectKind

    from .test_catalog_rows_postgres import stocked

    # Fill the catalog separately from the transfer. Each source row has one key.
    store, runtime, _api, _client, _admin, key = await stocked(
        database, config, aiohttp_client, tmp_path, count=9_998, document_builder=document
    )
    try:
        catalog = runtime.config.catalogs[0]
        before = head(runtime.state, catalog)["revision"]
        assert (
            await store.writer.fetchval(
                "SELECT count(*) FROM cc_object_catalog_entry WHERE catalog_key=$1", key
            )
            == 10_000
        )
        rows = [
            observed(
                f"Synthetic title {i}",
                key=f"Synthetic title {i}",
                normalized_key=f"synthetic title {i}",
                artist=None,
            )
            for i in range(3)
        ]
        gathered = []
        get_rows = store.object_rows

        async def counted(targets):
            result = await get_rows(targets)
            gathered.append((len(targets), len(result)))
            assert all(target.kind == ObjectKind.CATALOG_ENTRY for target in targets)
            return result

        monkeypatch.setattr(store, "object_rows", counted)
        plan = await inspect(runtime, rows, mapping())
        assert plan["can_apply"], plan["errors"]
        assert plan["changed_targets"] == 3
        result = await apply(runtime, plan)
        assert result["changed"] == 3 and result["complete"]
        assert gathered == [(3, 0)]
        assert await store.writer.fetchval("SELECT count(*) FROM cc_object_change") == 3
        assert head(runtime.state, catalog)["revision"] == before + 1
        record_property("targeted_entry_keys", 3)
        record_property("read_entry_rows", 0)
        record_property("written_entry_rows", 3)
        record_property("written_change_log_rows", 3)
        again = await apply(runtime, await inspect(runtime, rows))
        assert again["changed"] == 0
        assert await store.writer.fetchval("SELECT count(*) FROM cc_object_change") == 3
    finally:
        await runtime.stop()
        await store.close()


async def test_title_aliases_are_also_written(database, config):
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


async def rows_runtime(database, config, titles):
    legacy = PostgresStore(database, MIGRATIONS, tls=False)
    await legacy.open()
    runtime = Runtime(legacy, FakeClock(NOW), type_registry())
    try:
        await runtime.start()
        await activate(runtime, document(config))
        assert (await apply(runtime, await inspect(runtime, titles, mapping())))["complete"]
    finally:
        await runtime.stop()
        await legacy.close()
    store = PostgresStore(database, MIGRATIONS, tls=False, object_storage=True)
    await store.open()
    runtime = Runtime(store, FakeClock(NOW), type_registry())
    await runtime.start()
    return store, runtime


async def counts(store):
    return (
        await store.writer.fetchval("SELECT count(*) FROM cc_object_change"),
        await store.writer.fetchval("SELECT count(*) FROM cc_object_catalog_entry"),
    )


async def finish(runtime, plan):
    result = await apply(runtime, plan)
    while not result["complete"]:
        result = await apply(runtime, runtime.title_sync_plans[plan["plan_id"]])
    return result


async def test_large_plan_conflicts_playback_and_repeats_on_row_storage(database, config):
    rows = [observed(f"Synthetic seed {index}") for index in range(3)]
    store, runtime = await rows_runtime(database, config, rows)
    try:
        catalog = runtime.config.catalogs[0]
        assert await counts(store) == (0, 6)
        # More than the editor limit of 1000 keys: estimated and applied like the document path.
        rows += [observed(f"Synthetic bulk {index:04}") for index in range(600)]
        bulk = await inspect(runtime, rows)
        assert bulk["can_apply"], bulk["errors"]
        assert bulk["changed_targets"] == 1200
        first = await finish(runtime, bulk)
        assert await counts(store) == (1200, 1206)
        # Repeating a page request answers its receipt without writing again.
        assert await apply(runtime, bulk, first["request_id"]) == first
        assert await counts(store) == (1200, 1206)

        rows[0] = {**rows[0], "hidden_at": "2032-02-01T00:00:00Z"}
        plan = await inspect(runtime, rows)
        # Playback between plan and apply is no precondition.
        state = runtime.state.catalog_clone()
        sighting = f"{head_key(catalog)}:synthetic-sighting"
        state.tables["catalog_sighting"][sighting] = {
            "catalog": head_key(catalog),
            "identity": "synthetic-sighting",
            "seen_count": 1,
        }
        await runtime._commit(state)
        other = [*rows[:1], {**rows[1], "hidden_at": "2032-02-01T00:00:00Z"}, *rows[2:]]
        competing = await inspect(runtime, other)
        assert (await finish(runtime, competing))["changed"] == 4
        # The competing page moved the catalog revision: the stale plan conflicts.
        before = await counts(store)
        with pytest.raises(ValueError, match="catalog_content_conflict"):
            await apply(runtime, plan)
        assert await counts(store) == before
        assert not runtime.title_sync_plans[plan["plan_id"]].get("_busy")
        other[2] = {**other[2], "hidden_at": "2032-02-01T00:00:00Z"}
        replanned = await inspect(runtime, other)
        assert (await finish(runtime, replanned))["changed"] == 2
    finally:
        await runtime.stop()
        await store.close()


async def test_title_routes_stay_in_the_writer_on_row_storage(
    database, config, aiohttp_client, tmp_path
):
    store, runtime = await rows_runtime(database, config, [observed("Synthetic route")])
    try:
        api, client, admin = await api_client(runtime, aiohttp_client, tmp_path)

        class Refusing:
            async def queue(self, *args, **kwargs):
                raise AssertionError("title sync sent to the worker")

        api.work = Refusing()
        response = await client.get("/api/v1/title-sync/mapping", headers=admin)
        assert response.status == 200, await response.text()
        body = {"plan_id": "missing", "plan_digest": "", "request_id": str(uuid4())}
        response = await client.post("/api/v1/title-sync/apply", json=body, headers=admin)
        assert "title_sync_plan_conflict" in await response.text()
    finally:
        await runtime.stop()
        await store.close()
