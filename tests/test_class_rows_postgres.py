"""Catalog classes as object rows: one class row, cascades only carrying entries (#208)."""

import copy
from uuid import uuid4

import pytest

from core_contracts.clock import FakeClock
from core_contracts.extensions.catalog.managed_catalog import head, identity
from core_contracts.freshness_templates import upgrade_document
from core_contracts.persistence import PostgresStore
from core_contracts.registry import registry_types
from core_contracts.runtime import Runtime
from core_contracts.testing.contract_types import type_registry

from .test_core import NOW
from .test_declarative import registry, schema
from .test_managed_catalog import change, configured, lookup_rule, request
from .test_object_publication_postgres import seed_legacy
from .test_postgres import MIGRATIONS
from .test_postgres import database as database
from .test_workbench_api import api_client

pytestmark = pytest.mark.postgres


def legend(name):
    return {"display_name": name, "description": f"Synthetic {name}"}


def look(*values, default="calm"):
    return {
        "class_key": "look",
        "display_name": "Look",
        "kind": "enum",
        "default": default,
        "values": {value: legend(value.title()) for value in values},
    }


def enum(*values):
    return schema("enum", value_catalog=sorted(values))


def document(config, *, logic=False, preferred=None, mapping=False, output="look"):
    """A template looks up the class ``look``; optional logic names ``dim`` explicitly."""
    values = ("bright", "calm", "dim")
    lookup = {**lookup_rule("Synthetic 0"), "class_key": "look", "schema": enum(*values)}
    template = {
        "type_id": "test.looks",
        "type_version": 1,
        "language_version": 4,
        "inputs": [{"name": "a", "schema": schema()}],
        "schema": {
            "fields": {"value": schema(), output: enum(*values)},
            "available_projection": ["value", output],
        },
        "outputs": {"value": {"op": "input", "name": "a"}, output: lookup},
    }
    if mapping:
        # A map over the looked-up class value names each value as a JSON key.
        template["schema"]["fields"]["level"] = schema("number")
        template["outputs"]["level"] = {
            "op": "map",
            "arg": copy.deepcopy(lookup),
            "schema": schema("number"),
            "entries": {'"bright"': 2, '"calm"': 0, '"dim"': 1},
        }
    if logic:
        template["schema"]["fields"]["fallback"] = enum(*values)
        template["outputs"]["fallback"] = {
            "op": "map",
            "arg": {"op": "input", "name": "a"},
            "schema": enum(*values),
            "entries": {"true": "dim", "false": "calm"},
        }
    if preferred is not None:
        template["parameter_schema"] = {"preferred": {"schema": schema("text"), "default": ""}}
    result = upgrade_document(configured(registry(copy.deepcopy(config), template)), version=5)
    result["catalogs"][0]["class_assignments"] = [{"class_key": "look"}]
    result["catalog_classes"] = [look(*values)]
    if preferred is not None:
        result["contracts"][0]["parameters"] = {"preferred": preferred}
    return result


async def started(database, config, **options):
    clock = FakeClock(NOW)
    await seed_legacy(database, document(config, **options), clock)
    store = PostgresStore(database, MIGRATIONS, tls=False, object_storage=True)
    await store.open()
    runtime = Runtime(store, clock, type_registry())
    await runtime.start()
    rows = [
        change(f"Synthetic {index}", classification=None, class_values={"look": value})
        for index, value in enumerate(["dim", "dim", "bright", "calm"])
    ]
    rows += [change(f"Synthetic plain {index}", classification=None) for index in range(20)]
    result = await runtime.submit("catalog_write", {"request": request(runtime, rows)})
    assert result["changed"] == len(rows)
    return store, runtime


async def counts(store):
    return {
        "changes": await store.writer.fetchval("SELECT count(*) FROM cc_object_change"),
        "classes": await store.writer.fetchval(
            "SELECT count(*) FROM cc_object_change WHERE kind = 'catalog_class'"
        ),
        "entries": await store.writer.fetchval(
            "SELECT count(*) FROM cc_object_change WHERE kind = 'catalog_entry'"
        ),
        "catalogs": await store.writer.fetchval(
            "SELECT count(*) FROM cc_object_change WHERE kind = 'catalog'"
        ),
    }


