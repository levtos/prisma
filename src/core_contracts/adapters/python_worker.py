"""Client of the separate Python guard. This process starts, watches and kills nothing.

A missing, hung or crashed guard ends as a refused calculation. Contracts without
Python never pass through here.
"""

import asyncio
import json
import os
import struct
from dataclasses import dataclass
from datetime import datetime, timedelta
from importlib.resources import files
from typing import Any

from .. import slots
from ..clock import Clock, SystemClock
from ..rules.python_tool import PythonTool, check_reply

SOCKET = "/run/prisma-worker/guard.sock"
CALL_LIMIT = 2 * 1024 * 1024
ANSWER_LIMIT = 256 * 1024 + 65536 + 1024
WAITING = 8
WALL = {"small": 3.0, "large": 10.0}
STATUS_TIMEOUT = 0.5
# Class names and codes the guard may report; anything else is treated as a defect.
FAILURES = frozenset(
    {
        "cpu", "crash", "deadline", "import_not_allowed", "invalid_result", "invalid_source",
        "isolation_unavailable", "memory", "output", "protocol", "raised", "unclean",
    }
)  # fmt: skip


class WorkerFailure(Exception):
    """Only this calculation is unknown. ``reason`` is the contract's error code."""

    def __init__(self, code: str, detail: dict[str, Any] | None = None) -> None:
        super().__init__(code)
        self.code = code
        self.detail = detail or {}
        self.reason = (
            "isolation_unavailable" if code == "isolation_unavailable" else "evaluation_error"
        )


def _locked(reason: str) -> dict[str, Any]:
    return {"level": "locked", "reason": reason, "profile": {}, "probes": {}, "attempts": []}


@dataclass
class _Series:
    code: str
    since: datetime
    count: int = 0
    pause: float = 0.0
    until: datetime | None = None


class Pauses:
    """Three equal failures of one use within five minutes pause it, then one trial."""

    WINDOW, FIRST, LONGEST, COUNT = 300.0, 60.0, 1800.0, 3

    def __init__(self) -> None:
        self.series: dict[str, _Series] = {}

    def remaining(self, use: str, now: datetime) -> float:
        entry = self.series.get(use)
        if entry is None or entry.until is None:
            return 0.0
        return max((entry.until - now).total_seconds(), 0.0)

    def failed(self, use: str, code: str, now: datetime) -> None:
        entry = self.series.get(use)
        if entry is None or (
            entry.until is None
            and (entry.code != code or (now - entry.since).total_seconds() > self.WINDOW)
        ):
            entry = self.series[use] = _Series(code, now)
        entry.count += 1
        if entry.until is not None or entry.count >= self.COUNT:
            entry.pause = min(entry.pause * 2 or self.FIRST, self.LONGEST)
            entry.until = now + timedelta(seconds=entry.pause)

    def succeeded(self, use: str) -> None:
        self.series.pop(use, None)

    def snapshot(self) -> dict[str, Any]:
        return {
            use: {
                "code": entry.code,
                "since": entry.since.isoformat(),
                "count": entry.count,
                "pause": entry.pause,
                "until": entry.until.isoformat() if entry.until else None,
            }
            for use, entry in self.series.items()
        }

    def restore(self, data: dict[str, Any]) -> None:
        self.series = {
            use: _Series(
                entry["code"],
                datetime.fromisoformat(entry["since"]),
                entry["count"],
                entry["pause"],
                datetime.fromisoformat(entry["until"]) if entry["until"] else None,
            )
            for use, entry in data.items()
        }


def catalogue() -> dict[str, Any]:
    text = files("prisma_worker").joinpath("libraries.json").read_text(encoding="utf-8")
    data: dict[str, Any] = json.loads(text)
    return data


def modules_for(tool: PythonTool, libraries: dict[str, Any]) -> list[str]:
    """Check the declared needs against the shipped list before anything runs."""
    modules: list[str] = []
    for name, major in tool.libraries.items():
        entry = libraries.get(name)
        if entry is None or entry["decision"] != "admitted":
            raise ValueError("library_not_available")
        if int(entry["version"].split(".")[0]) != major:
            raise ValueError("library_version_changed")
        if tool.header.cost not in entry["classes"]:
            raise ValueError("library_needs_large_class")
        modules += entry["modules"]
    return sorted(set(modules))


