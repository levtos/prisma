"""Catalog entry rows over preview and save (ADR 0035, #208)."""

import json
from time import perf_counter
from uuid import uuid4

import pytest

from core_contracts.clock import FakeClock
from core_contracts.extensions.catalog import managed_catalog
from core_contracts.freshness_templates import upgrade_document
from core_contracts.model import canonical
from core_contracts.object_storage import ObjectKey, ObjectKind
from core_contracts.persistence import PostgresStore
from core_contracts.runtime import Runtime
from core_contracts.testing.contract_types import type_registry
from core_contracts.text_rules import normalize_key

from .test_core import NOW
from .test_declarative import definition, registry, schema
from .test_managed_catalog import change, configured, lookup_rule, request
from .test_object_publication_postgres import seed_legacy
from .test_postgres import MIGRATIONS
from .test_postgres import database as database
from .test_runtime import obs
from .test_workbench_api import api_client

pytestmark = pytest.mark.postgres
CATALOG = {"catalog_id": "example.titles", "definition_version": 1}


def entry(key, **extra):
    row = {**change(key), **extra}
    master = row.get("master_key")
    return {
        **row,
        "tombstone": False,
        "display_name": "",
        "note": "",
        "master_identity": managed_catalog.identity("example", "music", "title", master)
        if master
        else None,
        "normalized_key": normalize_key(key),
    }


def ident(key):
    return managed_catalog.identity("example", "music", "title", key)


async def stocked(
    database, config, aiohttp_client, tmp_path, count=10_000, document_builder=configured
):
    clock = FakeClock(NOW)
    await seed_legacy(database, document_builder(config), clock)
    store = PostgresStore(database, MIGRATIONS, tls=False, object_storage=True)
    await store.open()
    runtime = Runtime(store, clock, type_registry())
    await runtime.start()
    catalog = runtime.config.catalogs[0]
    key = managed_catalog.head_key(catalog)
    await runtime.stop()
    classification = catalog.classification_schema.values[-1]
    rows = [entry(f"Synthetic {index:05}", classification=classification) for index in range(count)]
    rows += [
        entry("Synthetic Master", classification=classification),
        entry("Synthetic Variant", classification=None, master_key="Synthetic Master"),
    ]
    await store.writer.executemany(
        "INSERT INTO cc_object_catalog_entry (catalog_key,key,row_version,payload)"
        " VALUES ($1,$2,1,$3)",
        [(key, ident(row["key"]), canonical(row)) for row in rows],
    )
    # The startup check compares entry rows with their recorded history.
    await store.writer.executemany(
        "INSERT INTO catalog_entry_revision VALUES ($1,$2::jsonb)",
        [
            (
                f"{key}:1:{ident(row['key'])}",
                canonical(
                    {"catalog": key, "revision": 1, "identity": ident(row["key"]), "entry": row}
                ),
            )
            for row in rows
        ],
    )
    await store.writer.execute(
        "INSERT INTO catalog_content_revision VALUES ($1,$2::jsonb)",
        f"{key}:1",
        canonical({"catalog": key, "revision": 1, "parent_revision": 0, "changed": []}),
    )
    await store.writer.execute(
        "INSERT INTO cc_object_catalog_state (key,payload) VALUES ($1,$2)"
        " ON CONFLICT (key) DO UPDATE SET payload=EXCLUDED.payload",
        key,
        canonical(
            {
                "catalog_id": catalog.catalog_id,
                "definition_version": catalog.version,
                "definition_digest": managed_catalog.definition_digest(catalog),
                "revision": 1,
            }
        ),
    )
    await store.close()
    await store.open()
    runtime = Runtime(store, clock, type_registry())
    await runtime.start()
    api, client, admin = await api_client(runtime, aiohttp_client, tmp_path)
    return store, runtime, api, client, admin, key


async def preview(client, admin, changes, versions=None, defaults=()):
    body = {
        **CATALOG,
        "reason": "Synthetic",
        "changes": changes,
        "row_versions": versions or {},
        "defaults": defaults,
    }
    return await client.post("/api/v1/catalogs/rows/preview", json=body, headers=admin)


async def save(client, admin, body):
    command = {"preview_id": body["preview_id"], "request_id": str(uuid4())}
    return await client.post("/api/v1/catalogs/rows/save", json=command, headers=admin)


