"""Complete contract rows over preview and save (ADR 0035, #208)."""

import json
from collections import Counter
from time import perf_counter
from uuid import uuid4

import asyncpg
import pytest

from core_contracts import registry, revision_plan
from core_contracts import runtime as runtime_module
from core_contracts.clock import FakeClock
from core_contracts.freshness_templates import upgrade_document
from core_contracts.object_storage import adoption_of
from core_contracts.persistence import PostgresStore
from core_contracts.registry import RegistryConfig
from core_contracts.runtime import Runtime
from core_contracts.testing.contract_types import type_registry

from .test_core import NOW
from .test_object_publication_postgres import seed_legacy
from .test_postgres import MIGRATIONS
from .test_postgres import database as database
from .test_runtime import obs
from .test_workbench_api import api_client

pytestmark = pytest.mark.postgres
ROOT = "/api/v1/registry/objects/contract/"


def inventory(config, count=300):
    source = config["sources"][0]
    config["sources"].append(
        {**source, "source_id": "source.b", "physical_source_key": "physical.b"}
    )
    config["bindings"].append(
        {
            **config["bindings"][0],
            "binding_id": "binding.b",
            "source_id": "source.b",
            "adapter": {"kind": "ha_state", "ha_entity_id": "sensor.example_2"},
        }
    )
    echo = config["contracts"][0]
    config["contracts"] += [
        {**echo, "contract_id": "fixture.d1", "inputs": [{"name": "a", "ref": "fixture.echo"}]},
        {**echo, "contract_id": "fixture.d2", "inputs": [{"name": "a", "ref": "fixture.d1"}]},
    ]
    config["contracts"] += [
        {**echo, "contract_id": f"fixture.c{index:03}"} for index in range(count - 3)
    ]
    return upgrade_document(config)


async def started(database, config, aiohttp_client, tmp_path):
    clock = FakeClock(NOW)
    await seed_legacy(database, config, clock)
    store = PostgresStore(database, MIGRATIONS, tls=False, object_storage=True)
    await store.open()
    runtime = Runtime(store, clock, type_registry())
    await runtime.start()
    api, client, admin = await api_client(runtime, aiohttp_client, tmp_path)
    return store, runtime, api, client, admin


async def open_row(client, admin, key):
    response = await client.get(f"/api/v1/registry/objects/contract/{key}", headers=admin)
    assert response.status == 200
    return await response.json()


async def preview(client, admin, key, payload=None, *, row_version=None, delete=False, **extra):
    body = {"row_version": row_version, "payload": payload, "delete": delete, **extra}
    return await client.post(ROOT + key + "/preview", json=body, headers=admin)


async def save(client, admin, key, preview_body):
    command = {"preview_id": preview_body["preview_id"], "request_id": str(uuid4())}
    return await client.post(ROOT + key + "/save", json=command, headers=admin)


def second_source(runtime):
    return obs(runtime, True).model_copy(
        update={"source_id": "source.b", "binding_id": "binding.b", "ingest_seq": 2}
    )


def values(runtime):
    return {
        key: envelope["fields"]["value"]["value"]
        for key, envelope in runtime.snapshot()["contracts"].items()
    }