class PythonWorker:
    def __init__(self, clock: Clock | None = None, path: str | None = None) -> None:
        self.clock = clock or SystemClock()
        self.path = path or os.environ.get("PRISMA_PYTHON_SOCKET", SOCKET)
        self.active = asyncio.Lock()
        self.waiting = 0
        self.last = _locked("not_running")
        self.libraries: dict[str, Any] | None = None

    async def _request(self, body: dict[str, Any], timeout: float) -> dict[str, Any]:
        """One connection per request. Leaving early closes it, which stops the group."""
        connect = getattr(asyncio, "open_unix_connection", None)
        if connect is None:
            raise WorkerFailure("isolation_unavailable")
        data = json.dumps(body, ensure_ascii=False, allow_nan=False).encode()
        writer = None
        try:
            async with asyncio.timeout(timeout):
                reader, writer = await connect(self.path)
                writer.write(struct.pack("!I", len(data)) + data)
                await writer.drain()
                size = struct.unpack("!I", await reader.readexactly(4))[0]
                if size > ANSWER_LIMIT:
                    raise WorkerFailure("protocol")
                answer = json.loads(await reader.readexactly(size))
        except TimeoutError:
            raise WorkerFailure("deadline") from None
        except OSError, asyncio.IncompleteReadError:
            raise WorkerFailure("isolation_unavailable") from None
        except ValueError, RecursionError:
            raise WorkerFailure("protocol") from None
        finally:
            if writer is not None:
                writer.close()
        if not isinstance(answer, dict):
            raise WorkerFailure("protocol")
        return answer

    async def status(self) -> dict[str, Any]:
        """Never waits for a calculation: a busy guard keeps its last proven level."""
        if self.active.locked():
            return {**self.last, "busy": True}
        try:
            self.last = await self._request({"op": "status"}, STATUS_TIMEOUT)
        except WorkerFailure as failure:
            # Listening but silent: the guard is still running its counter probes.
            self.last = _locked("checking" if failure.code == "deadline" else "not_running")
        return {**self.last, "busy": False}

    async def verify(self) -> dict[str, Any]:
        async with self.active:
            self.last = _locked("checking")
            try:
                self.last = await self._request({"op": "verify"}, 60.0)
            except WorkerFailure:
                self.last = _locked("not_running")
        return self.last

    async def calculate(self, tool: PythonTool, call: dict[str, Any], now: datetime) -> Any:
        """One calculation within the class limit, counted from the moment of queueing."""
        begun = self.clock.monotonic()
        wall = WALL[tool.header.cost]
        if self.libraries is None:
            self.libraries = (await asyncio.to_thread(catalogue))["libraries"]
        modules = modules_for(tool, self.libraries)
        if len(json.dumps(call, ensure_ascii=False, allow_nan=False).encode()) > CALL_LIMIT:
            raise WorkerFailure("protocol")
        if self.waiting >= WAITING:
            raise WorkerFailure("deadline", {"stage": "queue_full"})
        self.waiting += 1
        try:
            async with asyncio.timeout(wall):
                await self.active.acquire()
        except TimeoutError:
            raise WorkerFailure("deadline", {"stage": "queue"}) from None
        finally:
            self.waiting -= 1
        try:
            left = wall - (self.clock.monotonic() - begun)
            if left <= 0:
                raise WorkerFailure("deadline", {"stage": "queue"})
            answer = await self._request(
                {
                    "op": "run",
                    "source": tool.source,
                    "call": call,
                    "modules": modules,
                    "budget": tool.header.cost,
                    "entry": tool.header.compute.entry,
                    "wall": left,
                },
                # The guard stops first and still has to prove that the group is gone.
                left + 3.0,
            )
        finally:
            self.active.release()
        if "failure" in answer:
            code = answer["failure"]
            raise WorkerFailure(code if code in FAILURES else "protocol", answer.get("detail"))
        try:
            return check_reply(tool, answer.get("result"), now)
        except (ValueError, TypeError, OverflowError) as error:
            raise WorkerFailure("invalid_result", {"type": str(error)[:64]}) from None


slots.EXECUTORS["python"] = PythonWorker()
