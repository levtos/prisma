"""Activation against PostgreSQL truth traffic, including durable HTTP receipts."""

import asyncio
import copy
import gc
import sys
from contextvars import ContextVar
from dataclasses import replace
from time import perf_counter
from uuid import uuid4

import aiohttp
import pytest

from core_contracts import slots
from core_contracts.adapters.ha import BridgeAdapter
from core_contracts.api import API
from core_contracts.app import apply_work, settle
from core_contracts.clock import SystemClock
from core_contracts.contract_types import type_registry
from core_contracts.extensions.catalog.managed_catalog import head_key, prepare
from core_contracts.extensions.catalog.named_class_migration import seal
from core_contracts.freshness_templates import upgrade_document
from core_contracts.model import canonical
from core_contracts.operations import OperationsSettings
from core_contracts.persistence import PostgresStore, State
from core_contracts.portable import export
from core_contracts.rules.catalog_models import CatalogWrite, EntryChange
from core_contracts.runtime import Runtime
from core_contracts.security import Tokens
from core_contracts.work_client import WorkClient
from dev.fake_ha import FakeHA

from .conftest import activate
from .loop_profile import LoopProfile
from .test_b23_acceptance import projection_cache
from .test_beta_media import configuration
from .test_beta_media_import import document as title_document
from .test_beta_media_import import request as title_request
from .test_beta_media_import import row as title_row
from .test_class_migration_rows_postgres import document as class_document
from .test_declarative import definition, registry
from .test_managed_catalog import change
from .test_object_storage_postgres import b37_schema as b37_schema
from .test_postgres import MIGRATIONS
from .test_postgres import database as database
from .test_truth_lane_acceptance import accepted, worker_config

pytestmark = [
    pytest.mark.postgres,
    pytest.mark.skipif(sys.platform != "linux", reason="Work process transport uses Unix sockets"),
    pytest.mark.timeout(180),
]
SIZE = 12_000
HEADERS = {"X-Authoring-Protocol": "2"}
INGRESS = {**HEADERS, "Prefer": "respond-async"}


def inventory_document(config, route):
    if route == "classes":
        document = configuration(config, "media.homepods_class")
        ha = upgrade_document(registry(copy.deepcopy(config), definition()))
        for name in ("sources", "bindings", "dependencies", "definitions"):
            document[name].extend(ha[name])
        media = document["contracts"][0]
        document["contracts"] = [
            {**media, "contract_id": f"fixture.media_{index}"} for index in range(18)
        ] + ha["contracts"]
        return document
    if route == "titles":
        return upgrade_document(title_document(registry(config, definition())), version=5)
    return class_document(config)


def with_entries(runtime, catalog, *, legacy):
    state = runtime.state.clone()
    rows = (
        change(
            canonical(["Synthetic Artist", f"Synthetic {index:05}"]),
            scope="homepods",
            media_type="music",
            classification="boost",
        )
        if legacy
        else change(f"Synthetic {index:05}", classification=None, class_values={"damped": True})
        for index in range(SIZE)
    )
    command = CatalogWrite.model_construct(
        catalog_id=catalog.catalog_id,
        definition_version=catalog.version,
        expected_active_revision=state.active_revision,
        expected_content_revision=0,
        request_id=str(uuid4()),
        reason="Synthetic seed",
        changes=tuple(EntryChange.model_validate(row) for row in rows),
    )
    prepare(state, runtime.config, command, None, runtime.clock.now_utc(), expanded_limit=SIZE)
    return state


def import_package(runtime, catalog, route):
    if route not in {"portable", "draft"}:
        return None
    scope = {"expected_active_revision": runtime.state.active_revision}
    if route == "draft":
        scope["contract_id"] = runtime.config.contracts[0].contract_id
    package = export(runtime, with_entries(runtime, catalog, legacy=False), scope)
    assert sum(len(item["entries"]) for item in package["catalog_contents"]) == SIZE
    package["config"]["contracts"][0]["display_name"] = "Synthetic import"
    return seal(package)


