"""Runs one calculation at a time and stays outside every working group it bounds."""

import json
import os
import select
import selectors
import signal
import socket
import subprocess
import sys
import sysconfig
import time
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import wire
from .cgroup import Delegation, Group

MIB = 1024 * 1024
PAGE = os.sysconf("SC_PAGE_SIZE") if hasattr(os, "sysconf") else 4096
TICK = 0.02
BASE_MEMORY = 768 * MIB  # address space ceiling of a warm base while it imports
TOTAL_MEMORY = 1024 * MIB
BASE_START = 30.0
BASE_JOBS = 500
BASE_GROWTH = 16 * MIB
WARM_BASES = 2
# Reported by the child itself; every other failure also replaces the base.
ORDERLY = {"raised", "invalid_source", "invalid_result", "import_not_allowed"}
HEADROOM = 8 * MIB  # rlimit above the watched value, so the measured limit normally wins


@dataclass(frozen=True)
class Budget:
    cpu: int
    wall: float
    memory: int
    output: int = wire.REPLY_LIMIT


# Measured per library profile in docs/architecture/python-worker.md. The caller picks a
# class by name; neither a tool nor a request can raise a value.
BUDGETS = {
    "small": Budget(cpu=1, wall=3.0, memory=128 * MIB),
    "large": Budget(cpu=8, wall=10.0, memory=512 * MIB),
}


@dataclass(frozen=True)
class Mechanisms:
    landlock: int  # negotiated ABI, 0 when unusable
    seccomp: bool
    delegation: Delegation | None = None


@dataclass
class Outcome:
    result: dict[str, Any] | None = None
    failure: str | None = None
    detail: dict[str, Any] = field(default_factory=dict)
    metrics: dict[str, Any] = field(default_factory=dict)
    clean: bool = True


class Failure(Exception):
    def __init__(self, code: str, **detail: Any) -> None:
        super().__init__(code)
        self.code, self.detail = code, detail


def _status(pid: int) -> dict[str, str]:
    lines = Path(f"/proc/{pid}/status").read_text().splitlines()
    return {key: value.strip() for key, _, value in (line.partition(":") for line in lines)}


def _limits(pid: int) -> dict[str, str]:
    lines = Path(f"/proc/{pid}/limits").read_text().splitlines()[1:]
    return {line[:26].strip(): line[26:47].strip() for line in lines}


def memory(pid: int) -> dict[str, int]:
    values = _status(pid)
    wanted = {"rss": "VmRSS", "data": "VmData", "virtual": "VmSize"}
    return {name: int(values[key].split()[0]) * 1024 for name, key in wanted.items()}


def group_resident(group: int) -> int | None:
    """Resident memory of every process in the group, ``None`` when nothing is readable."""
    total, seen = 0, False
    for name in os.listdir("/proc"):
        if not name.isdigit():
            continue
        try:
            fields = Path(f"/proc/{name}/stat").read_bytes().rpartition(b")")[2].split()
            if int(fields[2]) == group:
                total += int(fields[21]) * PAGE
                seen = True
        except FileNotFoundError, ProcessLookupError, IndexError:
            continue
    return total if seen else None


