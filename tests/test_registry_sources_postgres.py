"""Source, binding and dependency rows over preview and save (ADR 0035, #208)."""

from uuid import uuid4

import pytest

from core_contracts import revision_plan
from core_contracts import runtime as runtime_module
from core_contracts.clock import FakeClock
from core_contracts.freshness_templates import upgrade_document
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
ROOT = "/api/v1/registry/objects/"


def wide(config, count=300):
    source, binding, contract = config["sources"][0], config["bindings"][0], config["contracts"][0]
    config["sources"] = [
        {**source, "source_id": f"source.s{i:03}", "physical_source_key": f"physical.s{i:03}"}
        for i in range(count)
    ]
    config["bindings"] = [
        {
            **binding,
            "binding_id": f"binding.s{i:03}",
            "source_id": f"source.s{i:03}",
            "adapter": {"kind": "ha_state", "ha_entity_id": f"sensor.synthetic_{i:03}"},
        }
        for i in range(count)
    ]
    config["contracts"] = [
        {
            **contract,
            "contract_id": f"fixture.c{i:03}",
            "inputs": [{"name": "a", "ref": f"source.s{i:03}"}],
        }
        for i in range(count)
    ]
    return upgrade_document(config)


def observed(runtime, index, value=True, seq=1):
    return obs(runtime, value).model_copy(
        update={
            "source_id": f"source.s{index:03}",
            "binding_id": f"binding.s{index:03}",
            "ingest_seq": seq,
        }
    )


async def started(database, config, aiohttp_client, tmp_path):
    clock = FakeClock(NOW)
    await seed_legacy(database, config, clock)
    store = PostgresStore(database, MIGRATIONS, tls=False, object_storage=True)
    await store.open()
    runtime = Runtime(store, clock, type_registry())
    await runtime.start()
    api, client, admin = await api_client(runtime, aiohttp_client, tmp_path)
    runtime.test_api = api
    return store, runtime, client, admin


async def opened(client, admin, kind, key):
    response = await client.get(f"{ROOT}{kind}/{key}", headers=admin)
    assert response.status == 200
    return await response.json()


async def preview(client, admin, kind, key, payload=None, *, row_version=None, delete=False):
    body = {"row_version": row_version, "payload": payload, "delete": delete}
    return await client.post(f"{ROOT}{kind}/{key}/preview", json=body, headers=admin)


async def save(client, admin, kind, key, body):
    command = {"preview_id": body["preview_id"], "request_id": str(uuid4())}
    return await client.post(f"{ROOT}{kind}/{key}/save", json=command, headers=admin)


def value(runtime, key):
    envelope = runtime.snapshot()["contracts"].get(key)
    return envelope["fields"]["value"] if envelope else None


async def test_binding_edit_writes_one_row_and_reevaluates_one_contract(
    database, config, aiohttp_client, tmp_path, monkeypatch, record_property
):
    store, runtime, client, admin = await started(database, wide(config), aiohttp_client, tmp_path)
    try:
        await runtime.submit("observation", observed(runtime, 7))
        await runtime.submit("observation", observed(runtime, 8, seq=2))
        row = await opened(client, admin, "binding", "binding.s007")
        moved = {
            **row["payload"],
            "adapter": {"kind": "ha_state", "ha_entity_id": "sensor.moved_7"},
        }
        calls = []
        with monkeypatch.context() as patch:
            patch.setattr(revision_plan, "build", lambda *a: calls.append("build"))
            patch.setattr(
                runtime_module, "fingerprints", lambda *a, **k: calls.append("fingerprints")
            )
            response = await preview(
                client, admin, "binding", "binding.s007", moved, row_version=row["row_version"]
            )
            assert response.status == 200, await response.text()
            body = await response.json()
            assert body["changed_fields"] == ["adapter"]
            assert body["affected_contracts"] == ["fixture.c007"]
            assert body["affected_sources"] == ["source.s007"]
            # Read gate: the edited binding's source cluster and its one reader.
            reads = runtime.test_api._object_previews.last_counters
            assert reads["read_rows"] <= 6, reads
            record_property("preview_read_rows", reads["read_rows"])
            # A live observation of another source moves between preview and save.
            await runtime.submit("observation", observed(runtime, 8, False, seq=3))
            saved = await save(client, admin, "binding", "binding.s007", body)
            assert saved.status == 200, await saved.text()
        assert calls == []
        assert (await saved.json())["affected_contracts"] == 1
        assert runtime.evaluation_stats["evaluated"] == 1
        revision = runtime.state.active_revision
        assert await store.writer.fetchval("SELECT count(*) FROM cc_object_change") == 1
        assert (
            await store.writer.fetchval(
                "SELECT count(*) FROM cc_object_binding WHERE row_version=$1", revision
            )
            == 1
        )
        # The moved binding has a new observation identity; its old value is gone.
        assert "binding.s007" not in runtime.state.tables["source_observation_current"]
        assert value(runtime, "fixture.c008")["value"] is False
        assert runtime._structure(runtime.config).ha_by_entity["sensor.moved_7"][0].binding_id == (
            "binding.s007"
        )
        record_property("written_binding_rows", 1)
        record_property("evaluated_contracts", runtime.evaluation_stats["evaluated"])
        incremental = runtime._evaluation_plan(runtime.state, runtime.config)
        derived = (dict(incremental.fingerprints), dict(incremental.refresh_fingerprints))
        structure = runtime._structure(runtime.config)
    finally:
        await runtime.stop()
        await store.close()

    await store.open()
    restarted = Runtime(store, FakeClock(NOW), type_registry())
    try:
        await restarted.start()
        # Incremental maps and indexes equal the full startup computation.
        full = restarted._evaluation_plan(restarted.state, restarted.config)
        assert (full.fingerprints, full.refresh_fingerprints) == derived
        rebuilt = restarted._structure(restarted.config)
        assert rebuilt.ha_by_entity == structure.ha_by_entity
        assert rebuilt.required == structure.required
        assert rebuilt.by_source == structure.by_source
    finally:
        await restarted.stop()
        await store.close()


