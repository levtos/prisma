"""Coordinator entry point. Owns job scheduling, and no truth handlers."""

import asyncio
import json
import logging
import os
import re
import shutil
import sys
import tempfile
from collections.abc import AsyncIterator
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from uuid import UUID

from aiohttp import web

from .database_address import connect as connect_database
from .database_address import remember_address
from .errors import diagnostic_code
from .model import canonical, checksum
from .operations import OperationsSettings
from .setup import Connection
from .work_artifacts import ARTIFACT_CHUNK, PLAN_KINDS
from .work_capacity import WORKER_IDLE_S, WorkCapacity
from .work_journal import JobConflict, WorkJournal
from .work_process import (
    FRAME_LIMIT,
    WORKER_FAILURE_FILE,
    WorkProcess,
    exit_with_parent,
    read_frame,
    resident_bytes,
    write_frame,
)
from .work_routes import is_long, read_operation, work_route, write_operation

LOGGER = logging.getLogger(__name__)
WORKER_READY_TIMEOUT = 15
MAX_BODY = 50 * 1024 * 1024
TITLE_BODY = 102 * 1024 * 1024
FORWARDED = {
    "work_worker_failed": ("job_id", "operation", "phase", "error_code"),
    "work_worker_recycled": ("metrics",),
}


@dataclass
class Worker:
    child: WorkProcess
    idle_at: float
    directory: Path
    job: UUID | None = None
    long: bool = False
    task: asyncio.Task[None] | None = None
    pause: bool = False
    start_bytes: int | None = None


