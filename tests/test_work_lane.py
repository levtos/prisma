"""The work process stays outside the serial writer and preserves its receipts."""

import asyncio
import sys
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock
from urllib.parse import unquote, urlsplit
from uuid import UUID, uuid4

import asyncpg
import pytest
from aiohttp import web

from core_contracts import slots
from core_contracts.api import API, LOGICAL_ROUTES, PARAMETERIZED_ROUTES
from core_contracts.clock import SystemClock
from core_contracts.operations import OperationsSettings
from core_contracts.persistence import PostgresStore
from core_contracts.runtime import Work
from core_contracts.security import Tokens
from core_contracts.setup import Setup
from core_contracts.work_capacity import READ_CONNECTION_LIMIT, WorkCapacity
from core_contracts.work_client import WorkClient
from core_contracts.work_coordinator import Coordinator, Worker
from core_contracts.work_journal import WorkJournal
from core_contracts.work_routes import job_route, read_route
from core_contracts.work_worker import READ_OPERATIONS, WorkerRuntime

from .conftest import activate
from .test_postgres import database as database

MIGRATIONS = Path(__file__).resolve().parents[1] / "migrations"


def test_route_manifest_matches_core_and_extensions(runtime, tmp_path):
    local_core = {
        "bindings",
        "capabilities",
        "commands",
        "contracts",
        "definitions",
        "diagnostics",
        "editorial",
        "ha/contexts",
        "ha/entities",
        "info",
        "manual-restarts",
        "operations/projection",
        "operations/settings",
        "operations/settings/reset",
        "operations/wait",
        "reasons",
        "registry/active",
        "registry/active/export",
        "registry/drafts",
        "registry/rollback",
        "registry/schema",
        "snapshot",
        "sources",
        "sources/calendar-status",
        "system/state",
        "tokens",
        "tokens/rotate",
        "types",
        "work/jobs",
    }
    work_core = {
        "diagnostics/problems",
        "history/retention/preview",
        "history/retention/run",
        "history/rollups",
        "portable/export",
        "portable/preview",
        "portable/stage",
        "registry/freshness",
        "registry/freshness/proposals",
        "registry/revisions",
        "registry/validate",
    }
    assert LOGICAL_ROUTES == local_core | work_core
    assert {name for _, name in PARAMETERIZED_ROUTES} == {
        "contracts/{id}",
        "commands/{id}",
        "diagnostics/contracts/{id}",
        "manual-restarts/preview/{id}",
        "manual-sources/{id}/observations",
        "manual-sources/{id}/requests/{request_id}",
        "evidence/reference/{id}",
        "evidence/{id}",
        "history/{id}",
        "registry/revisions/{id}",
        "registry/activation-requests/{id}",
        "registry/continuations/{id}",
        "registry/drafts/{id}",
        "work/jobs/{id}",
    }
    app = API(runtime, Tokens(tmp_path / "secrets"), "synthetic").application()
    registered = {resource.canonical for resource in app.router.resources()}
    catalogues = {
        "catalogs",
        "catalogs/care",
        "catalogs/care/queue",
        "catalogs/classes/migration",
        "catalogs/classes/rollback",
        "catalogs/classes/outputs",
        "catalogs/care/inspect",
        "catalogs/care/export",
        "catalogs/care/detail",
        "catalogs/care/preview",
        "catalogs/care/write",
        "catalogs/scope/preview",
        "catalogs/scope/apply",
        "catalogs/cleanup/preview",
        "catalogs/cleanup/apply",
        "catalogs/entries",
        "catalogs/preview",
        "catalogs/entry",
        "catalogs/history",
        "catalogs/revision",
    }
    titles = {
        "title-sync/mapping",
        "title-sync/preview",
        "title-sync/page",
        "title-sync/cancel",
        "title-sync/diff",
        "title-sync/apply",
        "title-sync/requests",
        "title-import/preview",
        "title-import/stage",
    }
    assert registered == {"/api/v1/" + path for path in catalogues | titles} | {
        "/health/live",
        "/health/ready",
        "/api/v1/ws",
        "/api/v1/{path}",
    }
    assert not job_route("PUT", "work/jobs/../../pressure")
    assert read_route("GET", "registry/revisions")
    assert read_route("GET", "registry/revisions/1")
    assert read_route("GET", "catalogs/revision")


