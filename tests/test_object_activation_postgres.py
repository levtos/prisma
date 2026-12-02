"""Draft activation and import write exactly the changed objects on row storage (#208)."""

import copy
import json
from pathlib import Path
from uuid import uuid4

import pytest

from core_contracts.clock import FakeClock
from core_contracts.extensions.catalog.managed_catalog import head
from core_contracts.persistence import PostgresStore
from core_contracts.registry import storage_document
from core_contracts.runtime import Runtime
from core_contracts.testing.contract_types import type_registry

from .conftest import activate, activate_draft
from .test_core import NOW
from .test_managed_catalog import change, configured, request
from .test_object_publication_postgres import seed_legacy
from .test_portable import export, plan, stage
from .test_postgres import MIGRATIONS
from .test_postgres import database as database

pytestmark = pytest.mark.postgres


async def changes(store):
    rows = await store.writer.fetch(
        "SELECT kind, count(*) AS n FROM cc_object_change GROUP BY kind"
    )
    return {row["kind"]: row["n"] for row in rows}


def delta(after, before):
    return {k: after.get(k, 0) - before.get(k, 0) for k in after.keys() | before.keys()} | {}


async def opened(database, config):
    clock = FakeClock(NOW)
    await seed_legacy(database, configured(config), clock)
    store = PostgresStore(database, MIGRATIONS, tls=False, object_storage=True)
    await store.open()
    runtime = Runtime(store, clock, type_registry())
    await runtime.start()
    rows = [change(f"Synthetic {index}") for index in range(5)]
    await runtime.submit("catalog_write", {"request": request(runtime, rows)})
    return store, runtime


async def test_first_configuration_can_be_saved_without_a_draft(database, aiohttp_client, tmp_path):
    from .test_workbench_api import api_client

    fixture = Path(__file__).resolve().parents[1] / "dev/fixtures/container-registry.json"
    document = json.loads(fixture.read_text(encoding="utf-8"))
    store = PostgresStore(database, MIGRATIONS, tls=False, object_storage=True)
    await store.open()
    runtime = Runtime(store, FakeClock(NOW), type_registry())
    try:
        await runtime.start()
        _, client, headers = await api_client(runtime, aiohttp_client, tmp_path)
        response = await client.post(
            "/api/v1/registry/batch/preview",
            json={"expected_active_revision": 0, "config": document},
            headers=headers,
        )
        assert response.status == 200, await response.text()
        batch = await response.json()
        response = await client.post(
            "/api/v1/registry/batch/save",
            json={
                "preview_id": batch["preview_id"],
                "request_id": str(uuid4()),
                "confirm_retention": True,
            },
            headers=headers,
        )
        assert response.status == 200, await response.text()
        assert (await response.json())["revision"] == 1
        assert runtime.config.fingerprint_version == 4
        assert not runtime.state.tables["registry_draft"]
        assert (await changes(store))["contract"] == 1
    finally:
        await runtime.stop()
        await store.close()


async def test_draft_activation_writes_only_changed_objects_and_survives_restart(database, config):
    store, runtime = await opened(database, config)
    try:
        before = await changes(store)
        document = copy.deepcopy(storage_document(runtime.config))
        second = {**copy.deepcopy(document["contracts"][0]), "contract_id": "fixture.second"}
        document["contracts"].append(second)
        document["sources"][0]["display_name"] = "Synthetic renamed source"
        await activate(runtime, document)
        assert {k: v for k, v in delta(await changes(store), before).items() if v} == {
            "contract": 1,
            "source": 1,
        }
        assert [c.contract_id for c in runtime.config.contracts] == [
            "fixture.echo",
            "fixture.second",
        ]
        active = storage_document(runtime.config)
        await runtime.stop()
        runtime = Runtime(store, runtime.clock, type_registry())
        await runtime.start()
        assert storage_document(runtime.config) == active
        assert runtime.state.tables["contract_state_current"]["fixture.second"]
        with pytest.raises(ValueError, match="registry_rollback_unavailable"):
            await runtime.submit(
                "rollback",
                {"revision": 1, "expected_active_revision": runtime.state.active_revision},
            )
    finally:
        await runtime.stop()
        await store.close()