async def test_three_changes_in_ten_thousand_entries_write_three_rows(
    database, config, aiohttp_client, tmp_path, record_property
):
    store, runtime, api, client, admin, key = await stocked(
        database, config, aiohttp_client, tmp_path
    )
    try:
        legacy_heads = await store.writer.fetchval("SELECT count(*) FROM catalog_head")
        started = perf_counter()
        opened = await client.get(
            "/api/v1/catalogs/entry",
            params={**CATALOG, "identity": ident("Synthetic 00010")},
            headers=admin,
        )
        record_property("entry_open_ms", round((perf_counter() - started) * 1000, 2))
        assert opened.status == 200 and (await opened.json())["row_version"] == 1
        names = ["Synthetic 00010", "Synthetic 04321", "Synthetic 09999"]
        response = await preview(
            client, admin, [change(name, classification="other") for name in names]
        )
        assert response.status == 200, await response.text()
        body = await response.json()
        assert body["changed_count"] == 3
        counters = body["counters"]
        assert counters["written_entry_rows"] == 3
        assert counters["validated_entries"] == 3
        record_property("read_children", counters["read_children"])
        record_property("validated_entries", counters["validated_entries"])
        assert counters["read_children"] == 0 and counters["read_sightings"] == 0
        # The live system moves on: an observation and playback of an edited entry.
        await runtime.submit("observation", obs(runtime, True))
        await sight(runtime, key, "Synthetic 04321", seen_count=7)
        saved = await save(client, admin, body)
        assert saved.status == 200, await saved.text()
        revision = runtime.state.active_revision
        assert await store.writer.fetchval("SELECT count(*) FROM cc_object_change") == 3
        assert (
            await store.writer.fetchval(
                "SELECT count(*) FROM cc_object_catalog_entry WHERE row_version=$1", revision
            )
            == 3
        )
        assert await store.writer.fetchval("SELECT count(*) FROM catalog_head") == legacy_heads
        head = runtime.state.tables["catalog_head"][key]
        assert head["revision"] == 2
        assert head["entries"][ident("Synthetic 04321")]["classification"] == "other"
        assert len(head["entries"]) == 10_002
        played = runtime.state.tables["catalog_sighting"][f"{key}:{ident('Synthetic 04321')}"]
        assert played["seen_count"] == 7
        stored = json.loads(
            await store.writer.fetchval(
                "SELECT payload FROM cc_object_catalog_state WHERE key=$1", key
            )
        )
        assert stored["revision"] == 2
        record_property("preview_read_entry_rows", counters["direct_rows"])
        record_property("written_entry_rows", 3)
        record_property("written_change_log_rows", 3)
        record_property("written_catalog_state_rows", 1)
        started = perf_counter()
        single = await preview(client, admin, [change("Synthetic 00011", classification="other")])
        assert single.status == 200
        details = await single.json()
        assert details["changed_count"] == 1
        assert details["counters"]["direct_rows"] == 1
        single_save = await save(client, admin, details)
        record_property(
            "one_entry_preview_and_save_ms", round((perf_counter() - started) * 1000, 2)
        )
        assert single_save.status == 200
        assert await store.writer.fetchval("SELECT count(*) FROM cc_object_change") == 4
    finally:
        await runtime.stop()
        await store.close()

    await store.open()
    restarted = Runtime(store, FakeClock(NOW), type_registry())
    try:
        await restarted.start()
        head = restarted.state.tables["catalog_head"][key]
        assert head["revision"] == 3
        assert head["entries"][ident("Synthetic 00010")]["classification"] == "other"
        assert head["entries"][ident("Synthetic 00011")]["classification"] == "other"
    finally:
        await restarted.stop()
        await store.close()


async def test_row_conflicts_and_master_rules_have_reasons(
    database, config, aiohttp_client, tmp_path
):
    store, runtime, api, client, admin, key = await stocked(
        database, config, aiohttp_client, tmp_path, count=10
    )
    try:
        first = await preview(client, admin, [change("Synthetic 00001", classification="other")])
        second = await preview(client, admin, [change("Synthetic 00001", note="Synthetic note")])
        assert first.status == second.status == 200
        assert (await save(client, admin, await first.json())).status == 200
        late = await save(client, admin, await second.json())
        assert late.status == 409
        assert (await late.json())["error"] == "object_version_conflict"
        assert (await late.json())["details"]["object_id"] == ident("Synthetic 00001")

        opened = await preview(
            client,
            admin,
            [change("Synthetic 00002", classification="other")],
            {ident("Synthetic 00002"): 7},
        )
        assert opened.status == 409
        assert (await opened.json())["details"]["object_id"] == ident("Synthetic 00002")

        tombstone = await preview(client, admin, [change("Synthetic Master", tombstone=True)])
        assert tombstone.status == 409
        assert (await tombstone.json())["error"] == "catalog_master_invalid"
        assert await store.writer.fetchval("SELECT count(*) FROM cc_object_change") == 1

        # A variant of a discovered master saves the master with it (review #231 A).
        await sight(runtime, key, "Synthetic Studio", hierarchy_master=True)
        await sight(runtime, key, "Synthetic Scene", master_key="Synthetic Studio")
        joined = await preview(
            client,
            admin,
            [change("Synthetic Scene", classification=None, master_key="Synthetic Studio")],
        )
        assert joined.status == 200, await joined.text()
        assert (await joined.json())["changed_count"] == 2
        assert (await save(client, admin, await joined.json())).status == 200
        assert await store.writer.fetchval("SELECT count(*) FROM cc_object_change") == 3

        # A discovered variant leaves its discovered master (review #231 B).
        await sight(runtime, key, "Synthetic Studio Two", hierarchy_master=True)
        await sight(runtime, key, "Synthetic Clip", master_key="Synthetic Studio Two")
        alone = await preview(client, admin, [change("Synthetic Clip")])
        assert alone.status == 200, await alone.text()
        assert (await save(client, admin, await alone.json())).status == 200
    finally:
        await runtime.stop()
        await store.close()