class Coordinator:
    def __init__(
        self,
        journal: WorkJournal,
        configuration: dict[str, Any],
        capacity: WorkCapacity,
        directory: Path,
    ) -> None:
        self.directory = directory
        self.journal = journal
        self.configuration = configuration
        self.capacity = capacity
        self.workers: list[Worker] = []
        self.pressure = "normal"
        self.memory_growth = (
            1024
            * 1024
            * OperationsSettings.model_validate(
                configuration.get("operations", {})
            ).work_memory_growth_mb
        )
        self.wake = asyncio.Event()
        self.loop = asyncio.get_running_loop()

    async def start_worker(self) -> Worker:
        directory = Path(tempfile.mkdtemp(prefix="worker-", dir=self.directory))
        child: WorkProcess | None = None
        try:
            child = await WorkProcess.start(
                "core_contracts.work_worker", self.configuration, str(directory)
            )
            async with asyncio.timeout(WORKER_READY_TIMEOUT):
                if await child.receive() != b"ready":
                    raise ValueError("work_worker_invalid_startup")
        except BaseException:
            if child is not None:
                await child.stop()
            shutil.rmtree(directory, ignore_errors=True)
            raise
        worker = Worker(child, self.loop.time(), directory)
        worker.start_bytes = resident_bytes(child.process.pid)
        self.workers.append(worker)
        return worker

    async def drop_idle(self, worker: Worker) -> None:
        self.workers.remove(worker)
        await worker.child.stop()
        shutil.rmtree(worker.directory, ignore_errors=True)

    @staticmethod
    def failure_code(body: bytes) -> str | None:
        try:
            result = json.loads(body)
        except ValueError, UnicodeError:
            return None
        code = result.get("error") if isinstance(result, dict) else None
        return (
            code if isinstance(code, str) and re.fullmatch(r"[a-z][a-z0-9_]{0,79}", code) else None
        )

    async def execute(self, worker: Worker, job_id: UUID, metadata: dict[str, Any]) -> None:
        phase = "request"
        try:
            async with asyncio.timeout(600 if worker.long else 90):
                await worker.child.send(canonical({**metadata, "job_id": str(job_id)}).encode())
                async for piece in self.journal.artifact(job_id, "request"):
                    await worker.child.send(piece)
                await worker.child.send(b"")
                phase = "response"
                envelope = json.loads(await worker.child.receive())
                status = envelope.get("status") if isinstance(envelope, dict) else None
                if not isinstance(status, int) or not 200 <= status <= 599:
                    raise ValueError("work_response_invalid")
                phase = "result"
                part = 0
                error_body = bytearray()
                while piece := await worker.child.receive():
                    if status >= 400 and len(error_body) < FRAME_LIMIT:
                        error_body.extend(piece[: FRAME_LIMIT - len(error_body)])
                    await self.journal.append(job_id, "result", part, piece)
                    part += 1
                phase = "plan"
                plan = None
                commit = envelope.get("commit")
                if commit is not None:
                    if status >= 400 or commit != write_operation(
                        metadata["method"], metadata["path"]
                    ):
                        raise ValueError("work_commit_invalid")
                    part = 0
                    while piece := await worker.child.receive():
                        await self.journal.append(job_id, "plan", part, piece)
                        part += 1
                if published := envelope.get("plan"):
                    kind, key = published
                    if kind not in PLAN_KINDS or not isinstance(key, str) or len(key) > 64:
                        raise ValueError("work_plan_identity_invalid")
                    part = 0
                    while piece := await worker.child.receive():
                        await self.journal.append(job_id, "plan", part, piece)
                        part += 1
                    plan = (kind, key, checksum(metadata["actor"]))
            phase = "journal"
            if commit is not None:
                await self.journal.prepare_commit(job_id, commit)
                return
            await self.journal.complete(
                job_id,
                "finished" if status < 400 else "failed",
                error=self.failure_code(bytes(error_body)) if status >= 400 else None,
                result_status=status,
                plan=plan,
            )
        except asyncio.CancelledError:
            await worker.child.stop()
            if worker.pause:
                await self.journal.requeue(job_id)
            else:
                await self.journal.complete(job_id, "cancelled")
            raise
        except (OSError, EOFError, ValueError, TypeError) as error:
            # The pipe can close just before the event loop records the exit status.
            if isinstance(error, (EOFError, BrokenPipeError, ConnectionResetError)):
                with suppress(TimeoutError):
                    await asyncio.wait_for(worker.child.process.wait(), timeout=0.25)
            exit_code = worker.child.process.returncode
            await worker.child.stop()
            reason = diagnostic_code(error) if exit_code is None else f"exit_{exit_code}"
            with suppress(OSError, UnicodeError):
                reported = (worker.directory / WORKER_FAILURE_FILE).read_text(encoding="ascii")
                if len(reported) <= 160 and re.fullmatch(
                    r"[A-Za-z_][\w]*(?:@[\w]+\.[\w]+)?", reported
                ):
                    reason = reported
            method, path = metadata["method"], metadata["path"]
            operation = path if write_operation(method, path) else read_operation(method, path)
            LOGGER.warning(
                "work_worker_failed",
                extra={
                    "job_id": str(job_id),
                    "operation": operation or "unknown",
                    "phase": phase,
                    "error_code": reason,
                },
            )
            await self.journal.complete(
                job_id, "failed", error="work_worker_failed", failure_reason=reason
            )
        finally:
            worker.job = None
            worker.task = None
            worker.idle_at = self.loop.time()
            self.wake.set()

    def set_pressure(self, state: str) -> None:
        if state != self.pressure:
            self.pressure = state
            self.wake.set()

    async def schedule(self) -> None:
        prune_at = self.loop.time() + 60
        try:
            while True:
                await self.fill_slots()
                if self.loop.time() >= prune_at:
                    await self.journal.prune()
                    prune_at = self.loop.time() + 60
                try:
                    async with asyncio.timeout(1):
                        await self.wake.wait()
                except TimeoutError:
                    pass
                self.wake.clear()
        finally:
            async with asyncio.TaskGroup() as group:
                for worker in self.workers:
                    if worker.task:
                        worker.pause = True
                        worker.task.cancel()
                    else:
                        group.create_task(worker.child.stop())
            await asyncio.gather(
                *(worker.task for worker in self.workers if worker.task), return_exceptions=True
            )

    def overgrown(self, worker: Worker) -> bool:
        """The safety net: a process that holds far more than when it started (#366)."""
        if worker.start_bytes is None:
            return False
        held = resident_bytes(worker.child.process.pid)
        if held is None or held - worker.start_bytes <= self.memory_growth:
            return False
        LOGGER.warning(
            "work_worker_recycled",
            extra={"metrics": {"held_mb": held >> 20, "start_mb": worker.start_bytes >> 20}},
        )
        return True

    async def fill_slots(self) -> None:
        # Only a process without a job is ever ended here, never one in the middle of it.
        for worker in self.workers[:]:
            if worker.job is None and (
                worker.child.process.returncode is not None
                or (len(self.workers) > 1 and self.loop.time() - worker.idle_at >= WORKER_IDLE_S)
                or self.overgrown(worker)
            ):
                await self.drop_idle(worker)
        if not self.workers:
            await self.start_worker()
        slots = self.capacity.slots(self.pressure)
        running = [worker for worker in self.workers if worker.job is not None]
        for _ in range(len(running), slots):
            if not await self.journal.waiting() or self.pressure == "geschützt":
                return
            short_only = slots > 2 and sum(worker.long for worker in running) >= slots - 1
            record = await self.journal.claim(short_only=short_only)
            if not record:
                return
            job_id: UUID = record["id"]
            if self.pressure == "geschützt":
                await self.journal.requeue(job_id)
                return
            # A job called off since the check above has ended its process with it.
            available = next(
                (
                    item
                    for item in self.workers
                    if item.job is None and item.child.process.returncode is None
                ),
                None,
            )
            worker = available if available is not None else await self.start_worker()
            if self.pressure == "geschützt":
                await self.journal.requeue(job_id)
                return
            metadata = json.loads(record["metadata"])
            worker.job = job_id
            worker.long = metadata["long"]
            worker.pause = False
            worker.task = asyncio.create_task(self.execute(worker, job_id, metadata))
            running.append(worker)

    async def status(self, request: web.Request) -> web.Response:
        return web.json_response(
            {
                "jobs": await self.journal.list(request.headers["X-Work-Owner"]),
                "workers": len(self.workers),
                "cpus": self.capacity.cpus,
                "needed": self.capacity.needed,
                "maximum": self.capacity.maximum,
            }
        )

    async def pressure_update(self, request: web.Request) -> web.Response:
        state = (await request.json())["state"]
        if state not in {"normal", "angespannt", "geschützt"}:
            raise web.HTTPBadRequest()
        self.set_pressure(state)
        return web.Response(status=204)

    async def admit(self, request: web.Request) -> web.Response:
        try:
            metadata = json.loads(request.headers["X-Work-Request"])
            method, path = metadata["method"], metadata["path"]
            if not work_route(method, path):
                raise web.HTTPNotFound()
            job_id = UUID(request.headers["X-Work-Id"])
            limit = (
                TITLE_BODY if path in {"title-import/preview", "title-import/stage"} else MAX_BODY
            )

            async def chunks() -> AsyncIterator[bytes]:
                size = 0
                async for piece in request.content.iter_chunked(ARTIFACT_CHUNK):
                    size += len(piece)
                    if size > limit:
                        raise web.HTTPRequestEntityTooLarge(max_size=limit, actual_size=size)
                    yield piece

            metadata["long"] = is_long(method, path)
            job = await self.journal.admit(
                job_id, request.headers["X-Work-Owner"], path, metadata, chunks()
            )
        except JobConflict:
            return web.json_response({"error": "job_identity_conflict"}, status=409)
        except KeyError, ValueError:
            raise web.HTTPBadRequest() from None
        self.wake.set()
        return web.json_response(job, status=202)

    async def job(self, request: web.Request) -> web.StreamResponse:
        try:
            job_id = UUID(request.match_info["id"])
        except ValueError:
            raise web.HTTPNotFound() from None
        owner = request.headers["X-Work-Owner"]
        job = await self.journal.get(job_id, owner)
        if not job:
            raise web.HTTPNotFound()
        if request.method == "DELETE":
            if job["phase"] == "failed" and await self.journal.dismiss_failure(job_id, owner):
                return web.Response(status=204)
            if not await self.journal.cancel(job_id, owner):
                raise web.HTTPConflict()
            for worker in self.workers:
                if worker.job == job_id and worker.task and not worker.task.cancelling():
                    worker.task.cancel()
            self.wake.set()
            return web.Response(status=204)
        if request.path.endswith("/result"):
            if job["phase"] in {"waiting", "running"}:
                return web.json_response(job, status=202)
            if job["status"] is None:
                return web.json_response(
                    {
                        "error": job["error"] or "work_cancelled",
                        **(
                            {"failure_reason": job["failure_reason"]}
                            if "failure_reason" in job
                            else {}
                        ),
                    },
                    # A process that ended early is a fault here, not a conflict with
                    # somebody else's change.
                    status=500 if job["error"] == "work_worker_failed" else 409,
                )
            response = web.StreamResponse(
                status=job["status"], headers={"Content-Type": "application/json"}
            )
            await response.prepare(request)
            async for piece in self.journal.artifact(job_id, "result"):
                await response.write(piece)
            return response
        return web.json_response(job)

    async def cancel_plan(self, request: web.Request) -> web.Response:
        body = await request.json()
        await self.journal.cancel_plan(body["kind"], body["key"], checksum(body["actor"]))
        return web.Response(status=204)

    async def claim_commit(self, request: web.Request) -> web.StreamResponse:
        row = await self.journal.claim_commit(
            activation_only=request.query.get("activation") == "1"
        )
        if row is None:
            return web.Response(status=204)
        response = web.StreamResponse(
            headers={
                "Content-Type": "application/json",
                "X-Work-Id": str(row["id"]),
                "X-Work-Operation": row["prepared_operation"],
            }
        )
        await response.prepare(request)
        async for part in self.journal.artifact(row["id"], "plan"):
            await response.write(part)
        return response

    async def commit_receipt(self, request: web.Request) -> web.Response:
        job_id = UUID(request.match_info["id"])
        status = int(request.headers["X-Work-Status"])
        replacement = await request.read()
        error = self.failure_code(replacement) if status >= 400 and replacement else None
        await self.journal.seal_receipt(job_id, status, replacement or None, error)
        return web.Response(status=204)

    def app(self) -> web.Application:
        app = web.Application(client_max_size=TITLE_BODY)
        app.add_routes(
            [
                web.get("/jobs", self.status),
                web.post("/jobs", self.admit),
                web.get("/jobs/{id}", self.job),
                web.get("/jobs/{id}/result", self.job),
                web.delete("/jobs/{id}", self.job),
                web.put("/pressure", self.pressure_update),
                web.delete("/plans", self.cancel_plan),
                web.post("/commits/claim", self.claim_commit),
                web.post("/commits/{id}", self.commit_receipt),
            ]
        )
        return app


