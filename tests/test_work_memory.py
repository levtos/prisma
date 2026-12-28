"""A work process keeps no job's data once the job is answered (#366)."""

import asyncio
import gc
import json
import os
import sys
import weakref
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from aiohttp.test_utils import TestClient, TestServer

from core_contracts import work_coordinator
from core_contracts.api import API
from core_contracts.clock import FakeClock, SystemClock
from core_contracts.operations import OperationsSettings
from core_contracts.persistence import PostgresStore
from core_contracts.portable import export
from core_contracts.runtime import Runtime
from core_contracts.testing.contract_types import type_registry
from core_contracts.work_artifacts import ARTIFACT_CHUNK
from core_contracts.work_capacity import WorkCapacity
from core_contracts.work_coordinator import Coordinator, Worker
from core_contracts.work_process import WorkProcess

from .conftest import activate
from .test_core import NOW
from .test_declarative import definition, registry
from .test_postgres import MIGRATIONS
from .test_postgres import database as database
from .test_registry_sources_postgres import wide
from .test_truth_lane_acceptance import worker_config

ADMIN = {"kind": "ingress", "role": "admin"}


@pytest.mark.parametrize("path", ["registry/revisions", "catalogs"])
async def test_a_finished_job_app_releases_its_api(runtime, path):
    """aiohttp caches every handler it wraps in app middlewares, for the whole process."""
    api = API(runtime, None, "synthetic")
    async with TestClient(TestServer(api.application(work_actor=ADMIN))) as client:
        answer = await client.get("/api/v1/" + path)
        assert answer.status == 200
        # The boundary still stands around the route.
        assert answer.headers["X-Content-Type-Options"] == "nosniff"
    held = weakref.ref(api)
    del api, client, answer
    for _ in range(3):
        await SystemClock().sleep(0)
        gc.collect()
    assert held() is None


class Journal:
    """Only what one running job asks of the journal."""

    def __init__(self):
        self.request = b""
        self.results = []

    async def artifact(self, job_id, kind):
        # In pieces, as the real journal stores them: one frame has a size limit.
        for offset in range(0, len(self.request), ARTIFACT_CHUNK):
            yield self.request[offset : offset + ARTIFACT_CHUNK]

    async def append(self, job_id, kind, part, piece):
        pass

    async def complete(self, job_id, phase, **outcome):
        self.results.append((phase, outcome.get("result_status"), outcome.get("error")))

    async def waiting(self):
        return False


async def run_job(coordinator, worker, path, body):
    coordinator.journal.request = json.dumps(body).encode()
    worker.job = uuid4()
    metadata = {
        "method": "POST",
        "path": path,
        "query": {},
        "headers": {"Content-Type": "application/json", "X-Authoring-Protocol": "2"},
        "actor": ADMIN,
    }
    await coordinator.execute(worker, worker.job, metadata)
    assert coordinator.journal.results[-1][:2] == ("finished", 200), coordinator.journal.results[-1]


async def test_an_overgrown_process_is_replaced_only_when_it_has_no_job(tmp_path, monkeypatch):
    held = {}
    monkeypatch.setattr(work_coordinator, "resident_bytes", held.get)
    journal = AsyncMock()
    journal.waiting.return_value = False
    configuration = {"operations": {"work_memory_growth_mb": 64}}
    coordinator = Coordinator(journal, configuration, WorkCapacity(1, 1, 1), tmp_path)

    def process(pid):
        child = MagicMock(stop=AsyncMock())
        child.process = SimpleNamespace(returncode=None, pid=pid)
        directory = tmp_path / str(pid)
        directory.mkdir()
        return Worker(child, coordinator.loop.time(), directory, start_bytes=100 << 20)

    old, fresh = process(1), process(2)
    coordinator.workers.append(old)

    async def start():
        coordinator.workers.append(fresh)
        return fresh

    monkeypatch.setattr(coordinator, "start_worker", start)
    held[1] = 164 << 20
    await coordinator.fill_slots()
    assert coordinator.workers == [old]  # exactly at the limit
    held[1] += 1
    old.job = uuid4()
    await coordinator.fill_slots()
    assert coordinator.workers == [old]
    old.child.stop.assert_not_awaited()
    old.job = None
    await coordinator.fill_slots()
    assert coordinator.workers == [fresh]
    old.child.stop.assert_awaited_once()


def noted(worker, jobs):
    log = worker.directory / "held"
    lines = log.read_text(encoding="ascii").split() if log.exists() else []
    return [int(line) for line in lines] if len(lines) >= jobs else None


@pytest.mark.postgres
@pytest.mark.skipif(sys.platform != "linux", reason="Supervisor process IPC uses Unix sockets")
@pytest.mark.timeout(240)
async def test_twenty_jobs_leave_one_runtime_and_level_memory(
    database, config, tmp_path, monkeypatch
):
    installation = str(uuid4())
    settings = OperationsSettings(work_max_workers=1)
    store = PostgresStore(database, MIGRATIONS, tls=False, object_storage=True)
    await store.open()
    runtime = Runtime(store, FakeClock(NOW), type_registry())
    runtime.installation_id = installation
    try:
        await runtime.start()
        await activate(runtime, wide(registry(config, definition()), 120))
        revision = runtime.state.active_revision
        package = export(runtime, runtime.state, {"expected_active_revision": revision})
        jobs = [
            ("portable/preview", {"package": package, "apply_to_active": True}),
            (
                "registry/batch/preview",
                {
                    "expected_active_revision": revision,
                    "config": runtime.state.registry_head()["config"],
                },
            ),
        ]
    finally:
        await runtime.stop()
        await store.close()

    start = WorkProcess.start.__func__

    async def probed(cls, module, configuration, *args, **kwargs):
        root = Path(__file__).parent.parent
        return await start(cls, "tests.work_probe", configuration, *args, cwd=root)

    monkeypatch.setattr(work_coordinator.WorkProcess, "start", classmethod(probed))
    coordinator = Coordinator(
        Journal(), worker_config(database, settings, installation), WorkCapacity(1, 1, 1), tmp_path
    )
    try:
        worker = await coordinator.start_worker()
        resident = []
        for number in range(20):
            await run_job(coordinator, worker, *jobs[number % 2])
            async with asyncio.timeout(20):
                while (held := noted(worker, number + 1)) is None:
                    await SystemClock().sleep(0.02)
            assert held[-1] <= 1, held
            statm = Path(f"/proc/{worker.child.process.pid}/statm").read_text()
            resident.append(int(statm.split()[1]) * os.sysconf("SC_PAGE_SIZE"))
        # Six jobs warm the process up; after that each further one must leave nothing.
        growth = max(resident[14:]) - max(resident[4:6])
        assert growth < 12 * 1024 * 1024, [value // (1024 * 1024) for value in resident]

        # The safety net on a real process: replaced when idle, and the next job runs.
        first = worker.child.process.pid
        coordinator.memory_growth = 0
        await coordinator.fill_slots()
        (fresh,) = coordinator.workers
        assert fresh.child.process.pid != first
        coordinator.memory_growth = 1 << 40
        await run_job(coordinator, fresh, *jobs[0])
    finally:
        for worker in coordinator.workers[:]:
            await coordinator.drop_idle(worker)
