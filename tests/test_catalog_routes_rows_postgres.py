"""The existing catalog routes write entry rows in object storage mode (#208)."""

import pytest

from core_contracts.extensions.catalog.catalog_operations import (
    PreparedCatalogWrite,
    prepare_work_catalog_write,
)

from .test_catalog_rows_postgres import ident, stocked
from .test_core import NOW
from .test_managed_catalog import change, request
from .test_postgres import database as database

pytestmark = pytest.mark.postgres


async def test_entry_and_prepared_writes_use_rows_and_keep_playback_counters(
    database, config, aiohttp_client, tmp_path
):
    store, runtime, api, client, admin, key = await stocked(
        database, config, aiohttp_client, tmp_path, count=50
    )
    try:
        sighting_key = f"{key}:{ident('Synthetic 00005')}"
        state = runtime.state.catalog_clone()
        state.tables["catalog_sighting"][sighting_key] = {
            "catalog": key,
            "identity": ident("Synthetic 00005"),
            "key": "Synthetic 00005",
            "scope": "example",
            "media_type": "music",
            "signal_type": "title",
            "source": "synthetic",
            "first_seen": NOW.isoformat(),
            "last_seen": NOW.isoformat(),
            "seen_count": 1,
        }
        await runtime._commit(state)
        edit = request(runtime, [change("Synthetic 00005", classification="other")], revision=1)
        staged = await prepare_work_catalog_write(runtime, "catalog_write", {"request": edit})
        assert isinstance(staged, PreparedCatalogWrite)
        assert staged.rows == {}
        # Playback counts while the edit is open; the save keeps the counter.
        state = runtime.state.catalog_clone()
        state.tables["catalog_sighting"][sighting_key] = {
            **state.tables["catalog_sighting"][sighting_key],
            "seen_count": 2,
        }
        await runtime._commit(state)
        result = await runtime.submit("catalog_write_prepared", staged)
        assert result["changed"] == 1
        assert await runtime.submit("catalog_write_prepared", staged) == result
        assert runtime.state.tables["catalog_sighting"][sighting_key]["seen_count"] == 2
        assert await store.writer.fetchval("SELECT count(*) FROM cc_object_change") == 1

        direct = request(runtime, [change("Synthetic 00006", classification="other")], revision=2)
        assert (await runtime.submit("catalog_write", {"request": direct}))["changed"] == 1
        stale = request(runtime, [change("Synthetic 00007", classification="other")], revision=2)
        with pytest.raises(ValueError, match="catalog_content_conflict"):
            await runtime.submit("catalog_write", {"request": stale})
        restore = {**request(runtime, revision=3), "changes": [], "restore_revision": 1}
        with pytest.raises(ValueError, match="catalog_restore_unavailable"):
            await runtime.submit("catalog_write", {"request": restore})
        assert await store.writer.fetchval("SELECT count(*) FROM cc_object_change") == 2
        assert runtime.state.tables["catalog_head"][key]["revision"] == 3

        # Explicit nulls survive the prepared path (review #232 B2).
        stamped = change("Synthetic 00008", reviewed_at="2032-01-01T00:00:00Z")
        stamp = request(runtime, [stamped], revision=3)
        assert (await runtime.submit("catalog_write", {"request": stamp}))["changed"] == 1
        cleared = request(runtime, [{**change("Synthetic 00008"), "reviewed_at": None}], revision=4)
        staged = await prepare_work_catalog_write(runtime, "catalog_write", {"request": cleared})
        assert (await runtime.submit("catalog_write_prepared", staged))["changed"] == 1
        row = runtime.state.tables["catalog_head"][key]["entries"][ident("Synthetic 00008")]
        assert "reviewed_at" not in row or row["reviewed_at"] is None

        # Row storage keeps entry writes off the worker (review #232 B1).
        class Refusing:
            async def queue(self, *args, **kwargs):
                raise AssertionError("catalog write sent to the worker")

        api.work = Refusing()
        body = request(runtime, [change("Synthetic 00009", classification="other")], revision=5)
        response = await client.post("/api/v1/catalogs/entries", json=body, headers=admin)
        assert response.status == 200, await response.text()
        assert (await response.json())["changed"] == 1
    finally:
        await runtime.stop()
        await store.close()
