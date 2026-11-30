"""SQL pagination uses a single, bounded read for each registry page."""

from time import perf_counter

import asyncpg
import pytest

from core_contracts.clock import FakeClock
from core_contracts.model import canonical
from core_contracts.persistence import PostgresStore
from core_contracts.runtime import Runtime
from core_contracts.testing.contract_types import type_registry

from .test_core import NOW
from .test_postgres import MIGRATIONS
from .test_postgres import database as database
from .test_workbench_api import api_client

pytestmark = pytest.mark.postgres


async def test_registry_page_queries_only_visible_rows(
    database, aiohttp_client, tmp_path, monkeypatch
):
    store = PostgresStore(database, MIGRATIONS, tls=False, object_storage=True)
    await store.open()
    runtime = Runtime(store, FakeClock(NOW), type_registry())
    try:
        await runtime.start()
        await store.writer.executemany(
            "INSERT INTO cc_object_contract (key,row_version,payload) VALUES ($1,$2,$3)",
            [
                (
                    f"synthetic.{i:03}",
                    i,
                    canonical(
                        {
                            "display_name": "Synthetic match" if i % 3 else "Fixture",
                            "enabled": i % 2 == 0,
                            "type_id": "fixture.echo" if i < 250 else "fixture.other",
                        }
                    ),
                )
                for i in range(300)
            ],
        )
        api, client, admin = await api_client(runtime, aiohttp_client, tmp_path)
        fetchrow = asyncpg.Connection.fetchrow
        reads = []

        async def counted(connection, sql, *args, **kwargs):
            if "FROM cc_object_contract" in sql:
                reads.append(sql)
            return await fetchrow(connection, sql, *args, **kwargs)

        def no_snapshot(_runtime):
            raise AssertionError("registry page loaded the aggregate configuration")

        monkeypatch.setattr(asyncpg.Connection, "fetchrow", counted)
        monkeypatch.setattr(Runtime, "config", property(no_snapshot))
        url = "/api/v1/registry/objects/contract"
        filters = {
            "q": "MATCH",
            "enabled": "true",
            "type": "fixture.echo",
            "sort": "name",
            "limit": "7",
        }
        expected = [i for i in range(250) if i % 2 == 0 and i % 3 != 0]
        denied = await client.get(
            url, headers={"Authorization": "Bearer " + api.tokens.values["consumer"]}
        )
        assert denied.status == 403 and not reads
        gathered = []
        cursor = ""
        while True:
            before = len(reads)
            response = await client.get(url, params={**filters, "after": cursor}, headers=admin)
            assert response.status == 200
            page = await response.json()
            assert len(reads) == before + 1
            assert page["total"] == len(expected)
            assert len(page["items"]) <= 7
            gathered.extend(item["row_version"] for item in page["items"])
            cursor = page.get("next_cursor")
            if cursor is None:
                break
        assert gathered == expected
        assert (await client.get(url, params={"after": "%"}, headers=admin)).status == 400
        durations = []
        for _ in range(20):
            started = perf_counter()
            response = await client.get(url, params=filters, headers=admin)
            assert response.status == 200
            assert len((await response.json())["items"]) == 7
            durations.append(perf_counter() - started)
        assert sorted(durations)[18] <= 0.05, durations
    finally:
        monkeypatch.undo()
        await runtime.stop()
        await store.close()