async def test_local_routes_and_loop_remain_responsive_with_a_busy_subprocess(
    runtime, config, tmp_path, aiohttp_client, monkeypatch
):
    sources = [
        {
            **config["sources"][0],
            "source_id": f"source.synthetic_{index}",
            "physical_source_key": f"physical.synthetic_{index}",
        }
        for index in range(180)
    ]
    config["sources"] = sources
    config["bindings"] = [
        {
            **config["bindings"][0],
            "binding_id": f"binding.synthetic_{index}",
            "source_id": source["source_id"],
            "adapter": {"kind": "ha_state", "ha_entity_id": f"sensor.synthetic_{index}"},
        }
        for index, source in enumerate(sources)
    ]
    config["contracts"] = [
        {
            **config["contracts"][0],
            "contract_id": f"fixture.synthetic_{index}",
            "inputs": [{"name": "a", "ref": sources[index % len(sources)]["source_id"]}],
        }
        for index in range(200)
    ]
    await activate(runtime, config)
    tokens = Tokens(tmp_path / "secrets")
    frontend = tmp_path / "frontend"
    frontend.mkdir()
    (frontend / "index.html").write_text("<h1>Wuschel</h1>", encoding="utf-8")
    setup = Setup(tmp_path, None)
    work = WorkClient(runtime.clock)

    async def jobs(request, path):
        return web.json_response({"jobs": []})

    monkeypatch.setattr(work, "jobs", jobs)
    monkeypatch.delenv("SUPERVISOR_TOKEN", raising=False)
    runtime.entity_discovery = AsyncMock(
        return_value=[{"entity_id": f"sensor.synthetic_{i:04}"} for i in range(800)]
    )
    api = API(
        runtime,
        tokens,
        "synthetic",
        work=work,
        setup=setup,
        frontend=frontend,
        ingress_address="127.0.0.1",
    )
    api.auth_limiter.limit = api.job_poll_limiter.limit = api.limiter.limit = 2000
    client = await aiohttp_client(api.application(ingress=True))
    draft = await runtime.submit("draft_create", {"config": config, "expected_active_revision": 1})
    draft_id = draft["draft_id"]
    headers = {"Authorization": "Bearer " + tokens.values["admin"]}
    clock = asyncio.get_running_loop()
    lag = []

    async def meter():
        never = asyncio.Event()
        while True:
            before = clock.time()
            try:
                await asyncio.wait_for(never.wait(), 0.02)
            except TimeoutError:
                lag.append(clock.time() - before - 0.02)

    sampler = asyncio.create_task(meter())
    child = await asyncio.create_subprocess_exec(
        sys.executable,
        "-c",
        "from time import monotonic\nend = monotonic() + 12\nwhile monotonic() < end:\n    pass\n",
    )
    try:
        local_reads = {
            "/": {200},
            "/health/live": {200},
            "/health/ready": {200, 503},
            **{
                "/api/v1/" + path: {200}
                for path in (
                    "bindings",
                    "capabilities",
                    "contracts",
                    "contracts/fixture.synthetic_0",
                    "definitions",
                    "diagnostics",
                    "diagnostics/contracts/fixture.synthetic_0?include_inputs=1",
                    "editorial",
                    "evidence/source.synthetic_0",
                    "ha/contexts",
                    "ha/entities",
                    "info",
                    "manual-restarts/preview/fixture.synthetic_0",
                    "operations/settings",
                    "reasons",
                    "registry/activation-requests/synthetic",
                    "registry/active",
                    "registry/active/export",
                    "registry/drafts",
                    f"registry/drafts/{draft_id}",
                    "registry/schema",
                    "setup/bridge",
                    "setup/status",
                    "snapshot",
                    "snapshot?contracts=fixture.synthetic_0",
                    "sources",
                    "sources/calendar-status",
                    "system/state",
                    "tokens",
                    "types",
                    "work/jobs",
                    "work/jobs/00000000-0000-0000-0000-000000000189",
                    "work/jobs/00000000-0000-0000-0000-000000000189/result",
                )
            },
            "/api/v1/operations/wait": {204},
            "/api/v1/commands/synthetic": {404},
            "/api/v1/evidence/reference/synthetic": {404},
            "/api/v1/manual-sources/source.synthetic_0/requests/synthetic": {404},
            "/api/v1/registry/continuations/synthetic": {400},
            "/api/v1/catalogs/entry?catalog_id=synthetic&definition_version=1&identity=missing": {
                400
            },
            "/api/v1/catalogs/history?catalog_id=synthetic&definition_version=1": {400},
        }
        for path, statuses in local_reads.items():
            times = []
            for _ in range(20):
                started = clock.time()
                response = await client.get(path, headers=headers)
                assert response.status in statuses, (path, response.status)
                await response.read()
                times.append(clock.time() - started)
            assert sorted(times)[18] <= 0.05, (path, times)
        async with client.ws_connect("/api/v1/ws", headers=headers) as socket:
            await socket.send_json({"type": "hello", "protocol_version": 1})
            assert (await socket.receive_json())["type"] == "welcome"
            assert (await socket.receive_json())["type"] == "service_state"
            times = []
            for _ in range(20):
                started = clock.time()
                await socket.send_json({"type": "subscribe"})
                assert (await socket.receive_json())["type"] == "snapshot"
                times.append(clock.time() - started)
            assert sorted(times)[18] <= 0.05, ("ws", times)
        assert child.returncode is None
        assert lag and max(lag) <= 1
    finally:
        if child.returncode is None:
            child.kill()
        await child.wait()
        sampler.cancel()
        await asyncio.gather(sampler, return_exceptions=True)