async def test_contract_edit_writes_one_row_and_reevaluates_only_its_dependants(
    database, config, aiohttp_client, tmp_path, monkeypatch, record_property
):
    store, runtime, api, client, admin = await started(
        database, inventory(config), aiohttp_client, tmp_path
    )
    try:
        await runtime.submit("observation", obs(runtime, True))
        phase_started = perf_counter()
        row = await open_row(client, admin, "fixture.echo")
        record_property("open_ms", round((perf_counter() - phase_started) * 1000, 2))
        edited = {**row["payload"], "inputs": [{"name": "a", "ref": "source.b"}]}

        counters = Counter()
        validated = Counter()

        def count(name, original):
            def counted(*args, **kwargs):
                counters[name] += 1
                return original(*args, **kwargs)

            return counted

        model_validate = RegistryConfig.model_validate

        def config_validate(document, *args, **kwargs):
            validated["documents"] += 1
            validated["contracts"] += len(document.get("contracts", ()))
            return model_validate(document, *args, **kwargs)

        with monkeypatch.context() as patch:
            patch.setattr(RegistryConfig, "model_validate", staticmethod(config_validate))
            patch.setattr(revision_plan, "build", count("full_structure", revision_plan.build))
            patch.setattr(
                registry, "fingerprints", count("full_fingerprints", registry.fingerprints)
            )
            patch.setattr(
                runtime_module,
                "fingerprints",
                count("full_fingerprints", runtime_module.fingerprints),
            )
            patch.setattr(
                runtime_module,
                "legacy_context_compatibility",
                count("full_lineage", runtime_module.legacy_context_compatibility),
            )
            phase_started = perf_counter()
            response = await preview(
                client,
                admin,
                "fixture.echo",
                edited,
                row_version=row["row_version"],
                editorial={
                    "object": {"kind": "contract", "id": "fixture.echo"},
                    "category": "system",
                    "expected_editorial_version": 0,
                },
            )
            preview_ms = (perf_counter() - phase_started) * 1000
            assert response.status == 200
            body = await response.json()
            assert body["operation"] == "update"
            assert body["changed_fields"] == ["inputs"]
            assert body["affected_contracts"] == ["fixture.d1", "fixture.d2", "fixture.echo"]
            # Read gate: the edit, its direct reader and the new source cluster only.
            reads = api._object_previews.last_counters
            assert reads["read_rows"] <= 6, reads
            assert reads["validated_objects"] <= 6, reads
            record_property("preview_read_rows", reads["read_rows"])
            record_property("preview_validated_objects", reads["validated_objects"])
            # Live state moves between preview and save: observations, latches, node_state.
            await runtime.submit("observation", obs(runtime, False))
            await runtime.submit("observation", second_source(runtime))
            phase_started = perf_counter()
            saved = await save(client, admin, "fixture.echo", body)
            record_property(
                "preview_and_save_ms",
                round(preview_ms + (perf_counter() - phase_started) * 1000, 2),
            )
            assert saved.status == 200, await saved.text()
            receipt = await saved.json()
        assert not counters, counters
        assert validated["documents"] == 1
        assert validated["contracts"] == 2  # the edit and its direct reader
        assert receipt["affected_contracts"] == 3
        assert runtime.evaluation_stats["evaluated"] == 3
        revision = runtime.state.active_revision
        assert await store.writer.fetchval("SELECT count(*) FROM cc_object_change") == 1
        assert (
            await store.writer.fetchval(
                "SELECT count(*) FROM cc_object_contract WHERE row_version=$1", revision
            )
            == 1
        )
        assert set(runtime.state.tables["registry_revision"]) == {str(revision)}
        assert values(runtime)["fixture.echo"] is True
        assert values(runtime)["fixture.d2"] is True
        editorial = runtime.state.peek("editorial_current", "contract:fixture.echo")
        assert editorial["category"] == "system" and editorial["editorial_version"] == 1
        assert await store.writer.fetchval("SELECT count(*) FROM editorial_current") == 1
        record_property("written_contract_rows", 1)
        record_property("written_change_log_rows", 1)
        record_property("written_editorial_rows", 1)
        record_property("validated_contracts", validated["contracts"])
        record_property("evaluated_contracts", runtime.evaluation_stats["evaluated"])
        # The incrementally derived maps must equal the full startup computation.
        incremental = runtime._evaluation_plan(runtime.state, runtime.config)
        derived = (dict(incremental.fingerprints), dict(incremental.refresh_fingerprints))
        echo_node = runtime.state.peek("node_state", "fixture.echo")
        assert echo_node["fingerprint"] == derived[0]["fixture.echo"]
    finally:
        await runtime.stop()
        await store.close()

    await store.open()
    restarted = Runtime(store, FakeClock(NOW), type_registry())
    try:
        await restarted.start()
        assert restarted.config.contracts[0].inputs[0].ref == "source.b"
        full = restarted._evaluation_plan(restarted.state, restarted.config)
        assert (full.fingerprints, full.refresh_fingerprints) == derived
    finally:
        await restarted.stop()
        await store.close()