def delta(after, before):
    return {key: after[key] - before[key] for key in after}


async def post(client, admin, path, body):
    response = await client.post(f"/api/v1/catalogs/classes/{path}", json=body, headers=admin)
    return response.status, await response.json()


async def save(client, admin, path, body):
    status, preview = await post(client, admin, f"{path}preview", body)
    assert status == 200, preview
    assert preview["can_save"], preview["findings"]
    status, saved = await post(
        client,
        admin,
        f"{path}save",
        {"preview_id": preview["preview_id"], "request_id": str(uuid4())},
    )
    assert status == 200, saved
    return preview, saved


async def class_version(store, key):
    from core_contracts.object_storage import ObjectKey, ObjectKind

    row = await store.get_object(ObjectKey(ObjectKind.CATALOG_CLASS, key))
    return row.version if row is not None else None


async def test_new_value_is_one_class_row_and_reaches_the_resolved_schema(
    database, config, aiohttp_client, tmp_path
):
    store, runtime = await started(database, config)
    try:
        api, client, admin = await api_client(runtime, aiohttp_client, tmp_path)
        before = await counts(store)
        body = {
            "class_key": "look",
            "row_version": await class_version(store, "look"),
            "payload": look("bright", "calm", "dim", "warm"),
        }
        preview, saved = await save(client, admin, "", body)
        assert preview["entries"] == 0 and preview["templates"] == ["test.looks@1"]
        assert delta(await counts(store), before) == {
            "changes": 1,
            "classes": 1,
            "entries": 0,
            "catalogs": 0,
        }
        # Template and catalog keep their versions; the schema follows the class row.
        assert runtime.config.definitions[0].type_version == 1
        assert runtime.config.catalogs[0].version == 1
        types = registry_types(runtime.config, runtime.types)
        field = types.get("test.looks", 1).schema.fields["look"]
        assert "warm" in field.value_catalog
        assert runtime.state.tables["catalog_head"]  # still one in-memory head

        # Restart: the class row and the resolved schema come back from storage.
        await runtime.stop()
        runtime = Runtime(store, runtime.clock, type_registry())
        await runtime.start()
        types = registry_types(runtime.config, runtime.types)
        assert "warm" in types.get("test.looks", 1).schema.fields["look"].value_catalog
    finally:
        await runtime.stop()
        await store.close()


async def test_rename_and_removal_write_only_carrying_entries(
    database, config, aiohttp_client, tmp_path
):
    store, runtime = await started(database, config)
    try:
        api, client, admin = await api_client(runtime, aiohttp_client, tmp_path)
        catalog = runtime.config.catalogs[0]
        before = await counts(store)
        renamed = {
            "class_key": "look",
            "row_version": await class_version(store, "look"),
            "payload": look("bright", "calm", "soft"),
            "value_renames": {"dim": "soft"},
        }
        preview, saved = await save(client, admin, "", renamed)
        assert preview["entries"] == 2 and preview["renamed_values"] == {"dim": "soft"}
        # One class row and exactly the two entries that carried the value.
        assert delta(await counts(store), before) == {
            "changes": 3,
            "classes": 1,
            "entries": 2,
            "catalogs": 0,
        }
        entries = head(runtime.state, catalog)["entries"]
        first = identity("example", "music", "title", "Synthetic 0")
        assert entries[first]["class_values"] == {"look": "soft"}

        before = await counts(store)
        removed = {
            "class_key": "look",
            "row_version": await class_version(store, "look"),
            "payload": look("calm", "soft"),
        }
        preview, saved = await save(client, admin, "", removed)
        assert preview["removed_values"] == ["bright"] and preview["entries"] == 1
        assert delta(await counts(store), before)["entries"] == 1
        third = identity("example", "music", "title", "Synthetic 2")
        assert "look" not in head(runtime.state, catalog)["entries"][third].get("class_values", {})
    finally:
        await runtime.stop()
        await store.close()