async def test_import_restores_only_the_changed_catalog_entry(database, config):
    store, runtime = await opened(database, config)
    try:
        package = await export(runtime)
        catalog = runtime.config.catalogs[0]
        revision = head(runtime.state, catalog)["revision"]
        edited = request(runtime, [change("Synthetic 2", classification="other")], revision)
        assert (await runtime.submit("catalog_write", {"request": edited}))["changed"] == 1
        before = await changes(store)
        preview = await plan(runtime, package)
        # The edited entry differs from the file; the import takes the file's version.
        resolutions = {key: "file" for key in preview["unresolved"]}
        assert len(resolutions) == 1
        preview = await plan(runtime, package, resolutions=resolutions)
        assert preview["unresolved"] == []
        draft = await stage(runtime, package, preview, resolutions=resolutions)
        await activate_draft(runtime, draft)
        assert {k: v for k, v in delta(await changes(store), before).items() if v} == {
            "catalog_entry": 1
        }
        entries = head(runtime.state, runtime.config.catalogs[0])["entries"]
        assert {row["classification"] for row in entries.values()} == {"example"}
        await runtime.stop()
        runtime = Runtime(store, runtime.clock, type_registry())
        await runtime.start()
        entries = head(runtime.state, runtime.config.catalogs[0])["entries"]
        assert {row["classification"] for row in entries.values()} == {"example"}
    finally:
        await runtime.stop()
        await store.close()


async def test_batch_preview_and_save_are_atomic_and_do_not_create_drafts(
    database, config, aiohttp_client, tmp_path
):
    from uuid import uuid4

    from .test_runtime import obs
    from .test_workbench_api import api_client

    store, runtime = await opened(database, config)
    try:
        _, client, headers = await api_client(runtime, aiohttp_client, tmp_path)
        revision = runtime.state.active_revision
        original_drafts = set(runtime.state.tables["registry_draft"])
        current = copy.deepcopy(storage_document(runtime.config))
        current["contracts"][0]["display_name"] = "Synthetic batch contract"
        current["sources"][0]["display_name"] = "Synthetic batch source"
        before = await changes(store)
        response = await client.post(
            "/api/v1/registry/batch/preview",
            json={"config": current, "expected_active_revision": revision},
            headers=headers,
        )
        assert response.status == 200
        plan = await response.json()
        assert plan["diff"]["objects"]["contracts"]["changed"] == ["fixture.echo"]
        assert await changes(store) == before
        await runtime.submit("observation", obs(runtime))
        body = {"preview_id": plan["preview_id"], "request_id": str(uuid4())}
        response = await client.post("/api/v1/registry/batch/save", json=body, headers=headers)
        assert response.status == 200
        result = await response.json()
        assert result["revision"] == revision + 1
        assert set(runtime.state.tables["registry_draft"]) == original_drafts
        assert delta(await changes(store), before) == {
            "catalog_entry": 0,
            "contract": 1,
            "source": 1,
        }
        assert runtime.config.contracts[0].display_name == "Synthetic batch contract"
        runtime = await restarted(store, runtime)
        assert runtime.config.sources[0].display_name == "Synthetic batch source"
        _, client, headers = await api_client(runtime, aiohttp_client, tmp_path)
        response = await client.post("/api/v1/registry/batch/save", json=body, headers=headers)
        assert response.status == 200 and await response.json() == result
    finally:
        await runtime.stop()
        await store.close()