async def test_source_side_conflicts_uniqueness_and_lifecycle(
    database, config, aiohttp_client, tmp_path, record_property
):
    store, runtime, client, admin = await started(
        database, wide(config, 5), aiohttp_client, tmp_path
    )
    try:
        row = await opened(client, admin, "binding", "binding.s001")
        clash = {
            **row["payload"],
            "adapter": {"kind": "ha_state", "ha_entity_id": "sensor.synthetic_002"},
        }
        response = await preview(
            client, admin, "binding", "binding.s001", clash, row_version=row["row_version"]
        )
        assert response.status == 400
        assert "duplicate_adapter" in {issue["code"] for issue in (await response.json())["issues"]}

        first = await preview(
            client,
            admin,
            "binding",
            "binding.s001",
            {**row["payload"], "adapter": {"kind": "ha_state", "ha_entity_id": "sensor.one"}},
            row_version=row["row_version"],
        )
        second = await preview(
            client,
            admin,
            "binding",
            "binding.s001",
            {**row["payload"], "adapter": {"kind": "ha_state", "ha_entity_id": "sensor.two"}},
            row_version=row["row_version"],
        )
        assert first.status == second.status == 200
        assert (
            await save(client, admin, "binding", "binding.s001", await first.json())
        ).status == 200
        conflict = await save(client, admin, "binding", "binding.s001", await second.json())
        assert conflict.status == 409
        assert (await conflict.json())["details"]["object_id"] == "binding.s001"

        # Uniqueness holds for rows the preview did not match yet (review #230).
        one = await opened(client, admin, "binding", "binding.s003")
        two = await opened(client, admin, "binding", "binding.s004")
        same = {"kind": "ha_state", "ha_entity_id": "sensor.same"}
        first_same = await preview(
            client,
            admin,
            "binding",
            "binding.s003",
            {**one["payload"], "adapter": same},
            row_version=one["row_version"],
        )
        second_same = await preview(
            client,
            admin,
            "binding",
            "binding.s004",
            {**two["payload"], "adapter": same},
            row_version=two["row_version"],
        )
        assert first_same.status == second_same.status == 200
        assert (
            await save(client, admin, "binding", "binding.s003", await first_same.json())
        ).status == 200
        late = await save(client, admin, "binding", "binding.s004", await second_same.json())
        assert late.status == 409
        assert (await late.json())["error"] == "object_readers_changed"

        source = await opened(client, admin, "source", "source.s000")
        fresh = {
            **source["payload"],
            "source_id": "source.extra",
            "physical_source_key": "physical.extra",
        }
        created = await preview(client, admin, "source", "source.extra", fresh)
        assert created.status == 200, await created.text()
        reads = runtime.test_api._object_previews.last_counters["read_rows"]
        assert reads <= 6
        record_property("source_create_preview_read_rows", reads)
        before = await store.writer.fetchval(
            "SELECT count(*) FROM cc_object_change WHERE kind='source'"
        )
        assert (
            await save(client, admin, "source", "source.extra", await created.json())
        ).status == 200
        after = await store.writer.fetchval(
            "SELECT count(*) FROM cc_object_change WHERE kind='source'"
        )
        assert after - before == 1
        record_property("source_create_change_log_rows", after - before)
        binding = {
            **row["payload"],
            "binding_id": "binding.extra",
            "source_id": "source.extra",
            "adapter": {"kind": "ha_state", "ha_entity_id": "sensor.extra"},
        }
        bound = await preview(client, admin, "binding", "binding.extra", binding)
        assert bound.status == 200, await bound.text()
        assert (
            await save(client, admin, "binding", "binding.extra", await bound.json())
        ).status == 200

        used = await opened(client, admin, "source", "source.s003")
        in_use = await preview(
            client, admin, "source", "source.s003", row_version=used["row_version"], delete=True
        )
        assert in_use.status == 409
        assert (await in_use.json())["error"] == "object_in_use"

        extra_binding = await opened(client, admin, "binding", "binding.extra")
        unbind = await preview(
            client,
            admin,
            "binding",
            "binding.extra",
            row_version=extra_binding["row_version"],
            delete=True,
        )
        assert unbind.status == 200, await unbind.text()
        assert (
            await save(client, admin, "binding", "binding.extra", await unbind.json())
        ).status == 200
        extra = await opened(client, admin, "source", "source.extra")
        drop = await preview(
            client, admin, "source", "source.extra", row_version=extra["row_version"], delete=True
        )
        assert drop.status == 200, await drop.text()
        assert (
            await save(client, admin, "source", "source.extra", await drop.json())
        ).status == 200
        assert "source.extra" not in runtime._structure(runtime.config).sources

        dependency = await opened(client, admin, "dependency", "dep.test")
        needed = await preview(
            client,
            admin,
            "dependency",
            "dep.test",
            row_version=dependency["row_version"],
            delete=True,
        )
        assert needed.status == 409
        assert await store.writer.fetchval("SELECT count(*) FROM cc_object_change") == 6
        order = [item.source_id for item in runtime.config.sources]
    finally:
        await runtime.stop()
        await store.close()

    await store.open()
    restarted = Runtime(store, FakeClock(NOW), type_registry())
    try:
        await restarted.start()
        assert [item.source_id for item in restarted.config.sources] == order
        assert restarted.config.bindings[1].adapter.ha_entity_id == "sensor.one"
    finally:
        await restarted.stop()
        await store.close()
