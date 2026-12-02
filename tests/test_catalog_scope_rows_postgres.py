"""Scope repair on row storage writes only the moved entries (#208)."""

from pathlib import Path
from uuid import uuid4

import pytest

from core_contracts.clock import FakeClock
from core_contracts.extensions.catalog.catalog_scope import (
    RECEIPT,
    PreparedScopeWrite,
    prepare_work_scope,
)
from core_contracts.extensions.catalog.managed_catalog import head, head_key, identity
from core_contracts.model import canonical
from core_contracts.persistence import PostgresStore
from core_contracts.runtime import Runtime
from core_contracts.testing.contract_types import type_registry

from .conftest import activate
from .test_beta_media import configuration, field, observe
from .test_catalog_scope import entry, preview, repair, write
from .test_core import NOW
from .test_postgres import database as database
from .test_workbench_api import api_client

pytestmark = pytest.mark.postgres
MIGRATIONS = Path(__file__).resolve().parents[1] / "migrations"


def sighting(catalog_key, key, scope, count):
    ident = identity(scope, "music", "title", key)
    return f"{catalog_key}:{ident}", {
        "catalog": catalog_key,
        "identity": ident,
        **entry(key, scope=scope, classification=None),
        "source": "synthetic",
        "seen_count": count,
        "first_seen": NOW.isoformat(),
        "last_seen": NOW.isoformat(),
    }


async def playback(runtime, key, value):
    state = runtime.state.catalog_clone()
    state.tables["catalog_sighting"][key] = value
    await runtime._commit(state)


async def seeded(database, config, rows=None, type_id="media.homepods_class"):
    catalog_id = "media." + type_id.removeprefix("media.").removesuffix("_class")
    if rows is None:
        rows = [entry(f"Synthetic placed {index:03}", scope="homepods") for index in range(40)]
        rows += [entry(f"Synthetic open {index}") for index in range(3)]
    legacy = PostgresStore(database, MIGRATIONS, tls=False)
    await legacy.open()
    runtime = Runtime(legacy, FakeClock(NOW), type_registry())
    try:
        await runtime.start()
        await activate(runtime, configuration(config, type_id))
        catalog = next(c for c in runtime.config.catalogs if c.catalog_id == catalog_id)
        await write(runtime, catalog, rows)
    finally:
        await runtime.stop()
        await legacy.close()
    store = PostgresStore(database, MIGRATIONS, tls=False, object_storage=True)
    await store.open()
    runtime = Runtime(store, FakeClock(NOW), type_registry())
    await runtime.start()
    catalog = next(c for c in runtime.config.catalogs if c.catalog_id == catalog_id)
    return store, runtime, catalog


async def changes(store):
    return await store.writer.fetchval("SELECT count(*) FROM cc_object_change")


async def test_pc_clear_with_an_open_playback_and_a_tombstoned_sighting(database, config):
    pc = {"scope": "pc", "media_type": "game", "classification": "headset"}
    store, runtime, catalog = await seeded(
        database,
        config,
        [entry(**pc), entry("Synthetic gone", **pc, tombstone=True)],
        "media.pc_class",
    )
    try:
        ck = head_key(catalog)
        gone = identity("pc", "game", "title", "Synthetic gone")
        state = runtime.state.catalog_clone()
        state.tables["catalog_sighting"][f"{ck}:{gone}"] = {
            "catalog": ck,
            "identity": gone,
            **entry("Synthetic gone", **pc),
            "seen_count": 1,
            "first_seen": NOW.isoformat(),
            "last_seen": NOW.isoformat(),
        }
        await runtime._commit(state)
        # A detected title waits for confirmation while the repair runs (review #235 B1).
        await observe(runtime, "applicable", True)
        await observe(runtime, "title", "Synthetic Title")
        assert any(
            "pending" in tracker
            for key, tracker in runtime.state.tables["service_state"].items()
            if key.startswith("catalog_playback:")
        )
        before = await changes(store)
        plan = await preview(runtime)
        assert plan["catalogs"][0]["removed"] == 2
        assert (await repair(runtime, plan))["complete"]
        # Only the live entry gets a tombstone; the removed one keeps its row.
        assert await changes(store) - before == 1
        assert not any(
            "pending" in tracker
            for key, tracker in runtime.state.tables["service_state"].items()
            if key.startswith("catalog_playback:")
        )
        loaded = await store.load()
        assert not any(row["catalog"] == ck for row in loaded.tables["catalog_sighting"].values())
        assert await store.get("catalog_request", RECEIPT)
    finally:
        await runtime.stop()
        await store.close()