def test_work_pool_capacity_and_protection():
    capacity = WorkCapacity.for_cpus(4)
    assert (capacity.cpus, capacity.needed, capacity.maximum) == (4, 3, 6)
    assert capacity.slots("normal") == 6
    assert capacity.slots("angespannt") == 1
    assert capacity.slots("geschützt") == 0
    assert WorkCapacity.for_cpus(4, 4).maximum == 4
    assert WorkCapacity.for_cpus(1).maximum == 1
    assert WorkCapacity.for_cpus(16).normal_slots == READ_CONNECTION_LIMIT


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "diagnostics/problems"),
        ("GET", "history/query/contracts"),
        ("GET", "catalogs"),
        ("GET", "catalogs/care"),
        ("GET", "catalogs/classes/outputs"),
        ("POST", "registry/freshness/proposals"),
        ("POST", "registry/drafts/example/activation-preview"),
        ("POST", "portable/preview"),
    ],
)
def test_work_admission_is_explicit(method, path):
    assert read_route(method, path)


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "contracts"),
        ("GET", "registry/drafts/example"),
        ("POST", "registry/drafts/example/activate"),
        ("POST", "registry/rollback"),
        ("POST", "operations/settings/reset"),
        ("POST", "history/query/contracts"),
        ("GET", "unknown"),
    ],
)
def test_truth_and_control_routes_are_local(method, path):
    assert not read_route(method, path)


def test_registered_operations_have_a_closed_classification():
    local = {
        "activate",
        "rollback",
        "audit",
        "catalog_tick",
        "draft_create",
        "draft_delete",
        "draft_update",
        "editorial_area_refresh",
        "editorial_put",
        "legacy_refresh_prepare",
        "management_commit",
        "management_snapshot",
        "manual_restart",
        "manual_restart_preview",
        "service_claim",
        "service_complete",
    }
    prepared = {
        "catalog_care_write",
        "catalog_cleanup_apply",
        "catalog_cleanup_prepared",
        "catalog_class_rollback_prepared",
        "catalog_scope_apply",
        "catalog_scope_prepared",
        "catalog_write",
        "catalog_write_prepared",
        "draft_complete",
        "draft_reconcile",
        "portable_stage",
        "portable_stage_prepared",
        "retention_run",
        "retention_run_prepared",
        "title_stage",
        "title_sync_apply",
        "title_sync_apply_prepared",
    }
    assert not (local & prepared or local & READ_OPERATIONS or prepared & READ_OPERATIONS)
    assert set(slots.OPERATIONS) == local | prepared | READ_OPERATIONS
    assert set(slots.SUBMIT) == {
        "activate",
        "catalog_cleanup_preview",
        "draft_create",
        "draft_preview",
        "draft_update",
        "portable_export",
        "portable_preview",
        "rollback",
        "title_sync_preview",
        "validate",
    }
    assert set(slots.OPERATION_PREFIXES) == {"continuation_"}
    assert set(slots.SUBMIT_PREFIXES) == {"catalog_care_"}