@pytest.mark.parametrize("options", [{"logic": True}, {"preferred": "dim"}, {"mapping": True}])
async def test_a_value_named_by_template_logic_or_a_contract_blocks_the_save(
    database, config, aiohttp_client, tmp_path, options
):
    store, runtime = await started(database, config, **options)
    try:
        api, client, admin = await api_client(runtime, aiohttp_client, tmp_path)
        before = await counts(store)
        body = {
            "class_key": "look",
            "row_version": await class_version(store, "look"),
            "payload": look("bright", "calm"),
        }
        status, preview = await post(client, admin, "preview", body)
        assert status == 200 and not preview["can_save"] and "preview_id" not in preview
        kinds = {(item["kind"], item.get("value")) for item in preview["findings"]}
        expected = "contract" if "preferred" in options else "template"
        assert (expected, "dim") in kinds
        assert preview["templates"] == ["test.looks@1"]
        assert await counts(store) == before
    finally:
        await runtime.stop()
        await store.close()


async def test_a_class_change_makes_an_open_contract_preview_stale(
    database, config, aiohttp_client, tmp_path
):
    """Auflage 1: the class row version is a precondition of a contract save."""
    store, runtime = await started(database, config)
    try:
        api, client, admin = await api_client(runtime, aiohttp_client, tmp_path)
        from core_contracts.object_storage import ObjectKey, ObjectKind

        contract = await store.get_object(ObjectKey(ObjectKind.CONTRACT, "fixture.echo"))
        payload = {**contract.payload, "display_name": "Synthetic edited"}
        response = await client.post(
            "/api/v1/registry/objects/contract/fixture.echo/preview",
            json={"row_version": contract.version, "payload": payload},
            headers=admin,
        )
        assert response.status == 200, await response.text()
        opened = await response.json()
        await save(
            client,
            admin,
            "",
            {
                "class_key": "look",
                "row_version": await class_version(store, "look"),
                "payload": look("bright", "calm", "dim", "warm"),
            },
        )
        response = await client.post(
            "/api/v1/registry/objects/contract/fixture.echo/save",
            json={"preview_id": opened["preview_id"], "request_id": str(uuid4())},
            headers=admin,
        )
        assert response.status == 409, await response.text()
        assert "object_version_conflict" in await response.text()
    finally:
        await runtime.stop()
        await store.close()


async def test_new_class_and_one_entry_assignment_need_no_schema_change(
    database, config, aiohttp_client, tmp_path
):
    """Benni's acceptance: one class row, one catalog row, one entry row, no DDL."""
    store, runtime = await started(database, config)
    try:
        api, client, admin = await api_client(runtime, aiohttp_client, tmp_path)
        tables = await store.writer.fetchval(
            "SELECT count(*) FROM information_schema.columns WHERE table_schema = 'public'"
        )
        before = await counts(store)
        mood = {
            "class_key": "mood",
            "display_name": "Stimmung",
            "kind": "boolean",
            "default": False,
        }
        await save(client, admin, "", {"class_key": "mood", "payload": mood})
        from core_contracts.extensions.catalog.managed_catalog import head_key
        from core_contracts.object_storage import ObjectKey, ObjectKind

        catalog = runtime.config.catalogs[0]
        row = await store.get_object(ObjectKey(ObjectKind.CATALOG, head_key(catalog)))
        await save(
            client,
            admin,
            "assignment/",
            {
                "catalog_id": catalog.catalog_id,
                "definition_version": catalog.version,
                "class_key": "mood",
                "assigned": True,
                "row_version": row.version,
            },
        )
        assert runtime.config.catalogs[0].version == catalog.version
        revision = head(runtime.state, runtime.config.catalogs[0])["revision"]
        body = request(
            runtime,
            [
                change(
                    "Synthetic plain 3",
                    classification=None,
                    class_values={"mood": True},
                )
            ],
            revision=revision,
        )
        assert (await runtime.submit("catalog_write", {"request": body}))["changed"] == 1
        assert delta(await counts(store), before) == {
            "changes": 3,
            "classes": 1,
            "entries": 1,
            "catalogs": 1,
        }
        assert (
            await store.writer.fetchval(
                "SELECT count(*) FROM information_schema.columns WHERE table_schema = 'public'"
            )
            == tables
        )
        # The class value is searchable over the class index.
        found = await store.class_key_entries([head_key(catalog)], "mood")
        assert found == {
            (head_key(catalog), identity("example", "music", "title", "Synthetic plain 3"))
        }

        # Withdrawing the class clears exactly the entry that carries it.
        row = await store.get_object(ObjectKey(ObjectKind.CATALOG, head_key(catalog)))
        before = await counts(store)
        preview, _ = await save(
            client,
            admin,
            "assignment/",
            {
                "catalog_id": catalog.catalog_id,
                "definition_version": catalog.version,
                "class_key": "mood",
                "assigned": False,
                "row_version": row.version,
            },
        )
        assert preview["entries"] == 1
        assert delta(await counts(store), before) == {
            "changes": 2,
            "classes": 0,
            "entries": 1,
            "catalogs": 1,
        }
    finally:
        await runtime.stop()
        await store.close()