async def run(configuration: dict[str, Any], socket: Path) -> None:
    settings = OperationsSettings.model_validate(configuration["operations"])
    capacity = WorkCapacity.detect(settings.work_max_workers)
    database = Connection.model_validate(configuration["connection"])
    remember_address(database.host, database.port, configuration.get("database_address"))
    connection = await connect_database(
        database.dsn(),
        ssl=database.tls(),
        timeout=settings.database_connect_timeout_s,
        command_timeout=settings.database_command_timeout_s,
        server_settings={"application_name": "wuschel_work_coordinator"},
    )
    try:
        journal = WorkJournal(connection)
        await journal.recover()
        coordinator = Coordinator(journal, configuration, capacity, socket.parent)
        await coordinator.start_worker()
        runner = web.AppRunner(coordinator.app(), access_log=None)
        await runner.setup()
        try:
            socket.unlink(missing_ok=True)
            await web.UnixSite(runner, str(socket)).start()
            write_frame(sys.stdout.buffer, b"ready")
            await coordinator.schedule()
        finally:
            await runner.cleanup()
    finally:
        await connection.close()


class FailureLog(logging.Handler):
    """Forward only the coordinator's value-free warnings over its private pipe."""

    def emit(self, record: logging.LogRecord) -> None:
        if record.msg in FORWARDED:
            fields = {key: record.__dict__[key] for key in FORWARDED[record.msg]}
            write_frame(sys.stdout.buffer, canonical({"event": record.msg, **fields}).encode())


def main() -> None:
    LOGGER.addHandler(FailureLog())
    LOGGER.propagate = False
    exit_with_parent(int(sys.argv[1]))
    if os.name == "posix":
        os.umask(0o077)
    configuration = json.loads(read_frame(sys.stdin.buffer))
    asyncio.run(run(configuration, Path(sys.argv[2])))


if __name__ == "__main__":
    main()