async def test_batch_portable_import_keeps_new_observations_and_changes_one_entry(
    database, config, aiohttp_client, tmp_path
):
    from uuid import uuid4

    from .test_runtime import obs
    from .test_workbench_api import api_client

    store, runtime = await opened(database, config)
    try:
        _, client, headers = await api_client(runtime, aiohttp_client, tmp_path)
        package = await export(runtime)
        catalog = runtime.config.catalogs[0]
        revision = head(runtime.state, catalog)["revision"]
        edited = request(runtime, [change("Synthetic 2", classification="other")], revision)
        await runtime.submit("catalog_write", {"request": edited})
        comparison = await plan(runtime, package)
        resolutions = {item: "file" for item in comparison["unresolved"]}
        preview = await client.post(
            "/api/v1/portable/preview",
            json={"package": package, "resolutions": resolutions, "apply_to_active": True},
            headers=headers,
        )
        assert preview.status == 200
        comparison = await preview.json()
        before = await changes(store)
        drafts = set(runtime.state.tables["registry_draft"])
        response = await client.post(
            "/api/v1/registry/batch/preview",
            json={
                "expected_active_revision": runtime.state.active_revision,
                "portable": {"preview_id": comparison["preview_id"]},
            },
            headers=headers,
        )
        assert response.status == 200
        batch = await response.json()
        runtime.clock.advance(1)
        await runtime.submit("observation", obs(runtime))
        await runtime.submit("tick")
        observation = runtime.state.peek("source_observation_current", "binding.a")
        assert observation is not None
        response = await client.post(
            "/api/v1/registry/batch/save",
            json={"preview_id": batch["preview_id"], "request_id": str(uuid4())},
            headers=headers,
        )
        assert response.status == 200
        assert set(runtime.state.tables["registry_draft"]) == drafts
        assert delta(await changes(store), before) == {"catalog_entry": 1}
        assert runtime.state.peek("source_observation_current", "binding.a") == observation
        entries = head(runtime.state, runtime.config.catalogs[0])["entries"]
        assert {row["classification"] for row in entries.values()} == {"example"}
    finally:
        await runtime.stop()
        await store.close()


async def restarted(store, runtime):
    await runtime.stop()
    runtime = Runtime(store, runtime.clock, type_registry())
    await runtime.start()
    return runtime


async def test_unchanged_draft_activates_and_the_writer_keeps_running(database, config):
    """Review #239 B1: an activation without row changes takes the next version."""
    store, runtime = await opened(database, config)
    try:
        revision = runtime.state.active_revision
        before = await changes(store)
        await activate(runtime, copy.deepcopy(storage_document(runtime.config)))
        assert runtime.state.active_revision == revision + 1
        assert runtime.persistence
        assert {k: v for k, v in delta(await changes(store), before).items() if v} == {}
        catalog = runtime.config.catalogs[0]
        body = request(
            runtime, [change("Synthetic late")], head(runtime.state, catalog)["revision"]
        )
        assert (await runtime.submit("catalog_write", {"request": body}))["changed"] == 1
        runtime = await restarted(store, runtime)
        assert runtime.state.active_revision == revision + 2
    finally:
        await runtime.stop()
        await store.close()


async def test_added_rows_keep_document_order_and_an_open_draft_survives_restart(database, config):
    """Review #239 B2: storage appends new rows in document order."""
    store, runtime = await opened(database, config)
    try:
        document = copy.deepcopy(storage_document(runtime.config))
        base = document["contracts"][0]
        for name in ("fixture.zeta", "fixture.alpha"):
            document["contracts"].append({**copy.deepcopy(base), "contract_id": name})
        await activate(runtime, document)
        order = [c.contract_id for c in runtime.config.contracts]
        assert order == ["fixture.echo", "fixture.zeta", "fixture.alpha"]
        checksum = runtime.state.registry_head()["checksum"]
        later = copy.deepcopy(storage_document(runtime.config))
        later["sources"][0]["display_name"] = "Synthetic later"
        draft = await runtime.submit("draft_create", {"config": later})
        runtime = await restarted(store, runtime)
        assert [c.contract_id for c in runtime.config.contracts] == order
        assert runtime.state.registry_head()["checksum"] == checksum
        await activate_draft(runtime, draft)
        assert runtime.config.sources[0].display_name == "Synthetic later"
    finally:
        await runtime.stop()
        await store.close()