async def test_worker_disallows_truth_write_before_dispatch(runtime):
    worker = WorkerRuntime(runtime.store, runtime.clock, runtime.types)
    with pytest.raises(RuntimeError, match="work_read_only"):
        await worker.submit("activate", {})
    with pytest.raises(RuntimeError, match="work_read_only"):
        await worker.submit("catalog_write_prepared", {})
    assert worker.queue.empty()


async def test_authenticated_job_reads_keep_a_separate_budget(
    runtime, tmp_path, aiohttp_client, monkeypatch
):
    work = WorkClient(runtime.clock)

    async def jobs(request, path):
        assert request["actor"] == {"kind": "token", "role": "admin"}
        return web.json_response({"jobs": []})

    monkeypatch.setattr(work, "jobs", jobs)
    tokens = Tokens(tmp_path / "secrets")
    api = API(runtime, tokens, "synthetic", work=work)
    api.auth_limiter.limit = 3
    api.limiter.limit = 3
    client = await aiohttp_client(api.application())
    headers = {"Authorization": "Bearer " + tokens.values["admin"]}
    assert (await client.get("/api/v1/work/jobs")).status == 401
    for _ in range(5):
        assert (await client.get("/api/v1/work/jobs", headers=headers)).status == 200
    for _ in range(2):
        assert (await client.get("/api/v1/info", headers=headers)).status == 200
    assert (await client.get("/api/v1/info", headers=headers)).status == 429
    assert (await client.get("/api/v1/work/jobs", headers=headers)).status == 200
    assert (await client.get("/api/v1/work/jobs")).status == 429


async def test_protected_coordinator_keeps_admitted_work_running(tmp_path):
    journal = AsyncMock()
    gate = asyncio.Event()
    task = asyncio.create_task(gate.wait())
    coordinator = Coordinator(journal, {}, WorkCapacity.for_cpus(4), tmp_path)
    worker = Worker(MagicMock(), 0, tmp_path, job=UUID(int=189), task=task)
    coordinator.workers.append(worker)
    try:
        coordinator.set_pressure("geschützt")
        await coordinator.fill_slots()
        assert not task.cancelling()
        journal.claim.assert_not_awaited()
        gate.set()
        assert await task
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)


async def test_protected_client_claims_a_prepared_result_when_writer_frees(runtime, monkeypatch):
    apply = AsyncMock()
    work = WorkClient(runtime.clock, apply=apply, writer_idle=runtime.writer_idle)
    work.session = session = MagicMock()
    work.set_pressure("geschützt")
    claim = AsyncMock()
    monkeypatch.setattr(work, "publish_next_commit", claim)
    runtime.active_work = Work("tick", None)
    pauses = 0

    async def advance(_seconds):
        nonlocal pauses
        pauses += 1
        if pauses == 1:
            claim.assert_not_awaited()
            runtime.active_work = None
        else:
            work.session = None

    monkeypatch.setattr(runtime.clock, "sleep", advance)
    await work.publish_commits()
    claim.assert_awaited_once_with(session, apply)


@pytest.mark.postgres
async def test_work_list_only_shows_recent_own_actions_and_undismissed_failures(database):
    store = PostgresStore(database, MIGRATIONS, tls=False)
    await store.open()
    try:
        journal = WorkJournal(store._writer())
        owner, other = "ingress:admin", "token:admin"

        async def no_body():
            for part in ():
                yield part

        async def admit(operation, visible, owner_id=owner):
            job_id = uuid4()
            await journal.admit(
                job_id,
                owner_id,
                operation,
                {
                    "method": "GET",
                    "path": operation,
                    "visible": visible,
                    "long": False,
                },
                no_body(),
            )
            return job_id

        # A b34 receipt has no display intent in the persisted request hash.
        auto = uuid4()
        route = "diagnostics/problems"
        metadata = {"method": "GET", "path": route, "long": False}
        await journal.admit(auto, owner, route, metadata, no_body())
        assert (await journal.admit(auto, owner, route, {**metadata, "visible": False}, no_body()))[
            "id"
        ] == str(auto)
        own = await admit("catalogs/care/inspect", True)
        finished = await admit("catalogs/care/export", True)
        failed = await admit("catalogs/care/inspect", True)
        await admit("catalogs/care/export", True, other)
        await journal.connection.execute(
            "UPDATE cc_work_job SET phase='finished', updated_at=clock_timestamp() WHERE id=$1",
            finished,
        )
        await journal.connection.execute(
            "UPDATE cc_work_job SET phase='failed', error_code='catalog_content_conflict', "
            "updated_at=clock_timestamp() - interval '2 days' WHERE id=$1",
            failed,
        )
        assert {job["id"] for job in await journal.list(owner)} == set(
            map(str, [own, finished, failed])
        )
        assert await journal.get(auto, owner) is not None
        await journal.connection.execute(
            "UPDATE cc_work_job SET updated_at=clock_timestamp() - interval '4 minutes' WHERE id=$1",
            finished,
        )
        await journal.prune()
        assert {job["id"] for job in await journal.list(owner)} == {str(own), str(failed)}
        assert (await journal.get(failed, owner))["error"] == "catalog_content_conflict"
        assert not await journal.dismiss_failure(failed, other)
        assert await journal.dismiss_failure(failed, owner)
        assert {job["id"] for job in await journal.list(owner)} == {str(own)}
        assert await journal.get(failed, owner) is not None
    finally:
        await store.close()


