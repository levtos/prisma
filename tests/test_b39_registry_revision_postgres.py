"""The workbench revision stays current through migration and real row writes."""

from uuid import uuid4

import pytest

from core_contracts.clock import FakeClock
from core_contracts.extensions.catalog.managed_catalog import head_key, identity
from core_contracts.persistence import PostgresStore
from core_contracts.runtime import Runtime
from core_contracts.testing.contract_types import type_registry

from .conftest import activate
from .test_catalog_scope import write
from .test_catalog_scope_rows_postgres import playback, sighting
from .test_class_migration_rows_postgres import OFFSET, document
from .test_core import NOW
from .test_managed_catalog import change
from .test_object_storage_postgres import b37_schema as b37_schema
from .test_postgres import MIGRATIONS
from .test_postgres import database as database
from .test_title_sync import mapping, observed
from .test_workbench_api import api_client

pytestmark = pytest.mark.postgres


async def test_migrated_workbench_keeps_the_committed_revision(
    database, b37_schema, config, aiohttp_client, tmp_path
):
    registry = document(config)
    legacy = PostgresStore(database, b37_schema, tls=False)
    clock = FakeClock(NOW)
    await legacy.open()
    runtime = Runtime(legacy, clock, type_registry())
    try:
        await runtime.start()
        await activate(runtime, registry)
        await runtime.submit("draft_create", {"config": registry, "draft_id": "synthetic-old"})
        catalog = runtime.config.catalogs[0]
        await write(
            runtime,
            catalog,
            [
                change("Synthetic First", classification=None, class_values={"damped": True}),
                change("Synthetic Move", scope="default", classification=None),
            ],
        )
        initial = runtime.state.active_revision
    finally:
        await runtime.stop()
        await legacy.close()

    store = PostgresStore(database, MIGRATIONS, tls=False, object_storage=True)
    await store.open()
    runtime = Runtime(store, clock, type_registry())
    await runtime.start()
    try:
        assert await store.writer.fetchval("SELECT to_regclass('cc_pre_b38_cc_meta')")
        assert runtime.state.tables["registry_draft"]["synthetic-old"]["lifecycle"] == "archived"
        api, client, headers = await api_client(runtime, aiohttp_client, tmp_path)

        async def get(path):
            response = await client.get("/api/v1/" + path, headers=headers)
            assert response.status == 200, await response.text()
            return await response.json()

        async def post(path, body, status=200):
            response = await client.post("/api/v1/" + path, headers=headers, json=body)
            assert response.status == status, await response.text()
            return await response.json()

        async def active():
            current = await get("registry/active")
            assert current["revision"] == runtime.state.active_revision
            assert current["revision"] == await store.writer.fetchval(
                "SELECT registry_version FROM cc_object_state WHERE singleton"
            )
            return current

        async def change_entry(version, name):
            lookup = identity("example", "music", "title", "Synthetic First")
            row = await get(
                f"catalogs/entry?catalog_id=example.titles&definition_version={version}&identity={lookup}"
            )
            preview = await post(
                "catalogs/rows/preview",
                {
                    "catalog_id": "example.titles",
                    "definition_version": version,
                    "reason": "Synthetic regression",
                    "row_versions": {lookup: row["row_version"]},
                    "changes": [
                        change(
                            "Synthetic First",
                            classification=None,
                            class_values={"damped": True},
                            display_name=name,
                        )
                    ],
                },
            )
            return await post(
                "catalogs/rows/save",
                {"preview_id": preview["preview_id"], "request_id": str(uuid4())},
            )

        contract = "registry/objects/contract/fixture.echo"

        async def contract_preview(name):
            row = await get(contract)
            return await post(
                contract + "/preview",
                {
                    "row_version": row["row_version"],
                    "payload": {**row["payload"], "display_name": name},
                },
            )

        async def save(plan, status=200):
            return await post(
                contract + "/save",
                {"preview_id": plan["preview_id"], "request_id": str(uuid4())},
                status,
            )

        before = await active()
        assert before["revision"] == initial
        paths = ("registry/active/export", "sources", "bindings", "types", "capabilities")
        metadata = {path: await get(path) for path in paths}
        unchanged_config = runtime.config
        assert (await change_entry(1, "Synthetic Edited"))["changed"] == 1
        assert runtime.config is unchanged_config
        after_entry = await active()
        assert (
            after_entry["revision"] == initial + 1 and after_entry["checksum"] == before["checksum"]
        )
        assert {path: await get(path) for path in paths} == metadata
        await save(await contract_preview("Synthetic Contract"))
        after_contract = await active()
        assert after_contract["revision"] == initial + 2
        assert (await get("registry/active/export"))["contracts"][0][
            "display_name"
        ] == "Synthetic Contract"
        assert await get("registry/drafts") == []

        await runtime.stop()
        await store.close()
        await store.open()
        runtime = Runtime(store, clock, type_registry())
        await runtime.start()
        api, client, headers = await api_client(runtime, aiohttp_client, tmp_path / "restart")
        assert (await active())["revision"] == after_contract["revision"]

        revision = (await active())["revision"]
        migration = await post(
            "catalogs/classes/migration",
            {
                "expected_active_revision": revision,
                "catalog_classes": [
                    *registry["catalog_classes"],
                    {**OFFSET, "class_key": "volume_offset"},
                ],
                "assignments": {
                    "example.titles": [{"class_key": "damped"}, {"class_key": "volume_offset"}]
                },
            },
        )
        batch = await post(
            "registry/batch/preview",
            {
                "expected_active_revision": revision,
                "portable": {
                    "package": migration["package"],
                    "resolutions": migration["resolutions"],
                    "plan_digest": migration["preview"]["plan_digest"],
                },
            },
        )
        moved = await post(
            "registry/batch/save",
            {"preview_id": batch["preview_id"], "request_id": str(uuid4())},
        )
        assert moved["revision"] == revision + 1
        assert await get("registry/drafts") == []

        async def read_titles():
            return {"version": 3, "entries": [observed("Synthetic Title Source")]}

        api.title_reader = read_titles
        title_mapping = mapping()
        target = next(iter(title_mapping["mappings"].values()))
        target.update(scope="example", definition_version=2)
        title_plan = await post(
            "title-sync/preview",
            {
                "expected_active_revision": (await active())["revision"],
                "mapping": title_mapping,
                "expected_mapping_version": 0,
            },
        )
        assert title_plan["can_apply"], title_plan["error_groups"]
        page = await get(f"title-sync/page?plan_id={title_plan['plan_id']}")
        assert page["page"] == 1
        title_saved = await post(
            "title-sync/apply",
            {
                "plan_id": page["plan_id"],
                "plan_digest": page["plan_digest"],
                "request_id": str(uuid4()),
            },
        )
        assert title_saved["complete"] and title_saved["changed"] > 0

        catalog = next(
            item
            for item in runtime.config.catalogs
            if item.catalog_id == "example.titles" and item.version == 2
        )
        key, value = sighting(head_key(catalog), "Synthetic Cleanup", "example", 1)
        await playback(runtime, key, value)
        cleanup_request = {"catalog_id": catalog.catalog_id, "definition_version": catalog.version}
        cleanup = await post("catalogs/cleanup/preview", cleanup_request)
        selection = await post(
            "catalogs/cleanup/preview",
            {
                **cleanup_request,
                "plan_id": cleanup["plan_id"],
                "selected": [value["identity"]],
                "reset_counters": False,
            },
        )
        cleaned = await post(
            "catalogs/cleanup/apply",
            {
                "plan_id": selection["plan_id"],
                "plan_digest": selection["plan_digest"],
                "confirmed": True,
                "request_id": str(uuid4()),
            },
        )
        assert cleaned["removed"] == 1

        revision = (await active())["revision"]
        repair_request = {"expected_active_revision": revision, "clear_pc": False}
        repair = await post("catalogs/scope/preview", repair_request)
        assert not repair["complete"]
        repair_save = {
            **repair_request,
            "plan_digest": repair["plan_digest"],
            "request_id": str(uuid4()),
            "confirmed": True,
        }
        assert (await post("catalogs/scope/apply", repair_save))["complete"]
        assert (await change_entry(2, "Synthetic Edited Again"))["changed"] == 1
        assert (await post("catalogs/scope/apply", repair_save))["complete"]
        stale = await post("catalogs/scope/preview", repair_request, status=409)
        assert stale["error"] == "active_revision_conflict"
        assert stale["details"] == {
            "expected_revision": revision,
            "current_revision": (await active())["revision"],
        }

        first = await contract_preview("Synthetic First Writer")
        second = await contract_preview("Synthetic Second Writer")
        await save(first)
        conflict = await save(second, status=409)
        assert conflict["error"] == "object_version_conflict"
        assert conflict["details"]["object_id"] == "fixture.echo"
        assert conflict["details"]["current_version"] == (await active())["revision"]
    finally:
        await runtime.stop()
        await store.close()