async def test_mediathek_inheritance_preserves_existing_and_commits_defaults_with_titles(
    database, config, aiohttp_client, tmp_path
):
    output_schema = schema("number", unit="Punkte")
    template = definition(
        {**lookup_rule("Synthetic episode"), "class_key": "volume_offset", "schema": output_schema}
    )
    template.update(
        language_version=4,
        schema={"fields": {"value": output_schema}, "available_projection": ["value"]},
    )
    document = upgrade_document(configured(registry(config, template)), version=5)
    document["catalogs"][0]["class_assignments"] = [
        {"class_key": "volume_offset"},
        {"class_key": "light_look"},
    ]
    document["catalog_classes"] = [
        {
            "class_key": "volume_offset",
            "display_name": "Lautstärke",
            "kind": "integer",
            "default": 0,
            "minimum": -30,
            "maximum": 30,
            "unit": "Punkte",
        },
        {
            "class_key": "light_look",
            "display_name": "Lichtwahl",
            "kind": "enum",
            "default": "standard",
            "values": {
                "standard": {"display_name": "Standard", "description": "Gewöhnliches Licht"},
                "soft": {"display_name": "Sanft", "description": "Gedämpftes Licht"},
            },
        },
    ]
    clock = FakeClock(NOW)
    await seed_legacy(database, document, clock)
    legacy = PostgresStore(database, MIGRATIONS, tls=False)
    await legacy.open()
    runtime = Runtime(legacy, clock, type_registry())
    await runtime.start()
    root, episode = "Synthetic series", "Synthetic episode"
    metadata = {"app_id": "synthetic.film", "app_name": "Filmfunke", "media_kind": "series"}
    root_row = change(
        root, classification=None, class_values={"light_look": "soft"}, catalog_metadata=metadata
    )
    episode_row = change(
        episode,
        classification=None,
        master_key=root,
        catalog_metadata={**metadata, "media_season": 2, "media_episode": 1},
    )

    def effective():
        return runtime.snapshot()["contracts"]["fixture.echo"]["fields"]["value"]["value"]

    try:
        catalog = runtime.config.catalogs[0]
        key = managed_catalog.head_key(catalog)
        await runtime.submit(
            "catalog_write", {"request": request(runtime, [root_row, episode_row])}
        )
        await sight(runtime, key, episode, seen_count=3, master_key=root)
        before = managed_catalog.head(runtime.state, catalog)["entries"].copy()
        observed = runtime.state.tables["catalog_sighting"][f"{key}:{ident(episode)}"].copy()
        assert effective() == 0
    finally:
        await runtime.stop()
        await legacy.close()

    store = PostgresStore(database, MIGRATIONS, tls=False, object_storage=True)
    await store.open()
    runtime = Runtime(store, clock, type_registry())
    await runtime.start()
    try:
        _, client, admin = await api_client(runtime, aiohttp_client, tmp_path)
        assert runtime.state.tables["catalog_head"][key]["entries"] == before
        assert runtime.state.tables["catalog_sighting"][f"{key}:{ident(episode)}"] == observed
        assert effective() == 0
        app = {"scope": "example", "app": "synthetic.film", "class_values": {"volume_offset": -5}}
        device = {"scope": "example", "class_values": {"volume_offset": 4}}
        device_preview = await preview(client, admin, [], defaults=[device])
        assert device_preview.status == 200, await device_preview.text()
        assert (await save(client, admin, await device_preview.json())).status == 200
        assert effective() == 4
        app_preview = await preview(client, admin, [], defaults=[app])
        assert app_preview.status == 200, await app_preview.text()
        plan = await app_preview.json()
        assert plan["affected_contracts"] == ["fixture.echo"]
        assert plan["title_diff_count"] == 2
        assert effective() == 4
        saved = await save(client, admin, plan)
        assert saved.status == 200, await saved.text()
        assert effective() == -5
        assert await store.writer.fetchval("SELECT count(*) FROM cc_object_catalog_entry") == 2
        editor_query = {
            "catalog_id": CATALOG["catalog_id"],
            "definition_version": "1",
            "identity": ident(episode),
        }
        response = await client.get("/api/v1/catalogs/entry", params=editor_query, headers=admin)
        assert response.status == 200, await response.text()
        editor = await response.json()
        assert editor["class_origins"] == {"volume_offset": "app", "light_look": "inherited"}
        invalid = await preview(
            client,
            admin,
            [{**root_row, "class_values": {"light_look": "invented"}}],
            defaults=[{**app, "class_values": {"volume_offset": 1}}],
        )
        assert invalid.status == 409, await invalid.text()
        assert effective() == -5
        edited = {
            **episode_row,
            "class_values": {"volume_offset": -3, "light_look": "standard"},
            "media_kind_override": "other",
        }
        joint = await preview(
            client, admin, [edited], defaults=[{**app, "class_values": {"volume_offset": -7}}]
        )
        assert joint.status == 200, await joint.text()
        saved = await save(client, admin, await joint.json())
        assert saved.status == 200, await saved.text()
        assert effective() == -3
        refreshed = await client.get("/api/v1/catalogs/entry", params=editor_query, headers=admin)
        detail = await refreshed.json()
        assert detail["media_kind"] == "other"
        assert detail["effective_class_values"] == {"volume_offset": -3, "light_look": "standard"}
        reset = await preview(
            client, admin, [{**episode_row, "class_values": {}, "media_kind_override": None}]
        )
        assert reset.status == 200, await reset.text()
        assert (await save(client, admin, await reset.json())).status == 200
        assert effective() == -7
        assert runtime.state.tables["catalog_sighting"][f"{key}:{ident(episode)}"] == observed

        # A disappearing light choice remains on the original title and falls back.
        light = await store.get_object(ObjectKey(ObjectKind.CATALOG_CLASS, "light_look"))
        assert light is not None
        new_light = {**light.payload, "values": {"standard": light.payload["values"]["standard"]}}
        light_preview = await client.post(
            "/api/v1/catalogs/classes/preview",
            headers=admin,
            json={"class_key": "light_look", "row_version": light.version, "payload": new_light},
        )
        assert light_preview.status == 200, await light_preview.text()
        light_plan = await light_preview.json()
        assert light_plan["can_save"]
        dropped = await client.post(
            "/api/v1/catalogs/classes/save",
            headers=admin,
            json={"preview_id": light_plan["preview_id"], "request_id": str(uuid4())},
        )
        assert dropped.status == 200, await dropped.text()
        page = await client.get(
            "/api/v1/catalogs/care", params={**CATALOG, "media_kind": "series"}, headers=admin
        )
        assert page.status == 200, await page.text()
        care = {row["identity"]: row for row in (await page.json())["items"]}
        assert care[ident(root)]["unavailable_class_values"] == {"light_look": "soft"}
        assert care[ident(episode)]["effective_class_values"] == {
            "light_look": "standard",
            "volume_offset": -7,
        }
    finally:
        await runtime.stop()
        await store.close()

    await store.open()
    restarted = Runtime(store, clock, type_registry())
    try:
        await restarted.start()
        assert restarted.snapshot()["contracts"]["fixture.echo"]["fields"]["value"]["value"] == -7
        assert restarted.state.tables["catalog_sighting"][f"{key}:{ident(episode)}"] == observed
        assert (
            restarted.state.tables["catalog_head"][key]["entries"][ident(root)]
            == before[ident(root)]
        )
    finally:
        await restarted.stop()
        await store.close()


async def sight(runtime, key, name, **extra):
    """Commit a playback sighting as the system would (never a precondition)."""
    from core_contracts.extensions.catalog import managed_catalog

    master = extra.get("master_key")
    state = runtime.state.catalog_clone()
    state.tables["catalog_sighting"][f"{key}:{ident(name)}"] = {
        "catalog": key,
        "identity": ident(name),
        "key": name,
        "scope": "example",
        "media_type": "music",
        "signal_type": "title",
        "source": "synthetic",
        "first_seen": NOW.isoformat(),
        "last_seen": NOW.isoformat(),
        "seen_count": extra.pop("seen_count", 1),
        **extra,
        **(
            {"master_identity": managed_catalog.identity("example", "music", "title", master)}
            if master
            else {}
        ),
    }
    await runtime._commit(state)
