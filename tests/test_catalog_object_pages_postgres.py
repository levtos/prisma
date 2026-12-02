"""Bounded catalog SQL pages, indexed search and compatibility with b37."""

import json
from time import perf_counter
from unittest.mock import AsyncMock

import asyncpg
import pytest

from core_contracts.clock import FakeClock
from core_contracts.extensions.catalog import managed_catalog
from core_contracts.persistence import PostgresStore
from core_contracts.runtime import Runtime
from core_contracts.testing.contract_types import type_registry
from core_contracts.work_client import WorkClient

from .conftest import activate
from .test_core import NOW
from .test_managed_catalog import change, configured, request
from .test_postgres import MIGRATIONS
from .test_postgres import database as database
from .test_workbench_api import api_client

pytestmark = pytest.mark.postgres


async def test_catalog_pages_match_legacy_and_use_one_indexed_query_at_scale(
    database, config, tmp_path, monkeypatch, aiohttp_client
):
    legacy = PostgresStore(database, MIGRATIONS, tls=False)
    await legacy.open()
    runtime = Runtime(legacy, FakeClock(NOW), type_registry())
    try:
        await runtime.start()
        await activate(runtime, configured(config))
        master = "Synthetic Master"
        await runtime.submit(
            "catalog_write",
            {
                "request": request(
                    runtime,
                    [
                        change(master),
                        change("Synthetic Variant", classification=None, master_key=master),
                        change("Synthetic Unassigned", classification=None),
                        change("Synthetic Äpfel"),
                    ],
                )
            },
        )
        catalog = runtime.config.catalogs[0]
        key = managed_catalog.head_key(catalog)
        state = runtime.state.catalog_clone()
        for name, parent in (
            ("Synthetic Detection", None),
            ("Synthetic Parent", None),
            ("Synthetic Child", "Synthetic Parent"),
        ):
            identity = managed_catalog.identity("example", "music", "title", name)
            sighting = {
                "catalog": key,
                "identity": identity,
                "key": name,
                "scope": "example",
                "media_type": "music",
                "signal_type": "title",
                "source": "synthetic",
                "first_seen": NOW.isoformat(),
                "last_seen": NOW.isoformat(),
                "seen_count": 1,
            }
            if parent:
                sighting.update(
                    master_key=parent,
                    master_identity=managed_catalog.identity("example", "music", "title", parent),
                )
            state.tables["catalog_sighting"][f"{key}:{identity}"] = sighting
        await runtime._commit(state)
        expected = {
            view: managed_catalog.page(runtime.state, catalog, view=view, query="synthetic")
            for view in ("all", "masters", "unassigned")
        }
    finally:
        await runtime.stop()
        await legacy.close()

    store = PostgresStore(database, MIGRATIONS, tls=False, object_storage=True)
    await store.open()
    runtime = Runtime(store, FakeClock(NOW), type_registry())
    try:
        await runtime.start()
        api, client, admin = await api_client(runtime, aiohttp_client, tmp_path)
        api.work = WorkClient(runtime.clock)
        queue = AsyncMock(side_effect=AssertionError("SQL page was sent to the snapshot worker"))
        monkeypatch.setattr(api.work, "queue", queue)

        def no_snapshot(*_args):
            raise AssertionError("SQL page loaded the full catalog")

        monkeypatch.setattr(managed_catalog, "discovered_entries", no_snapshot)
        original = asyncpg.Connection.fetchrow
        calls = []

        async def counted(connection, sql, *args, **kwargs):
            if "WITH candidates AS" not in sql:
                return await original(connection, sql, *args, **kwargs)
            started = perf_counter()
            row = await original(connection, sql, *args, **kwargs)
            calls.append((sql, args, (perf_counter() - started) * 1000))
            return row

        monkeypatch.setattr(asyncpg.Connection, "fetchrow", counted)
        url = "/api/v1/catalogs/entries"
        query = {"catalog_id": "example.titles", "definition_version": "1"}
        for view, reference in expected.items():
            before = len(calls)
            response = await client.get(
                url, params={**query, "view": view, "q": "Synthetic"}, headers=admin
            )
            assert response.status == 200
            assert await response.json() == {**reference, "total": len(reference["items"])}
            assert len(calls) == before + 1
        umlaut = await client.get(url, params={**query, "q": "äPFEL"}, headers=admin)
        assert umlaut.status == 200
        assert [row["key"] for row in (await umlaut.json())["items"]] == ["Synthetic Äpfel"]
        care_calls = []
        original_fetchval = asyncpg.Connection.fetchval

        async def counted_care(connection, sql, *args, **kwargs):
            if "WITH definitions AS" in sql:
                care_calls.append(sql)
            try:
                return await original_fetchval(connection, sql, *args, **kwargs)
            except asyncpg.PostgresError as error:
                raise AssertionError(str(error)) from error

        monkeypatch.setattr(asyncpg.Connection, "fetchval", counted_care)
        care_url = "/api/v1/catalogs/care"
        response = await client.get(
            care_url,
            params={**query, "q": "Synthetic Variant", "grouped": "true", "limit": "1"},
            headers=admin,
        )
        assert response.status == 200
        page = await response.json()
        assert len(care_calls) == 1
        assert page["total"] == 1
        [family] = page["items"]
        assert family["key"] == master
        assert family["matching_variant_count"] == 1
        assert family["matches_filter"] is False
        response = await client.get(
            care_url + "/detail",
            params={**query, "identity": family["identity"]},
            headers=admin,
        )
        assert response.status == 200
        assert [row["key"] for row in (await response.json())["variants"]] == ["Synthetic Variant"]
        assert len(care_calls) == 2
        queue.assert_not_called()

        await store.writer.execute(
            """INSERT INTO cc_object_catalog_entry(catalog_key,key,row_version,payload)
            SELECT $1,md5(i::text),1,jsonb_build_object(
                'key', 'Synthetic ' || CASE WHEN i%1000=0 THEN 'rare needle ' ELSE 'item ' END || i,
                'scope','example','media_type','music','signal_type','title',
                'tombstone',false,'classification','example'
            ) FROM generate_series(1,10000) i""",
            key,
        )
        await store.writer.execute("ANALYZE cc_object_catalog_entry")
        calls.clear()
        params = {**query, "q": "rare-needle", "limit": "7", "scope": "example"}
        for _ in range(5):
            response = await client.get(url, params=params, headers=admin)
            assert response.status == 200
            first = await response.json()
            assert first["total"] == 10 and len(first["items"]) == 7 and first["next_cursor"]
        response = await client.get(
            url, params={**params, "after": first["next_cursor"]}, headers=admin
        )
        second = await response.json()
        assert second["total"] == 10 and len(second["items"]) == 3 and second["next_cursor"] is None
        assert len(calls) == 6
        assert len({row["identity"] for row in first["items"] + second["items"]}) == 10
        sql, arguments, _ = calls[0]
        plan = await store.writer.fetchval("EXPLAIN (ANALYZE, FORMAT JSON) " + sql, *arguments)
        assert "cc_object_catalog_search_terms" in plan
        print(
            json.dumps(
                {
                    "inventory": 10000,
                    "queries": len(calls),
                    "page_sql_ms": [round(elapsed, 2) for _, _, elapsed in calls],
                }
            )
        )
    finally:
        await runtime.stop()
        await store.close()
