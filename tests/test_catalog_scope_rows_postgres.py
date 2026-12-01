"""Scope repair on row storage writes only the moved entries (#208)."""

from pathlib import Path

import pytest

from core_contracts.clock import FakeClock
from core_contracts.extensions.catalog.managed_catalog import head, head_key, identity
from core_contracts.persistence import PostgresStore
from core_contracts.runtime import Runtime
from core_contracts.testing.contract_types import type_registry

from .conftest import activate
from .test_beta_media import configuration
from .test_catalog_scope import entry, preview, repair, write
from .test_core import NOW
from .test_postgres import database as database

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


async def seeded(database, config):
    legacy = PostgresStore(database, MIGRATIONS, tls=False)
    await legacy.open()
    runtime = Runtime(legacy, FakeClock(NOW), type_registry())
    try:
        await runtime.start()
        await activate(runtime, configuration(config, "media.homepods_class"))
        catalog = next(c for c in runtime.config.catalogs if c.catalog_id == "media.homepods")
        rows = [entry(f"Synthetic placed {index:03}", scope="homepods") for index in range(40)]
        rows += [entry(f"Synthetic open {index}") for index in range(3)]
        await write(runtime, catalog, rows)
    finally:
        await runtime.stop()
        await legacy.close()
    store = PostgresStore(database, MIGRATIONS, tls=False, object_storage=True)
    await store.open()
    runtime = Runtime(store, FakeClock(NOW), type_registry())
    await runtime.start()
    catalog = next(c for c in runtime.config.catalogs if c.catalog_id == "media.homepods")
    return store, runtime, catalog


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
        result = await repair(runtime, plan)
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