async def test_contract_conflicts_validation_and_cycles_have_reasons(
    database, config, aiohttp_client, tmp_path
):
    store, runtime, api, client, admin = await started(
        database, inventory(config, 10), aiohttp_client, tmp_path
    )
    try:
        row = await open_row(client, admin, "fixture.d1")
        stale = await preview(
            client,
            admin,
            "fixture.d1",
            {**row["payload"], "inputs": [{"name": "a", "ref": "source.b"}]},
            row_version=row["row_version"],
        )
        winner = await preview(
            client,
            admin,
            "fixture.d1",
            {**row["payload"], "inputs": [{"name": "a", "ref": "source.a"}]},
            row_version=row["row_version"],
        )
        assert stale.status == winner.status == 200
        assert (await save(client, admin, "fixture.d1", await winner.json())).status == 200
        conflict = await save(client, admin, "fixture.d1", await stale.json())
        assert conflict.status == 409
        details = (await conflict.json())["details"]
        assert details["object_id"] == "fixture.d1"
        assert details["expected_version"] == row["row_version"]
        assert details["current_version"] == runtime.state.active_revision

        echo = await open_row(client, admin, "fixture.echo")
        unknown = await preview(
            client,
            admin,
            "fixture.echo",
            {**echo["payload"], "inputs": [{"name": "a", "ref": "source.missing"}]},
            row_version=echo["row_version"],
        )
        assert unknown.status == 400
        assert {issue["code"] for issue in (await unknown.json())["issues"]} == {"input_reference"}
        d1 = await open_row(client, admin, "fixture.d1")
        cycle = await preview(
            client,
            admin,
            "fixture.d1",
            {**d1["payload"], "inputs": [{"name": "a", "ref": "fixture.d2"}]},
            row_version=d1["row_version"],
        )
        # The reader d2 is in the validated neighbourhood, so the subset
        # validation reports the cycle before the structure delta would.
        assert cycle.status == 400
        assert "contract_cycle" in {issue["code"] for issue in (await cycle.json())["issues"]}
        assert await store.writer.fetchval("SELECT count(*) FROM cc_object_change") == 1
    finally:
        await runtime.stop()
        await store.close()


async def test_contract_create_and_delete_keep_order_across_restart(
    database, config, aiohttp_client, tmp_path
):
    store, runtime, api, client, admin = await started(
        database, inventory(config, 10), aiohttp_client, tmp_path
    )
    try:
        await runtime.submit("observation", obs(runtime, True))
        echo = await open_row(client, admin, "fixture.echo")
        payload = {
            **echo["payload"],
            "contract_id": "fixture.new",
            "inputs": [{"name": "a", "ref": "fixture.d2"}],
        }
        created = await preview(client, admin, "fixture.new", payload)
        assert created.status == 200
        body = await created.json()
        assert body["operation"] == "create"
        assert body["affected_contracts"] == ["fixture.new"]
        assert (await save(client, admin, "fixture.new", body)).status == 200
        assert values(runtime)["fixture.new"] is True
        assert runtime.config.contracts[-1].contract_id == "fixture.new"

        d2 = await open_row(client, admin, "fixture.d2")
        in_use = await preview(
            client, admin, "fixture.d2", row_version=d2["row_version"], delete=True
        )
        assert in_use.status == 409
        assert (await in_use.json())["error"] == "object_in_use"

        new = await open_row(client, admin, "fixture.new")
        removed = await preview(
            client, admin, "fixture.new", row_version=new["row_version"], delete=True
        )
        assert removed.status == 200
        assert (await removed.json())["operation"] == "delete"
        assert (await save(client, admin, "fixture.new", await removed.json())).status == 200
        assert "fixture.new" not in runtime.snapshot()["contracts"]

        # Disabling withdraws the published value as an activation does.
        d2 = await open_row(client, admin, "fixture.d2")
        disabled = await preview(
            client,
            admin,
            "fixture.d2",
            {**d2["payload"], "enabled": False},
            row_version=d2["row_version"],
        )
        assert disabled.status == 200, await disabled.text()
        assert (await save(client, admin, "fixture.d2", await disabled.json())).status == 200
        assert "fixture.d2" not in runtime.snapshot()["contracts"]
        d2 = await open_row(client, admin, "fixture.d2")
        enabled = await preview(
            client,
            admin,
            "fixture.d2",
            {**d2["payload"], "enabled": True},
            row_version=d2["row_version"],
        )
        assert (await save(client, admin, "fixture.d2", await enabled.json())).status == 200
        assert values(runtime)["fixture.d2"] is True
        order = [contract.contract_id for contract in runtime.config.contracts]
        assert await store.writer.fetchval("SELECT count(*) FROM cc_object_change") == 4
    finally:
        await runtime.stop()
        await store.close()

    await store.open()
    restarted = Runtime(store, FakeClock(NOW), type_registry())
    try:
        await restarted.start()
        assert [contract.contract_id for contract in restarted.config.contracts] == order
    finally:
        await restarted.stop()
        await store.close()