@pytest.mark.postgres
@pytest.mark.skipif(sys.platform != "linux", reason="Supervisor process IPC uses Unix sockets")
@pytest.mark.timeout(90)
async def test_work_survives_pause_and_isolates_owner(database, runtime, tmp_path, aiohttp_client):
    database_config = urlsplit(database)
    store = PostgresStore(database, MIGRATIONS, tls=False)
    await store.open()
    clock = SystemClock()
    clock_task = asyncio.create_task(clock.run())
    work = WorkClient(clock)
    tokens = Tokens(tmp_path / "secrets")
    client = await aiohttp_client(API(runtime, tokens, "synthetic", work=work).application())
    work.set_pressure("geschützt")
    task = asyncio.create_task(
        work.supervise(
            {
                "connection": {
                    "host": database_config.hostname,
                    "port": database_config.port or 5432,
                    "database": unquote(database_config.path.removeprefix("/")),
                    "user": unquote(database_config.username or ""),
                    "password": unquote(database_config.password or ""),
                    "sslmode": "disable",
                },
                "operations": OperationsSettings(work_max_workers=2).model_dump(mode="json"),
                "installation_id": "synthetic",
            }
        )
    )
    headers = {"Authorization": "Bearer " + tokens.values["admin"], "Prefer": "respond-async"}
    try:
        await asyncio.wait_for(work.ready.wait(), 30)
        response = await client.get("/api/v1/history/query/contracts", headers=headers)
        assert response.status == 202
        location = "/api/v1/" + response.headers["Location"]
        receipt = await response.json()
        assert receipt["phase"] == "waiting"
        stored = await store._writer().fetchrow(
            "SELECT phase, owner FROM cc_work_job WHERE id=$1", UUID(receipt["id"])
        )
        assert stored is not None and stored["owner"] == "token:admin"
        consumer = {"Authorization": "Bearer " + tokens.values["consumer"]}
        assert (await client.get(location, headers=consumer)).status == 403
        assert (await client.get("/api/v1/registry/drafts", headers=headers)).status == 200

        work.set_pressure("normal")
        async with asyncio.timeout(30):
            while (result := await client.get(location + "/result", headers=headers)).status == 202:
                await clock.sleep(0.15)
        assert result.status == 200 and (await result.json())["items"] == []

        catalog_response = await client.get("/api/v1/catalogs", headers=headers)
        assert catalog_response.status == 202
        catalog_result = "/api/v1/" + catalog_response.headers["Location"] + "/result"
        async with asyncio.timeout(30):
            while (result := await client.get(catalog_result, headers=headers)).status == 202:
                await clock.sleep(0.15)
        assert result.status == 200 and await result.json() == []
        assert (await (await client.get("/api/v1/work/jobs", headers=headers)).json())["jobs"] == []

        protected = await asyncpg.connect(
            database, ssl=False, server_settings={"default_transaction_read_only": "on"}
        )
        try:
            with pytest.raises(asyncpg.ReadOnlySQLTransactionError):
                await protected.execute("DELETE FROM cc_meta")
        finally:
            await protected.close()
    finally:
        task.cancel()
        clock_task.cancel()
        await asyncio.gather(task, clock_task, return_exceptions=True)
        await store.close()