async def stage_request(client, clock, runtime, route, package):
    revision = runtime.state.active_revision
    if route == "classes":
        result = await accepted(
            client,
            HEADERS,
            clock,
            "POST",
            "catalogs/classes/migration",
            {
                "expected_active_revision": revision,
            },
        )
        plan = result["preview"]
        assert max(item["entries"] for item in plan["catalog_migrations"]) == SIZE
    elif route == "titles":
        plan = await accepted(
            client,
            HEADERS,
            clock,
            "POST",
            "title-import/preview",
            title_request(
                runtime, [title_row(str(i)) for i in range(SIZE // 2)], apply_to_active=True
            ),
        )
        assert plan["report"]["target_entries"] == SIZE
    else:
        body = {"package": package}
        if route == "draft":
            target = await runtime.submit(
                "draft_create",
                {
                    "config": runtime.state.registry_head()["config"],
                    "expected_active_revision": revision,
                },
            )
            body.update(
                target_draft_id=target["draft_id"], target_draft_version=target["draft_version"]
            )
        else:
            body["apply_to_active"] = True
        plan = await accepted(client, HEADERS, clock, "POST", "portable/preview", body)
        if route == "draft":
            assert not plan["unresolved"]
            staged = await accepted(
                client,
                HEADERS,
                clock,
                "POST",
                "portable/stage",
                {
                    "preview_id": plan["preview_id"],
                    "request_id": str(uuid4()),
                },
            )
            path = "registry/drafts/" + staged["draft_id"]
            review = await accepted(
                client, HEADERS, clock, "POST", path + "/activation-preview", {}
            )
            return path + "/activate", {
                "request_id": str(uuid4()),
                "draft_version": staged["draft_version"],
                "expected_active_revision": revision,
                "comparison_digest": review["comparison_digest"],
                "activation_effects_version": review["activation_effects_version"],
                "effects_digest": review["effects_digest"],
                "confirmations": review["required_confirmations"],
            }
    assert not plan["unresolved"]
    batch = await accepted(
        client,
        HEADERS,
        clock,
        "POST",
        "registry/batch/preview",
        {
            "expected_active_revision": revision,
            "title_import" if route == "titles" else "portable": {"preview_id": plan["preview_id"]},
        },
    )
    return "registry/batch/save", {"preview_id": batch["preview_id"], "request_id": str(uuid4())}


@pytest.mark.parametrize("route", ["classes", "portable", "titles", "draft"])
async def test_live_activation_receipt(
    database, b37_schema, config, aiohttp_client, aiohttp_server, tmp_path, monkeypatch, route
):
    document = inventory_document(config, route)
    next(row for row in document["contracts"] if row["contract_id"] == "fixture.echo")[
        "ha_projection"
    ] = True
    installation = str(uuid4())
    settings = OperationsSettings(work_max_workers=1)
    clock = SystemClock()
    legacy_store = PostgresStore(database, b37_schema, tls=False, operations=settings)
    await legacy_store.open()
    legacy = Runtime(legacy_store, clock, type_registry(), operations=settings)
    try:
        await legacy.start()
        await activate(legacy, document)
        if route == "classes":
            catalog = next(
                row for row in legacy.config.catalogs if row.catalog_id == "media.homepods"
            )
            await legacy._commit(with_entries(legacy, catalog, legacy=True))
    finally:
        await legacy.stop()
        await legacy_store.close()
    store = PostgresStore(database, MIGRATIONS, tls=False, object_storage=True, operations=settings)
    await store.open()
    runtime = Runtime(store, clock, type_registry(), operations=settings)
    runtime.installation_id = installation
    await runtime.start()
    settle()
    assert await store.writer.fetchval("SELECT to_regclass('cc_pre_b38_cc_meta')")
    await store.writer.execute("""
        CREATE FUNCTION synthetic_latency() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN PERFORM pg_sleep(0.025); RETURN NULL; END $$;
        CREATE TRIGGER synthetic_latency AFTER INSERT ON cc_object_change
        FOR EACH STATEMENT EXECUTE FUNCTION synthetic_latency()
    """)
    conflict_key = None
    inject_conflict = False

    async def apply(operation, plan):
        nonlocal conflict_key
        if operation == "activation_prepared" and inject_conflict:
            change = next(
                row for row in plan["write"]["changes"] if row["target"]["kind"] == "catalog_entry"
            )
            target = change["target"]
            conflict_key = (target["scope"], target["key"])
            assert change["expected_version"] is None
            await store.pool.execute(
                "INSERT INTO cc_object_catalog_entry (catalog_key,key,row_version,payload) VALUES ($1,$2,$3,$4)",
                *conflict_key,
                runtime.state.active_revision,
                canonical(change["payload"]),
            )
        return await apply_work(runtime, operation, plan)

    work = WorkClient(clock, apply=apply, writer_idle=runtime.writer_idle)
    api = API(
        runtime,
        Tokens(tmp_path / "synthetic"),
        installation,
        ingress_address="127.0.0.1",
        work=work,
    )
    client = await aiohttp_client(api.application(ingress=True))
    fake = FakeHA(
        {
            "sensor.example_1": {
                "state": False,
                "attributes": {},
                "last_updated": clock.now_utc().isoformat(),
                "last_reported": clock.now_utc().isoformat(),
            }
        },
        v2=True,
        projection=True,
    )
    fake.projection_cache = projection_cache()
    server = await aiohttp_server(fake.application())
    session = aiohttp.ClientSession()
    adapter = BridgeAdapter(runtime, session, str(server.make_url("/websocket")), "synthetic")
    tasks = [
        asyncio.create_task(clock.run()),
        asyncio.create_task(adapter.run()),
        asyncio.create_task(adapter.projection_worker()),
        asyncio.create_task(work.supervise(worker_config(database, settings, installation))),
    ]
    reconnect = asyncio.Event()
    observations = []
    lags = []
    profile = LoopProfile()
    sql_times = []

    async def pulse():
        value = False
        while True:
            if reconnect.is_set():
                reconnect.clear()
                await fake.disconnect()
            value = not value
            now = clock.now_utc().isoformat()
            await fake.emit(
                {
                    "kind": "changed",
                    "entity_id": "sensor.example_1",
                    "time_fired": now,
                    "new_state": {
                        "state": value,
                        "attributes": {},
                        "last_updated": now,
                        "last_reported": now,
                    },
                }
            )
            await clock.sleep(0.075)

    async def measure_lag():
        while True:
            now = perf_counter()
            await clock.sleep(0.02)
            woken = perf_counter()
            lags.append(max(0, woken - now - 0.02))
            if lags[-1] > 0.05:
                profile.delayed(now + 0.02, woken)

    real_apply = slots.OPERATIONS["activation_prepared"].handler
    real_process = runtime.process
    real_clone = State.clone
    in_activation = ContextVar("in_activation", default=False)
    full_clones = []

    def measured_clone(state):
        if not in_activation.get():
            return real_clone(state)
        started = perf_counter()
        fork = real_clone(state)
        full_clones.append(perf_counter() - started)
        return fork

    async def measured_process(operation, payload=None):
        if operation != "activation_prepared":
            return await real_process(operation, payload)
        token = in_activation.set(True)
        try:
            return await real_process(operation, payload)
        finally:
            in_activation.reset(token)

    monkeypatch.setattr(State, "clone", measured_clone)
    monkeypatch.setattr(runtime, "process", measured_process)

    async def observed_apply(rt, state, operation, plan, now, config):
        before = copy.deepcopy(rt.state.peek("source_observation_current", "binding.a"))
        with store.writer.query_logger(lambda query: sql_times.append(query.elapsed)):
            started = perf_counter()
            receipt = await real_apply(rt, state, operation, plan, now, config)
        observations.append(
            (
                rt.state.generation,
                before,
                copy.deepcopy(rt.state.peek("source_observation_current", "binding.a")),
                perf_counter() - started,
            )
        )
        return receipt

    monkeypatch.setitem(
        slots.OPERATIONS,
        "activation_prepared",
        replace(slots.OPERATIONS["activation_prepared"], handler=observed_apply),
    )

    async def outcome(request_id, *, conflict=False):
        async with asyncio.timeout(90):
            while True:
                async with client.get(
                    f"/api/v1/work/jobs/{request_id}/result", headers=HEADERS
                ) as response:
                    result = await response.json()
                    if response.status != 202:
                        assert response.status == (409 if conflict else 200), result.get("error")
                        return result
                await clock.sleep(0.2)

    profile.__enter__()
    try:
        await asyncio.wait_for(work.ready.wait(), 30)
        async with asyncio.timeout(12):
            while not runtime.first_snapshot:
                await clock.sleep(0.05)
        catalog_id = "media.homepods" if route == "classes" else "example.titles"
        catalog = next(row for row in runtime.config.catalogs if row.catalog_id == catalog_id)
        package = import_package(runtime, catalog, route)
        pulse_task = asyncio.create_task(pulse())
        tasks.extend((pulse_task, asyncio.create_task(measure_lag())))
        sighting_catalog = head_key(catalog)

        async def change_sighting(rt, state, operation, count, now, config):
            state.tables["catalog_sighting"][sighting_catalog + ":synthetic"] = {
                "catalog": sighting_catalog,
                "identity": "synthetic",
                "seen_count": count,
            }
            await rt._commit(state)

        monkeypatch.setitem(
            slots.OPERATIONS, "synthetic_sighting", slots.Operation(change_sighting)
        )
        await runtime.submit("synthetic_sighting", 1)
        started = perf_counter()
        path, body = await stage_request(client, clock, runtime, route, package)
        review_seconds = perf_counter() - started
        initial_revision = runtime.state.active_revision
        initial_count = await store.pool.fetchval("SELECT count(*) FROM cc_object_catalog_entry")
        inject_conflict = True
        async with client.post("/api/v1/" + path, headers=INGRESS, json=body) as rejected:
            assert rejected.status == 202
        assert (await outcome(body["request_id"], conflict=True))[
            "error"
        ] == "object_version_conflict"
        assert runtime.state.active_revision == initial_revision
        assert conflict_key is not None
        await store.pool.execute(
            "DELETE FROM cc_object_catalog_entry WHERE catalog_key=$1 AND key=$2", *conflict_key
        )
        assert (
            await store.pool.fetchval("SELECT count(*) FROM cc_object_catalog_entry")
            == initial_count
        )
        inject_conflict = False
        body["request_id"] = id_ = str(uuid4())
        sql_times.clear()
        lags.clear()
        print(route, "preparing", *profile.report(3), sep="\n")
        profile.clear()
        full_clones.clear()
        queued_generation = runtime.state.generation
        started = perf_counter()
        # The client abandons the response after acceptance. A new request knows only the ID.
        async with client.post("/api/v1/" + path, headers=INGRESS, json=body) as response:
            assert response.status == 202
            assert response.headers["Location"] == f"work/jobs/{id_}"
            response.close()
        reconnect.set()
        await runtime.submit("synthetic_sighting", 2)
        result = await outcome(id_)
        assert result["revision"] == initial_revision + 1
        assert observations and observations[0][0] > queued_generation + 1
        assert observations[0][1] is not None
        assert observations[0][1] == observations[0][2]
        assert len(fake.connections) == 2 and runtime.first_snapshot
        current = max(
            (row for row in runtime.config.catalogs if row.catalog_id == catalog_id),
            key=lambda row: row.version,
        )
        assert (
            await store.pool.fetchval(
                "SELECT (payload->>'seen_count')::int FROM catalog_sighting WHERE key=$1",
                head_key(current) + ":synthetic",
            )
            == 2
        )
        pulse_task.cancel()
        await asyncio.gather(pulse_task, return_exceptions=True)
        await runtime.submit("tick")
        published = runtime.state.publication_seq
        async with asyncio.timeout(12):
            while (
                fake.projection_cache.sequence < published
                or "fixture.echo" not in fake.projection_cache.rows
            ):
                await clock.sleep(0.05)
        value = runtime.snapshot()["contracts"]["fixture.echo"]["fields"]["value"]["value"]
        assert fake.projection_cache.rows["fixture.echo"]["value"] == value
        assert (
            await store.pool.fetchval("SELECT count(*) FROM cc_object_catalog_entry")
            == initial_count + SIZE
        )
        assert (
            await store.pool.fetchval(
                "SELECT count(*) FROM cc_object_change WHERE kind='catalog_entry' AND registry_version=$1",
                result["revision"],
            )
            == SIZE
        )
        assert (await (await client.get("/api/v1/registry/active", headers=HEADERS)).json())[
            "revision"
        ] == result["revision"]
        async with client.post("/api/v1/" + path, headers=INGRESS, json=body) as repeated:
            assert repeated.status == 202
            assert (await repeated.json())["id"] == id_
        assert await outcome(id_) == result
        assert len(observations) == 1
        status_started = perf_counter()
        async with client.get(f"/api/v1/work/jobs/{id_}", headers=HEADERS) as response:
            job = await response.json()
            assert job["phase"] == "finished" and job["preparation_ms"] > 0
            assert "revision" not in job
            status_bytes = len(await response.read())
        status_ms = 1000 * (perf_counter() - status_started)
        assert sql_times and max(sql_times) < settings.database_command_timeout_s / 2
        assert not full_clones
        total = perf_counter() - started
        print(
            f"{route}: review_s={review_seconds:.3f} worker_ms={job['preparation_ms']} save_s={total:.3f} "
            f"writer_s={observations[0][3]:.3f} sql_max_s={max(sql_times):.3f} "
            f"loop_max_ms={1000 * max(lags):.2f} full_clones={len(full_clones)} "
            f"full_clone_ms={1000 * sum(full_clones):.2f} "
            f"status_ms={status_ms:.2f} status_bytes={status_bytes}"
        )
        print(*profile.report(), sep="\n")
    finally:
        profile.__exit__()
        gc.unfreeze()
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        await session.close()
        await runtime.stop()
        await store.close()
