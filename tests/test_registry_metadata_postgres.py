"""HTTP preview and durable write receipts for a contract metadata row."""

from uuid import uuid4

import pytest

from core_contracts.clock import FakeClock
from core_contracts.freshness_templates import upgrade_document
from core_contracts.model import checksum
from core_contracts.persistence import PostgresStore
from core_contracts.runtime import Runtime
from core_contracts.testing.contract_types import type_registry

from .test_core import NOW
from .test_object_publication_postgres import seed_legacy
from .test_postgres import MIGRATIONS
from .test_postgres import database as database
from .test_runtime import obs
from .test_workbench_api import api_client

pytestmark = pytest.mark.postgres


@pytest.mark.parametrize("modern", [False, True])
async def test_metadata_save_accepts_live_and_unrelated_changes_and_replays_after_restart(
    database, config, aiohttp_client, tmp_path, modern
):
    config["contracts"].append({**config["contracts"][0], "contract_id": "fixture.other"})
    if modern:
        config = upgrade_document(config)
    clock = FakeClock(NOW)
    await seed_legacy(database, config, clock)
    store = PostgresStore(database, MIGRATIONS, tls=False, object_storage=True)
    await store.open()
    runtime = Runtime(store, clock, type_registry())
    root = "/api/v1/registry/objects/"
    try:
        await runtime.start()
        api, client, admin = await api_client(runtime, aiohttp_client, tmp_path)
        denied = await client.post(
            root + "contract/fixture.echo/metadata/preview",
            json={"row_version": 1, "display_name": "Synthetic"},
            headers={"Authorization": "Bearer " + api.tokens.values["consumer"]},
        )
        assert denied.status == 403

        async def preview(key, name, kind="contract"):
            path = f"{root}{kind}/{key}"
            opened = await client.get(path, headers=admin)
            row = await opened.json()
            response = await client.post(
                path + "/metadata/preview",
                json={"row_version": row["row_version"], "display_name": name},
                headers=admin,
            )
            assert response.status == 200
            body = await response.json()
            assert body["after"] == {"display_name": name}
            assert body["affected_contracts"] == ([key] if kind == "contract" else [])
            return {"request_id": str(uuid4()), "preview_id": body["preview_id"]}

        first = await preview("fixture.echo", "Synthetic first")
        stale = await preview("fixture.echo", "Synthetic stale")
        other = await preview("fixture.other", "Synthetic independent")
        source = await preview("source.a", "Synthetic source", "source")
        binding = await preview("binding.a", "Synthetic binding", "binding")
        await runtime.submit("observation", obs(runtime, True))
        initial_value = runtime.snapshot()["contracts"]["fixture.echo"]["fields"]["value"]["value"]
        sightings = dict.__getitem__(runtime.state.tables, "catalog_sighting")

        async def save(key, command, kind="contract"):
            return await client.post(
                f"{root}{kind}/{key}/metadata/save", json=command, headers=admin
            )

        saved = await save("fixture.echo", first)
        assert saved.status == 200
        receipt = await saved.json()
        assert (await save("fixture.other", other)).status == 200
        assert (await save("source.a", source, "source")).status == 200
        assert (await save("binding.a", binding, "binding")).status == 200
        assert dict.__getitem__(runtime.state.tables, "catalog_sighting") is sightings
        same = await save("fixture.echo", stale)
        assert same.status == 409
        assert (await same.json())["details"] == {
            "object_id": "fixture.echo",
            "expected_version": 1,
            "current_version": 2,
        }
        assert (
            runtime.snapshot()["contracts"]["fixture.echo"]["fields"]["value"]["value"]
            == initial_value
        )
        active = await client.get("/api/v1/registry/active", headers=admin)
        document = await active.json()
        assert document["checksum"] == checksum(document["config"])
        assert [row["display_name"] for row in document["config"]["contracts"]] == [
            "Synthetic first",
            "Synthetic independent",
        ]
        assert document["config"]["sources"][0]["display_name"] == "Synthetic source"
        assert document["config"]["bindings"][0]["display_name"] == "Synthetic binding"
        structure = runtime._structure(runtime.config)
        assert structure.sources["source.a"].display_name == "Synthetic source"
        assert structure.ha_by_entity["sensor.example_1"][0].display_name == "Synthetic binding"
        assert await store.writer.fetchval("SELECT count(*) FROM cc_object_change") == 4
    finally:
        await runtime.stop()
        await store.close()

    await store.open()
    restored = Runtime(store, clock, type_registry())
    try:
        await restored.start()
        assert restored.config.sources[0].display_name == "Synthetic source"
        assert restored.config.bindings[0].display_name == "Synthetic binding"
        if modern:
            assert restored.config.sources[0].freshness_selection is not None
        _, client, admin = await api_client(restored, aiohttp_client, tmp_path)
        replay = await client.post(
            root + "contract/fixture.echo/metadata/save", json=first, headers=admin
        )
        assert replay.status == 200
        assert await replay.json() == receipt
        assert await store.writer.fetchval("SELECT count(*) FROM cc_object_change") == 4
    finally:
        await restored.stop()
        await store.close()
