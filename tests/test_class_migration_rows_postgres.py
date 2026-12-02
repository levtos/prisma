"""The class move package activates as one multi-change on row storage (#208)."""

from copy import deepcopy
from time import perf_counter
from uuid import uuid4

import pytest

from core_contracts.clock import FakeClock
from core_contracts.extensions.catalog.managed_catalog import head, head_key
from core_contracts.freshness_templates import upgrade_document
from core_contracts.persistence import PostgresStore
from core_contracts.runtime import Runtime
from core_contracts.testing.contract_types import type_registry

from .test_core import NOW
from .test_declarative import definition, registry, schema
from .test_managed_catalog import change, configured, lookup_rule, request
from .test_object_publication_postgres import seed_legacy
from .test_postgres import MIGRATIONS
from .test_postgres import database as database
from .test_runtime import obs
from .test_workbench_api import api_client

pytestmark = pytest.mark.postgres
OFFSET = {
    "class_key": "offset",
    "display_name": "Korrektur",
    "kind": "integer",
    "default": 0,
    "minimum": -30,
    "maximum": 30,
    "unit": "Punkte",
}


def document(config):
    lookup = {**lookup_rule("Synthetic First"), "class_key": "damped", "schema": schema()}
    template = {**definition(lookup), "language_version": 4}
    result = upgrade_document(configured(registry(deepcopy(config), template)), version=5)
    result["catalogs"][0]["class_assignments"] = [{"class_key": "damped"}]
    result["catalog_classes"] = [
        {"class_key": "damped", "display_name": "Dämpfen", "kind": "boolean", "default": False}
    ]
    return result


@pytest.mark.parametrize("count", [30, 5_000])
async def test_class_move_writes_the_new_catalog_version_in_one_save_during_playback(
    database, config, aiohttp_client, tmp_path, count, record_property
):
    clock = FakeClock(NOW)
    await seed_legacy(database, document(config), clock)
    store = PostgresStore(database, MIGRATIONS, tls=False, object_storage=True)
    await store.open()
    runtime = Runtime(store, clock, type_registry())
    await runtime.start()
    try:
        rows = [
            change(f"Synthetic {index}", classification=None, class_values={"damped": True})
            for index in range(count)
        ]
        initial = runtime.config.catalogs[0]
        for index in range(0, count, 100):
            revision = head(runtime.state, initial)["revision"]
            await runtime.submit(
                "catalog_write", {"request": request(runtime, rows[index : index + 100], revision)}
            )
        _, client, headers = await api_client(runtime, aiohttp_client, tmp_path)
        drafts = set(runtime.state.tables["registry_draft"])
        started = perf_counter()
        response = await client.post(
            "/api/v1/catalogs/classes/migration",
            headers=headers,
            json={
                "expected_active_revision": runtime.state.active_revision,
                "catalog_classes": [*document(config)["catalog_classes"], OFFSET],
                "assignments": {
                    "example.titles": [{"class_key": "damped"}, {"class_key": "offset"}]
                },
            },
        )
        result = await response.json()
        assert response.status == 200, result
        assert result["preview"]["unresolved"] == []
        response = await client.post(
            "/api/v1/registry/batch/preview",
            json={
                "expected_active_revision": runtime.state.active_revision,
                "portable": {
                    "package": result["package"],
                    "resolutions": result["resolutions"],
                    "plan_digest": result["preview"]["plan_digest"],
                },
            },
            headers=headers,
        )
        assert response.status == 200, await response.text()
        plan = await response.json()
        preview_ms = (perf_counter() - started) * 1000
        # Playback and observations advance after the preview has been sealed.
        clock.advance(1)
        await runtime.submit("observation", obs(runtime))
        await runtime.submit("tick")
        observation = runtime.state.peek("source_observation_current", "binding.a")
        assert observation is not None
        old = runtime.config.catalogs[0]
        state = runtime.state.catalog_clone()
        sighting_key = f"{head_key(old)}:synthetic-playback"
        state.tables["catalog_sighting"][sighting_key] = {
            "catalog": head_key(old),
            "identity": "synthetic-playback",
            "seen_count": 1,
        }
        await runtime._commit(state)
        before = await store.writer.fetchval(
            "SELECT count(*) FROM cc_object_change WHERE kind='catalog_entry'"
        )
        started = perf_counter()
        response = await client.post(
            "/api/v1/registry/batch/save",
            json={"preview_id": plan["preview_id"], "request_id": str(uuid4())},
            headers=headers,
        )
        assert response.status == 200, await response.text()
        save_ms = (perf_counter() - started) * 1000
        assert set(runtime.state.tables["registry_draft"]) == drafts
        assert runtime.state.peek("source_observation_current", "binding.a") == observation
        assert runtime.state.peek("catalog_sighting", sighting_key)["seen_count"] == 1
        catalog = runtime.config.catalogs[0]
        assert catalog.version == old.version + 1
        assert {item.class_key for item in catalog.class_assignments} == {"damped", "offset"}
        entries = head(runtime.state, catalog)["entries"]
        assert len(entries) == count
        written = await store.writer.fetchval(
            "SELECT count(*) FROM cc_object_change WHERE kind='catalog_entry'"
        )
        # The new catalog version holds exactly the moved entries, written in one save.
        assert written - before == count
        record_property("written_entry_rows", written - before)
        record_property("preview_ms", round(preview_ms, 2))
        record_property("save_ms", round(save_ms, 2))
        await runtime.stop()
        runtime = Runtime(store, clock, type_registry())
        await runtime.start()
        assert runtime.config.catalogs[0].version == catalog.version
        assert len(head(runtime.state, runtime.config.catalogs[0])["entries"]) == count
    finally:
        await runtime.stop()
        await store.close()