async def test_row_mode_exposes_only_template_drafts(database, config, aiohttp_client, tmp_path):
    from .test_declarative import definition
    from .test_workbench_api import api_client

    store, runtime = await opened(database, config)
    try:
        _, client, headers = await api_client(runtime, aiohttp_client, tmp_path)
        base = storage_document(runtime.config)
        revision = runtime.state.active_revision
        url = "/api/v1/registry/drafts"
        other = copy.deepcopy(base)
        other["contracts"][0]["display_name"] = "Synthetic change outside the template"
        refused = await client.post(
            url, json={"config": other, "expected_active_revision": revision}, headers=headers
        )
        assert (await refused.json())["error"] == "template_draft_only"
        draft = await client.post(
            url,
            json={
                "config": {**base, "definitions": [definition()]},
                "expected_active_revision": revision,
            },
            headers=headers,
        )
        assert draft.status == 200, await draft.text()
        saved = await draft.json()
        assert saved["purpose"] == "templates"
        opened_drafts = await client.get(url, headers=headers)
        assert [item["draft_id"] for item in await opened_drafts.json()] == [saved["draft_id"]]
        archived = await client.get(url, params={"lifecycle": "completed"}, headers=headers)
        assert archived.status == 200 and await archived.json() == []
    finally:
        await runtime.stop()
        await store.close()


async def test_template_versions_activated_on_row_storage_stay_immutable(database, config):
    """Review #239 B3: a written template version cannot be overwritten later."""
    from .test_declarative import definition, literal, registry

    store, runtime = await opened(database, config)
    try:
        current = copy.deepcopy(storage_document(runtime.config))
        # The fixture contract takes the template; source and binding follow its input.
        document = registry(current, definition())
        document["fingerprint_version"] = runtime.config.fingerprint_version
        before = await changes(store)
        await activate(runtime, document)
        assert delta(await changes(store), before)["definition"] == 1
        changed = copy.deepcopy(storage_document(runtime.config))
        changed["definitions"][0]["outputs"]["value"] = literal(True)
        with pytest.raises(Exception, match="immutable"):
            await activate(runtime, changed)
        assert (
            await store.definition("test.declarative", 1)
            == storage_document(runtime.config)["definitions"][0]
        )
    finally:
        await runtime.stop()
        await store.close()


async def test_map_catalogs_activate_through_entry_rows(database, config):
    """Review #239 S1: map catalog entries are rows without a head state."""
    store, runtime = await opened(database, config)
    try:
        document = copy.deepcopy(storage_document(runtime.config))
        document["catalogs"].append(
            {
                "catalog_id": "example.map",
                "kind": "map",
                "version": 1,
                "entries": {"synthetic-a": "on", "synthetic-b": "off"},
            }
        )
        before = await changes(store)
        await activate(runtime, document)
        assert {k: v for k, v in delta(await changes(store), before).items() if v} == {
            "catalog": 1,
            "catalog_entry": 2,
        }
        runtime = await restarted(store, runtime)
        maps = [c for c in runtime.config.catalogs if c.catalog_id == "example.map"]
        assert maps and maps[0].entries == {"synthetic-a": "on", "synthetic-b": "off"}
        document = copy.deepcopy(storage_document(runtime.config))
        target = next(c for c in document["catalogs"] if c["catalog_id"] == "example.map")
        target["version"] = 2
        target["entries"] = {"synthetic-a": "off"}
        before = await changes(store)
        await activate(runtime, document)
        # Version 2 is a new catalog row with its own entries; version 1 leaves with its rows.
        assert delta(await changes(store), before)["catalog_entry"] == 3
        runtime = await restarted(store, runtime)
        maps = [c for c in runtime.config.catalogs if c.catalog_id == "example.map"]
        assert [(c.version, c.entries) for c in maps] == [(2, {"synthetic-a": "off"})]
    finally:
        await runtime.stop()
        await store.close()
