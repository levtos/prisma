"""The class move package activates as one multi-change on row storage (#208)."""

from copy import deepcopy

import pytest

from core_contracts.clock import FakeClock
from core_contracts.extensions.catalog.managed_catalog import head, head_key
from core_contracts.freshness_templates import upgrade_document
from core_contracts.persistence import PostgresStore
from core_contracts.runtime import Runtime
from core_contracts.testing.contract_types import type_registry

from .conftest import activate_draft
from .test_core import NOW
from .test_declarative import definition, registry, schema
from .test_managed_catalog import change, configured, lookup_rule, request
from .test_object_publication_postgres import seed_legacy
from .test_portable import stage
from .test_postgres import MIGRATIONS
from .test_postgres import database as database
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


async def test_class_move_writes_the_new_catalog_version_in_one_save_during_playback(
    database, config, aiohttp_client, tmp_path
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
            for index in range(30)
        ]
        await runtime.submit("catalog_write", {"request": request(runtime, rows)})
        _, client, headers = await api_client(runtime, aiohttp_client, tmp_path)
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
        draft = await stage(
            runtime, result["package"], result["preview"], resolutions=result["resolutions"]
        )
        # Playback between preview and save is no precondition.
        old = runtime.config.catalogs[0]
        state = runtime.state.catalog_clone()
        state.tables["catalog_sighting"][f"{head_key(old)}:synthetic-playback"] = {
            "catalog": head_key(old),
            "identity": "synthetic-playback",
            "seen_count": 1,
        }
        await runtime._commit(state)
        before = await store.writer.fetchval(
            "SELECT count(*) FROM cc_object_change WHERE kind='catalog_entry'"
        )
        await activate_draft(runtime, draft)
        catalog = runtime.config.catalogs[0]
        assert catalog.version == old.version + 1
        assert {item.class_key for item in catalog.class_assignments} == {"damped", "offset"}
        entries = head(runtime.state, catalog)["entries"]
        assert len(entries) == 30
        written = await store.writer.fetchval(
            "SELECT count(*) FROM cc_object_change WHERE kind='catalog_entry'"
        )
        # The new catalog version holds exactly the moved entries, written in one save.
        assert written - before == 30
        await runtime.stop()
        runtime = Runtime(store, clock, type_registry())
        await runtime.start()
        assert runtime.config.catalogs[0].version == catalog.version
        assert len(head(runtime.state, runtime.config.catalogs[0])["entries"]) == 30
    finally:
        await runtime.stop()
        await store.close()