@pytest.mark.parametrize("output", ["look", "mood_look"])
async def test_contracts_stay_editable_after_a_new_value_and_lineage_matches_a_restart(
    database, config, aiohttp_client, tmp_path, output
):
    """Review #238 B1, S1b and S2: validation, field resolution and refresh lineage."""
    store, runtime = await started(database, config, output=output)
    try:
        api, client, admin = await api_client(runtime, aiohttp_client, tmp_path)
        await save(
            client,
            admin,
            "",
            {
                "class_key": "look",
                "row_version": await class_version(store, "look"),
                "payload": look("bright", "calm", "dim", "warm"),
            },
        )
        types = registry_types(runtime.config, runtime.types)
        assert "warm" in types.get("test.looks", 1).schema.fields[output].value_catalog
        # The incremental fingerprints equal a full computation, as after a restart.
        live = runtime._evaluation_plan(runtime.state, runtime.config)
        runtime._plans.clear()
        full = runtime._evaluation_plan(runtime.state, runtime.config)
        assert live.fingerprints == full.fingerprints
        assert live.refresh_fingerprints == full.refresh_fingerprints

        from core_contracts.object_storage import ObjectKey, ObjectKind

        contract = await store.get_object(ObjectKey(ObjectKind.CONTRACT, "fixture.echo"))
        response = await client.post(
            "/api/v1/registry/objects/contract/fixture.echo/preview",
            json={
                "row_version": contract.version,
                "payload": {**contract.payload, "display_name": "Synthetic edited"},
            },
            headers=admin,
        )
        assert response.status == 200, await response.text()
        opened = await response.json()
        response = await client.post(
            "/api/v1/registry/objects/contract/fixture.echo/save",
            json={"preview_id": opened["preview_id"], "request_id": str(uuid4())},
            headers=admin,
        )
        assert response.status == 200, await response.text()
    finally:
        await runtime.stop()
        await store.close()


async def test_tombstones_lose_removed_values_and_the_writer_restarts(
    database, config, aiohttp_client, tmp_path
):
    """Review #238 B2: startup validates every stored entry, tombstones included."""
    store, runtime = await started(database, config)
    try:
        api, client, admin = await api_client(runtime, aiohttp_client, tmp_path)
        catalog = runtime.config.catalogs[0]
        revision = head(runtime.state, catalog)["revision"]
        gone = change("Synthetic 1", classification=None, class_values={"look": "dim"})
        body = request(runtime, [{**gone, "tombstone": True}], revision=revision)
        assert (await runtime.submit("catalog_write", {"request": body}))["changed"] == 1
        before = await counts(store)
        preview, _ = await save(
            client,
            admin,
            "",
            {
                "class_key": "look",
                "row_version": await class_version(store, "look"),
                "payload": look("bright", "calm"),
            },
        )
        # Preview and save agree: both carrying entries, the tombstone among them.
        assert preview["entries"] == 2
        assert delta(await counts(store), before)["entries"] == 2
        await runtime.stop()
        runtime = Runtime(store, runtime.clock, type_registry())
        await runtime.start()
        entry = head(runtime.state, runtime.config.catalogs[0])["entries"][
            identity("example", "music", "title", "Synthetic 1")
        ]
        assert entry["tombstone"] and "look" not in entry.get("class_values", {})
    finally:
        await runtime.stop()
        await store.close()
