"""Guard process behind one local socket. One request per connection, one order at a time.

Runs under its own unprivileged identity next to the application. If it stops, the
application sees a closed socket and locks Python; nothing else depends on it.
"""

import argparse
import json
import os
import select
import socket
import struct
import time
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

from . import INTERFACE, wire
from .probes import Report, establish
from .supervisor import BUDGETS, Outcome, Supervisor

REQUEST_LIMIT = wire.ORDER_LIMIT
# The lock itself did not come up as proven: its surroundings changed.
_DOUBT = {"base_group", "group_not_confirmed", "limits_not_confirmed", "lock_not_confirmed"}
_RUN_FIELDS = {"op", "source", "call", "modules", "budget", "entry", "wall"}


def _peer_user(connection: socket.socket) -> int:
    raw = connection.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12)
    user: int = struct.unpack("3i", raw)[1]
    return user


def _hung_up(connection: socket.socket) -> bool:
    poller = select.poll()
    poller.register(connection, select.POLLRDHUP)
    return bool(poller.poll(0))


class Guard:
    def __init__(
        self,
        inventory: Callable[[], Mapping[str, Any]],
        libraries: str | None,
        client: int | None = None,
        *,
        without: frozenset[str] = frozenset(),
    ) -> None:
        self.inventory, self.libraries, self.client = inventory, libraries, client
        self.without = without
        self.report = Report("locked", "not_checked", {})
        self.supervisor: Supervisor | None = None
        self.jobs = 0
        self.check_seconds = 0.0

    def verify(self) -> None:
        """Close acceptance first, then prove the level again under the same limits."""
        begun = time.monotonic()
        self._lock("checking")
        self.report, self.supervisor = establish(
            self.inventory(), self.libraries, without=self.without
        )
        self.check_seconds = time.monotonic() - begun

    def _lock(self, reason: str) -> None:
        if self.supervisor:
            try:
                self.supervisor.close()
            except OSError:
                pass  # The next check decides whether anything can still run here.
        self.supervisor = None
        self.report = Report("locked", reason, self.report.profile, self.report.probes)

    def status(self) -> dict[str, Any]:
        return {
            "interface": INTERFACE,
            **self.report.public(),
            "separate_identity": self.client is not None and self.client != os.getuid(),
            "jobs": self.jobs,
            "check_seconds": round(self.check_seconds, 3),
        }

    def run(self, request: dict[str, Any], cancelled: Callable[[], bool]) -> dict[str, Any]:
        supervisor = self.supervisor
        if supervisor is None:
            return {"failure": "isolation_unavailable"}
        budget = BUDGETS.get(request.get("budget", "small"))
        modules = request.get("modules", [])
        wall = request.get("wall", 60)
        if (
            set(request) - _RUN_FIELDS
            or budget is None
            or not isinstance(request.get("source"), str)
            or not isinstance(request.get("call"), dict)
            or not isinstance(request.get("entry", "evaluate"), str)
            or not isinstance(modules, list)
            or not all(isinstance(name, str) for name in modules)
            or type(wall) not in (int, float)
            or not wall > 0
        ):
            return {"failure": "invalid_request"}
        outcome: Outcome = supervisor.run(
            request["source"],
            request["call"],
            modules=modules,
            budget=budget,
            entry=request.get("entry", "evaluate"),
            deadline=time.monotonic() + wall,
            cancelled=cancelled,
        )
        self.jobs += 1
        if supervisor.unclean:
            self._lock("cleanup_not_confirmed")
        elif outcome.failure in _DOUBT:
            self.verify()
        answer: dict[str, Any] = {"metrics": outcome.metrics}
        if outcome.failure:
            return {**answer, "failure": outcome.failure, "detail": outcome.detail}
        return {**answer, "result": outcome.result}

    def handle(self, connection: socket.socket) -> None:
        user = _peer_user(connection)
        if user not in {self.client, os.getuid()}:
            return
        connection.settimeout(2.0)
        try:
            with connection.makefile("rb") as stream:
                length = wire.size(stream.read(4), REQUEST_LIMIT)
                request = wire.decode(stream.read(length))
            match request.get("op"):
                case "status":
                    answer = self.status()
                case "verify":
                    self.verify()
                    answer = self.status()
                case "run":
                    answer = self.run(request, lambda: _hung_up(connection))
                case _:
                    answer = {"failure": "invalid_request"}
            connection.sendall(wire.encode(answer, wire.REPLY_LIMIT + 65536))
        except OSError, wire.WireError, struct.error:
            return  # A broken client never reaches the next request.

    def serve(self, path: str) -> None:
        target = Path(path)
        target.unlink(missing_ok=True)
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
            listener.bind(path)
            # Reaching the socket is harmless; the kernel names the caller above.
            target.chmod(0o666)
            listener.listen(8)
            self.verify()
            line = {"python_worker": self.report.level, "reason": self.report.reason}
            print(json.dumps(line), flush=True)
            while True:
                connection, _ = listener.accept()
                with connection:
                    self.handle(connection)


def lower_priority() -> None:
    """Home Assistant wins every contest for processor time and memory."""
    try:
        os.nice(10)
        Path("/proc/self/oom_score_adj").write_text("800")
    except OSError:
        pass


def main() -> None:
    # The only link to the application: its passive self check from package 0.
    from core_contracts.isolation_probe import self_check

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--socket", required=True)
    parser.add_argument("--libraries")
    parser.add_argument("--client", type=int)
    arguments = parser.parse_args()
    libraries = arguments.libraries
    if libraries and not Path(libraries).is_dir():
        libraries = None
    lower_priority()
    Guard(self_check, libraries, arguments.client).serve(arguments.socket)


if __name__ == "__main__":
    main()