def group_exists(group: int) -> bool:
    try:
        os.killpg(group, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def runtime_paths() -> list[str]:
    paths = {sysconfig.get_path("stdlib"), sysconfig.get_path("platstdlib")}
    return sorted(os.path.realpath(path) for path in paths if path)


# Shared objects a library may still pull in while the base warms up. No household data.
# ``/proc/self`` is the base itself; the stricter lock of the child takes it away again.
NATIVE_PATHS = (
    "/lib", "/lib64", "/usr/lib", "/usr/lib64", "/usr/local/lib", "/etc/ld.so.cache", "/proc/self",
)  # fmt: skip


class Base:
    """One warm, confined process for exactly one library profile."""

    def __init__(
        self, modules: tuple[str, ...], libraries: str | None, mechanisms: Mechanisms
    ) -> None:
        self.modules, self.mechanisms = modules, mechanisms
        stdlib = runtime_paths()
        self.readable = [*stdlib, *([libraries] if libraries else [])]
        self.ready = False
        self.jobs = 0
        self.used = 0.0
        self.warm: dict[str, int] = {}
        self.group: Group | None = None
        self.started = time.monotonic()
        self.start_seconds = 0.0
        ours, theirs = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        setup = {
            "landlock": mechanisms.landlock,
            "seccomp": mechanisms.seccomp,
            "paths": [*self.readable, *NATIVE_PATHS],
            "search": [
                *stdlib,
                *(os.path.join(path, "lib-dynload") for path in stdlib),
                *([libraries] if libraries else []),
            ],
            "modules": list(modules),
            "rlimits": {
                "RLIMIT_CORE": 0,
                "RLIMIT_FSIZE": 0,
                "RLIMIT_NOFILE": 128,
                "RLIMIT_DATA": BASE_MEMORY,
            },
        }
        try:
            self.process = subprocess.Popen(
                [
                    getattr(sys, "_base_executable", sys.executable),
                    *("-s", "-S", "-P", "-B"),
                    str(Path(__file__).with_name("base.py")),
                    str(theirs.fileno()),
                    json.dumps(setup),
                ],
                pass_fds=(theirs.fileno(),),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
                cwd="/",
                # Nothing of the surrounding environment, one computing thread each.
                env={
                    "PATH": "/nonexistent",
                    "HOME": "/nonexistent",
                    "LC_ALL": "C.UTF-8",
                    "PYTHONHASHSEED": "0",
                    "PYTHONUTF8": "1",
                    "TZ": "UTC",
                    # Time zones come from the pinned package, not from the host image.
                    "PYTHONTZPATH": "",
                    # Matplotlib refuses to load without a folder it might write to.
                    "MPLCONFIGDIR": "/tmp",
                    "OMP_NUM_THREADS": "1",
                    "OPENBLAS_NUM_THREADS": "1",
                    "MKL_NUM_THREADS": "1",
                    "PYTHON_JIT": "0",
                    "PROJ_NETWORK": "OFF",
                },
            )
        except BaseException:
            ours.close()
            raise
        finally:
            theirs.close()
        self.control = ours
        self.pid = self.process.pid
        try:
            if mechanisms.delegation:
                self.group = mechanisms.delegation.group("base", memory=BASE_MEMORY, pids=4)
                self.group.add(self.pid)
            ours.send(b"go")
        except OSError as error:
            self.close()
            raise Failure("base_group") from error

    def wait_ready(self, deadline: float) -> None:
        """A late base keeps warming up for the next order; only this order gives up."""
        while not self.ready:
            now = time.monotonic()
            if now - self.started > BASE_START:
                raise Failure("base_start_timeout")
            if now >= deadline:
                raise Failure("deadline", stage="cold_start")
            if (group_resident(self.pid) or 0) > BASE_MEMORY:
                raise Failure("base_memory")
            poller = select.poll()
            poller.register(self.control, select.POLLIN)
            if not poller.poll(TICK * 1000):
                continue
            answer = self.receive()
            if not answer.get("ready"):
                raise Failure("base_" + str(answer.get("failed", "exited")), **answer)
            if _status(self.pid)["Threads"] != "1":
                raise Failure("base_not_single_threaded")
            self.warm = memory(self.pid)
            self.start_seconds = time.monotonic() - self.started
            self.ready = True

    def receive(self) -> dict[str, Any]:
        data = self.control.recv(65536)
        return json.loads(data) if data else {}

    def worn(self) -> bool:
        return (
            self.jobs >= BASE_JOBS
            or self.process.poll() is not None
            or memory(self.pid)["rss"] > self.warm["rss"] + BASE_GROWTH
        )

    def close(self) -> bool:
        self.control.close()
        if self.process.poll() is None:
            os.killpg(self.pid, signal.SIGKILL)
        try:
            self.process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            return False
        return self.group.close() if self.group else True


class Supervisor:
    """The replaceable process layer: ``run`` in, ``Outcome`` out, no shared state."""

    def __init__(self, mechanisms: Mechanisms, libraries: str | None = None) -> None:
        self.mechanisms, self.libraries = mechanisms, libraries
        self.bases: dict[tuple[str, ...], Base] = {}
        self.unclean = False

    def close(self) -> None:
        for modules in list(self.bases):
            self.retire(modules)
        if self.mechanisms.delegation:
            self.mechanisms.delegation.close()

    def retire(self, modules: tuple[str, ...]) -> None:
        base = self.bases.pop(modules, None)
        if base and not base.close():
            self.unclean = True

    def base(self, modules: Iterable[str], deadline: float) -> Base:
        key = tuple(sorted(set(modules)))
        base = self.bases.get(key)
        if base and base.ready and base.worn():
            self.retire(key)
            base = None
        if base is None:
            # The least recently used profile leaves first.
            while len(self.bases) >= WARM_BASES:
                self.retire(min(self.bases, key=lambda name: self.bases[name].used))
            base = self.bases[key] = Base(key, self.libraries, self.mechanisms)
        base.used = time.monotonic()
        try:
            base.wait_ready(deadline)
        except Failure as failure:
            if failure.code != "deadline":
                self.retire(key)
            raise
        return base

    def run(
        self,
        source: str,
        call: Mapping[str, Any],
        *,
        modules: Iterable[str] = (),
        budget: Budget = BUDGETS["small"],
        entry: str = "evaluate",
        deadline: float | None = None,
        cancelled: Callable[[], bool] = lambda: False,
        trusted_modules: Iterable[str] = (),
        lift: frozenset[str] = frozenset(),
    ) -> Outcome:
        """``trusted_modules`` and ``lift`` exist for built-in counter probes only.

        Lifting one memory guard proves that the next one catches the same overrun. The
        socket protocol cannot reach either argument.
        """
        begun = time.monotonic()
        end = min(begun + budget.wall, deadline or float("inf"))
        if self.unclean:
            return Outcome(failure="unclean")
        try:
            base = self.base(modules, end)
        except Failure as failure:
            return Outcome(failure=failure.code, detail=failure.detail)
        roots = sorted({name.partition(".")[0] for name in (*base.modules, *trusted_modules)})
        order = {"source": source, "entry": entry, "call": dict(call), "modules": roots}
        try:
            payload = wire.encode(order, wire.ORDER_LIMIT)
        except wire.WireError, ValueError, TypeError:
            return Outcome(failure="order_too_large")
        run = _Run(self, base, budget, end, cancelled, lift)
        outcome = run.execute(payload)
        base.jobs += 1
        outcome.metrics["wall"] = time.monotonic() - begun
        if not outcome.clean:
            self.unclean = True
        if outcome.failure and outcome.failure not in ORDERLY:
            self.retire(base.modules)
        return outcome


class _Run:
    def __init__(
        self,
        supervisor: Supervisor,
        base: Base,
        budget: Budget,
        end: float,
        cancelled: Callable[[], bool],
        lift: frozenset[str],
    ) -> None:
        self.base, self.budget, self.end = base, budget, end
        self.cancelled, self.lift = cancelled, lift
        self.mechanisms = supervisor.mechanisms
        self.pid = 0
        self.group: Group | None = None
        self.exit: dict[str, Any] | None = None
        self.peak = 0
        self.received = bytearray()
        self.eof = False
        self.grouped = False  # the child once stood in its own, measurable group

    def _rlimits(self) -> dict[str, int]:
        room = max(self.budget.memory - self.base.warm["rss"], 0) + HEADROOM
        limits = {
            "RLIMIT_CPU": self.budget.cpu,
            "RLIMIT_NPROC": 0,
            "RLIMIT_FSIZE": 0,
            "RLIMIT_CORE": 0,
            "RLIMIT_NOFILE": 32,
        }
        if "data" not in self.lift:
            limits["RLIMIT_DATA"] = self.base.warm["data"] + room
            limits["RLIMIT_AS"] = self.base.warm["virtual"] + room
        return limits

    def execute(self, payload: bytes) -> Outcome:
        if self.base.warm["rss"] >= self.budget.memory:
            return Outcome(failure="profile_exceeds_budget")
        job_read, job_write = os.pipe2(os.O_CLOEXEC)
        reply_read, reply_write = os.pipe2(os.O_CLOEXEC)
        self.job, self.reply = job_write, reply_read
        outcome = Outcome()
        limits = self._rlimits()
        try:
            os.set_blocking(job_write, False)
            os.set_blocking(reply_read, False)
            setup = {
                "rlimits": limits,
                "landlock": self.mechanisms.landlock,
                "seccomp": self.mechanisms.seccomp,
                "paths": self.base.readable,
            }
            try:
                socket.send_fds(
                    self.base.control, [json.dumps(setup).encode()], [job_read, reply_write]
                )
            finally:
                os.close(job_read)
                os.close(reply_write)
            self._watch(lambda: self.pid != 0)
            if self.mechanisms.delegation:
                self.group = self.mechanisms.delegation.group(
                    "job", memory=self.budget.memory, pids=1
                )
                self.group.add(self.pid)
            self._write(wire.encode({"go": True}, 64))
            if self._frame(64) != {"armed": True}:
                raise Failure("not_armed")
            self._confirm(limits)
            self._write(payload)
            answer = self._frame(self.budget.output + 64)
            # The child must leave right after its single answer.
            self._watch(lambda: self.eof and self.exit is not None)
            if self.received:
                raise Failure("extra_bytes")
            if self.exit is None or self.exit["status"] != 0:
                raise Failure("crash")
            if "failure" in answer:
                code = str(answer.pop("failure"))
                raise Failure(code, **answer)
            outcome.result = answer["result"]
        except Failure as failure:
            outcome.failure, outcome.detail = failure.code, failure.detail
        except (OSError, wire.WireError, KeyError, ValueError) as error:
            outcome.failure, outcome.detail = "protocol", {"type": type(error).__name__}
        finally:
            outcome.clean = self._clean(outcome)
        return outcome

    def _confirm(self, limits: dict[str, int]) -> None:
        """Read the lock from outside; the child's own word is not evidence."""
        status = _status(self.pid)
        expected = {
            "NoNewPrivs": "1",
            "Threads": "1",
            **{name: "0" * 16 for name in ("CapInh", "CapPrm", "CapEff", "CapAmb")},
            **({"Seccomp": "2"} if self.mechanisms.seccomp else {}),
        }
        if any(status.get(name) != value for name, value in expected.items()):
            raise Failure("lock_not_confirmed")
        if "0" in status["Uid"].split() or "0" in status["Gid"].split():
            raise Failure("privileged_identity")
        if os.getpgid(self.pid) != self.pid:
            raise Failure("group_not_confirmed")
        if group_resident(self.pid) is None:
            raise Failure("memory_not_measured")
        names = {
            "RLIMIT_CPU": "Max cpu time",
            "RLIMIT_NPROC": "Max processes",
            "RLIMIT_FSIZE": "Max file size",
            "RLIMIT_CORE": "Max core file size",
            "RLIMIT_DATA": "Max data size",
            "RLIMIT_AS": "Max address space",
        }
        actual = _limits(self.pid)
        for name, label in names.items():
            if name in limits and actual[label] != str(limits[name]):
                raise Failure("limits_not_confirmed")

    def _frame(self, limit: int) -> dict[str, Any]:
        self._watch(lambda: len(self.received) >= 4)
        try:
            length = wire.size(bytes(self.received[:4]), limit)
        except wire.WireError:
            raise Failure("output") from None
        self._watch(lambda: len(self.received) >= 4 + length)
        body = bytes(self.received[4 : 4 + length])
        del self.received[: 4 + length]
        return wire.decode(body)

    def _write(self, data: bytes) -> None:
        rest = memoryview(data)

        def push() -> bool:
            nonlocal rest
            try:
                rest = rest[os.write(self.job, rest) :]
            except BlockingIOError:
                pass
            except BrokenPipeError:
                self._ended()
            return not rest

        self._watch(push, writing=True)

    def _watch(self, done: Callable[[], bool], *, writing: bool = False) -> None:
        with selectors.DefaultSelector() as selector:
            selector.register(self.base.control, selectors.EVENT_READ, "control")
            if not self.eof:
                selector.register(self.reply, selectors.EVENT_READ, "reply")
            if writing:
                selector.register(self.job, selectors.EVENT_WRITE, "job")
            while not done():
                if time.monotonic() >= self.end:
                    raise Failure("deadline")
                if self.cancelled():
                    raise Failure("cancelled")
                self._measure()
                for key, _ in selector.select(TICK):
                    if key.data == "control":
                        self._control()
                    elif key.data == "reply":
                        self._read()
                        if self.eof:
                            selector.unregister(self.reply)
                if self.eof and self.exit is not None and not done():
                    self._ended()

    def _control(self) -> None:
        message = self.base.receive()
        if "pid" in message:
            self.pid = int(message["pid"])
        elif "status" in message:
            self.exit = message
        else:
            raise Failure("base_exited")

    def _read(self) -> None:
        try:
            part = os.read(self.reply, 65536)
        except BlockingIOError:
            return
        self.received += part
        self.eof = not part
        if len(self.received) > self.budget.output + 1024:
            raise Failure("output")

    def _measure(self) -> None:
        if not self.pid or self.exit is not None:
            return
        resident = group_resident(self.pid)
        if resident is None:
            # Either the child has just ended or it cannot be measured. The latter is never
            # treated as free reserve.
            if self.grouped:
                self._drain_exit()
            return
        self.grouped = True
        self.peak = max(self.peak, resident)
        if resident > self.budget.memory and "rss" not in self.lift:
            raise Failure("memory", by="resident")

    def _drain_exit(self) -> None:
        poller = select.poll()
        poller.register(self.base.control, select.POLLIN)
        if not poller.poll(200):
            raise Failure("memory_not_measured")
        self._control()

    def _ended(self) -> None:
        """The child left without its answer. Name the limit that stopped it."""
        if self.exit is None:
            self._drain_exit()
        assert self.exit is not None
        if self.group and self.group.out_of_memory:
            raise Failure("memory", by="cgroup")
        if self.exit["status"] in (-signal.SIGKILL, -signal.SIGXCPU) and self.exit["cpu"] >= (
            self.budget.cpu * 0.95
        ):
            raise Failure("cpu")
        raise Failure("crash")

    def _clean(self, outcome: Outcome) -> bool:
        """Stop the whole group and prove that nothing of it is left."""
        os.close(self.job)
        os.close(self.reply)
        clean = True
        try:
            if self.pid:
                if self.exit is None:
                    for stop in (os.killpg, os.kill):  # kill: the child before its setsid
                        try:
                            stop(self.pid, signal.SIGKILL)
                        except ProcessLookupError:
                            pass
                    self._reap()
                clean = self.exit is not None and not group_exists(self.pid)
                if self.exit is not None:
                    outcome.metrics.update(cpu=self.exit["cpu"], peak=self.exit["peak"])
                outcome.metrics["watched_peak"] = self.peak
                outcome.metrics["base_rss"] = self.base.warm["rss"]
            if self.group:
                outcome.metrics.update(self.group.usage())
                clean = self.group.close() and clean
        except OSError, Failure, ValueError:
            clean = False
        if not clean:
            outcome.result = None
            outcome.failure = outcome.failure or "unclean"
        return clean

    def _reap(self) -> None:
        deadline = time.monotonic() + 2.0
        poller = select.poll()
        poller.register(self.base.control, select.POLLIN)
        while self.exit is None and time.monotonic() < deadline:
            if poller.poll(50):
                self._control()