def undone(config, version, collections):
    """The configuration before one version, as a reader of registry/adopted gets it."""
    result = {**config}
    for change in version["objects"]:
        name = change["collection"]
        rows = [
            row
            for row in result[name]
            if str(row[collections[name][0]]) != change["key"] or len(collections[name]) > 1
        ]
        result[name] = rows + ([change["before"]] if change["before"] else [])
    return result


async def test_every_adopted_save_is_told_with_time_content_and_author(
    database, config, aiohttp_client, tmp_path
):
    """#345: the list of states ended with the last whole document, the active one had no time."""
    store, runtime, api, client, admin = await started(
        database, inventory(config, 6), aiohttp_client, tmp_path
    )
    try:
        first = runtime.config.model_dump(mode="json")
        begun = runtime.snapshot()["registry_revision"]
        for name in ("Erster Name", "Zweiter Name"):
            runtime.clock.advance(60)
            row = await open_row(client, admin, "fixture.echo")
            payload = {**row["payload"], "display_name": name}
            body = await (
                await preview(
                    client, admin, "fixture.echo", payload, row_version=row["row_version"]
                )
            ).json()
            assert (await save(client, admin, "fixture.echo", body)).status == 200
        response = await client.get("/api/v1/registry/adopted", headers=admin)
        answer = await response.json()
        newest, before = answer["versions"][:2]
        assert [newest["revision"], before["revision"]] == [begun + 2, begun + 1]
        assert newest["at"] > before["at"]
        assert newest["actor"]["role"] == "admin"
        (change,) = newest["objects"]
        assert (change["collection"], change["key"]) == ("contracts", "fixture.echo")
        assert change["before"]["display_name"] == "Erster Name"
        assert change["after"]["display_name"] == "Zweiter Name"

        rebuilt = runtime.config.model_dump(mode="json")
        for version in answer["versions"][:2]:
            rebuilt = undone(rebuilt, version, answer["collections"])

        def by_id(document):
            return {row["contract_id"]: row for row in document["contracts"]}

        assert by_id(rebuilt) == by_id(first)

        # A version that only changed tools has no rows of its own, but still an author (#346).
        connection = await asyncpg.connect(database, ssl=False)
        alone = {"revision": newest["revision"] + 1, "at": newest["at"], "operation": "activate"}
        await connection.execute(
            "INSERT INTO registry_activation(key,payload) VALUES($1,$2)",
            str(alone["revision"]),
            json.dumps({**alone, "actor": newest["actor"]}),
        )
        response = await client.get("/api/v1/registry/adopted", headers=admin)
        silent = (await response.json())["versions"][0]
        assert (silent["objects"], silent["actor"]) == ([], newest["actor"])
        told = await adoption_of(connection, alone["revision"])
        assert told == {"created_at": newest["at"], "actor": newest["actor"]}
        await connection.close()
        head = await (await client.get("/api/v1/registry/active", headers=admin)).json()
    finally:
        await store.close()
    again = PostgresStore(database, MIGRATIONS, tls=False, object_storage=True)
    await again.open()
    try:
        state = await again.load()
        row = state.registry_head()
        assert row["revision"] == head["revision"]
        # A restart knows as well when the active state was adopted, and by whom.
        assert row["created_at"] == newest["at"] and row["actor"] == newest["actor"]
    finally:
        await again.close()