@pytest.mark.parametrize("failing", [False, True])
async def test_repair_reevaluates_lookups_and_a_failed_commit_changes_nothing(
    database, config, failing
):
    key = canonical(["Synthetic Artist", "Synthetic Title"])
    store, runtime, catalog = await seeded(database, config, [entry(key)])
    try:
        await observe(runtime, "applicable", True)
        await observe(runtime, "artist", "Synthetic Artist")
        await observe(runtime, "title", "Synthetic Title")
        assert field(runtime)["value"] == "normal"
        before = runtime.state.model_dump()
        plan = await preview(runtime)
        assert runtime.state.model_dump() == before
        if not failing:
            await repair(runtime, plan)
            assert field(runtime)["value"] == "boost"
            return

        def fail():
            raise RuntimeError("synthetic commit failure")

        runtime.store.before_commit = fail
        with pytest.raises(RuntimeError, match="synthetic commit failure"):
            await repair(runtime, plan)
        runtime.store.before_commit = None
        assert runtime.state.model_dump() == before
        assert await store.get("catalog_request", RECEIPT) is None
    finally:
        await runtime.stop()
        await store.close()


async def test_scope_routes_stay_in_the_writer_and_the_worker_only_forwards(
    database, config, aiohttp_client, tmp_path
):
    store, runtime, catalog = await seeded(database, config)
    try:
        api, client, admin = await api_client(runtime, aiohttp_client, tmp_path)

        class Refusing:
            async def queue(self, *args, **kwargs):
                raise AssertionError("scope repair sent to the worker")

        api.work = Refusing()
        body = {"expected_active_revision": runtime.state.active_revision, "clear_pc": True}
        response = await client.post("/api/v1/catalogs/scope/preview", json=body, headers=admin)
        assert response.status == 200, await response.text()
        plan = await response.json()
        # A request that still arrives over the worker is applied by the writer.
        staged = await prepare_work_scope(
            runtime,
            {
                **body,
                "plan_digest": plan["plan_digest"],
                "request_id": str(uuid4()),
                "confirmed": True,
            },
        )
        assert isinstance(staged, PreparedScopeWrite) and "object_rows" in staged.result
        before = await changes(store)
        assert (await runtime.submit("catalog_scope_prepared", staged))["complete"]
        assert await changes(store) - before == 6
    finally:
        await runtime.stop()
        await store.close()


async def test_scope_repair_writes_only_moved_rows_while_playback_continues(database, config):
    store, runtime, catalog = await seeded(database, config)
    try:
        ck = head_key(catalog)
        key, value = sighting(ck, "Synthetic open 1", "default", 2)
        await playback(runtime, key, value)
        before = await store.writer.fetchval("SELECT count(*) FROM cc_object_change")
        plan = await preview(runtime)
        assert plan["catalogs"][0]["moved"] == 3
        # Playback continues between preview and save: no conflict, counts carried over.
        await playback(runtime, key, {**value, "seen_count": 3})
        other, unrelated = sighting(ck, "Synthetic placed 005", "homepods", 1)
        await playback(runtime, other, unrelated)
        await observe(runtime, "applicable", True)
        await runtime.submit("tick")
        observation = runtime.state.peek("source_observation_current", "binding.applicable")
        assert observation is not None
        result = await repair(runtime, plan)
        assert runtime.state.peek("source_observation_current", "binding.applicable") == observation
        assert result["complete"]
        # Three tombstones in the default scope and three entries in the device scope.
        written = await store.writer.fetchval("SELECT count(*) FROM cc_object_change")
        assert written - before == 6
        entries = head(runtime.state, catalog)["entries"]
        assert len(entries) == 46
        moved = identity("homepods", "music", "title", "Synthetic open 1")
        assert entries[moved]["scope"] == "homepods"
        assert entries[identity("default", "music", "title", "Synthetic open 1")]["tombstone"]
        sightings = runtime.state.tables["catalog_sighting"]
        assert key not in sightings
        assert sightings[f"{ck}:{moved}"]["seen_count"] == 3
        assert sightings[other]["seen_count"] == 1
        # The one-time action answers repeats with its receipt and writes nothing.
        assert await repair(runtime, plan) == result
        assert await store.writer.fetchval("SELECT count(*) FROM cc_object_change") == written
    finally:
        await runtime.stop()
        await store.close()


async def test_scope_repair_conflicts_on_a_changed_catalog_revision(database, config):
    store, runtime, catalog = await seeded(database, config)
    try:
        plan = await preview(runtime)
        await write(runtime, catalog, [entry("Synthetic late", scope="homepods")])
        before = await store.writer.fetchval("SELECT count(*) FROM cc_object_change")
        with pytest.raises(ValueError, match="catalog_content_conflict"):
            await repair(runtime, plan)
        assert await store.writer.fetchval("SELECT count(*) FROM cc_object_change") == before
        assert (await preview(runtime))["catalogs"][0]["moved"] == 3
    finally:
        await runtime.stop()
        await store.close()
