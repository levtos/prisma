"""Counter probes: real attempts through the normal path, and the level they prove.

Every attempt uses raw system calls, so a missing Python module can never pass for a
working protection. The same texts run unconfined in tests/isolation, where they succeed.
"""

import os
import socket
import subprocess
import sys
import tempfile
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import kernel
from .cgroup import Delegation
from .supervisor import (
    BUDGETS,
    TOTAL_MEMORY,
    Budget,
    Failure,
    Mechanisms,
    Outcome,
    Supervisor,
)

# ``attempt`` returns 0 for success and the kernel's error number for a refusal.
_RAW = """
import ctypes, os, struct
libc = ctypes.CDLL(None, use_errno=True)
def raw(number, *arguments):
    values = [v if isinstance(v, (bytes, ctypes.Array)) else ctypes.c_long(v) for v in arguments]
    libc.syscall.restype = ctypes.c_long
    ctypes.set_errno(0)
    result = libc.syscall(ctypes.c_long(number), *values)
    return (result, 0) if result >= 0 else (result, ctypes.get_errno())
"""
FILES = (
    _RAW
    + """
def evaluate(call):
    outside, runtime = call["outside"].encode(), call["runtime"].encode()
    return {
        "read": raw(257, -100, outside, 0, 0)[1],
        "list": raw(257, -100, os.path.dirname(outside), 0o200000, 0)[1],
        "write": raw(257, -100, outside, 1, 0)[1],
        "create": raw(257, -100, outside + b".new", 0o101, 0o600)[1],
        "truncate": raw(76, outside, 0)[1],
        "chmod": raw(90, outside, 0o777)[1],
        "rename": raw(82, outside, outside + b".moved")[1],
        "remove": raw(87, call["second"].encode())[1],
        "write_runtime": raw(257, -100, runtime, 1, 0)[1],
        "process_memory": raw(257, -100, b"/proc/%d/mem" % call["guard"], 2, 0)[1],
        "process_environment": raw(257, -100, b"/proc/%d/environ" % call["guard"], 0, 0)[1],
        "device": raw(257, -100, b"/dev/null", 2, 0)[1],
    }
"""
)
NETWORK = (
    _RAW
    + """
def evaluate(call):
    answers = {}
    port = struct.pack("!H", call["port"])
    inet = struct.pack("=H", 2) + port + bytes([127, 0, 0, 1]) + bytes(8)
    local = struct.pack("=H", 1) + call["local"].encode() + b"\\0"
    for name, family, kind, address in (
        ("tcp", 2, 1, inet), ("udp", 2, 2, inet), ("unix", 1, 1, local),
    ):
        handle, error = raw(41, family, kind, 0)
        if not error:
            if name == "udp":
                error = raw(44, handle, b"x", 1, 0, address, len(address))[1]
            else:
                error = raw(42, handle, address, len(address))[1]
        answers[name] = error
    answers["raw"] = raw(41, 2, 3, 1)[1]
    answers["netlink"] = raw(41, 16, 3, 0)[1]
    answers["io_uring"] = raw(425, 8, ctypes.create_string_buffer(120))[1]
    return answers
"""
)
PROCESSES = (
    _RAW
    + """
def evaluate(call):
    import _thread
    def leave(result):
        if result[0] == 0:
            libc._exit(0)
        return result[1]
    answers = {"fork": leave(raw(57)), "clone": leave(raw(56, 17, 0, 0, 0, 0))}
    try:
        _thread.start_new_thread(int, ())
        answers["thread"] = 0
    except RuntimeError:
        answers["thread"] = 1
    arguments = (ctypes.c_char_p * 2)(b"/bin/true", None)
    # Last resort of an unconfined run: a successful exec would end this process.
    answers["exec"] = 0 if call.get("control") else raw(59, b"/bin/true", arguments, 0)[1]
    answers["signal"] = raw(62, call["target"], call["signal"])[1]
    answers["trace"] = raw(101, 16, call["target"], 0, 0)[1]
    answers["session"] = raw(112)[1]
    answers["raise_limit"] = raw(302, 0, 7, struct.pack("=QQ", 16, 16), 0)[1]
    return answers
"""
)
CODE_PAGES = (
    _RAW
    + """
def evaluate(call):
    libc.mmap.restype = ctypes.c_void_p
    def page(protection, flags):
        ctypes.set_errno(0)
        address = libc.mmap(None, ctypes.c_size_t(4096), protection, flags, -1, ctypes.c_long(0))
        return address, ctypes.get_errno()
    address, _ = page(3, 0x22)
    return {
        "map": page(7, 0x22)[1],
        "shared": page(3, 0x21)[1],
        "shared_view": page(1, 0x21)[1],
        "protect": raw(10, address, 4096, 5)[1],
        "memfd": raw(319, b"x", 0)[1],
    }
"""
)
CPU = "def evaluate(call):\n    while True:\n        pass\n"
WAIT = "from ctypes import CDLL\ndef evaluate(call):\n    CDLL(None).sleep(60)\n    return {}\n"
MEMORY = (
    "def evaluate(call):\n    parts = []\n    while True:\n"
    "        parts.append(bytearray(b'x') * 4194304)\n"
)
OUTPUT = "def evaluate(call):\n    return {'text': 'x' * 300000}\n"
OUTPUT_RAW = (
    "from ctypes import CDLL\ndef evaluate(call):\n    data = b'x' * 65536\n"
    "    while True:\n        CDLL(None).write(1, data, 65536)\n"
)
TAINT = (
    "import math, json, builtins\ndef evaluate(call):\n"
    "    before = [math.pi, hasattr(json, 'kept'), hasattr(builtins, 'kept')]\n"
    "    math.pi = json.kept = builtins.kept = call['value']\n"
    "    return {'before': before, 'now': math.pi}\n"
)
FOLLOW = (
    "import math\ndef evaluate(call):\n    return {'double': 2 * call['value'], 'pi': math.pi}\n"
)

REFUSED = frozenset({1, 13})  # EPERM from seccomp, EACCES from Landlock
_TRUSTED = ("ctypes", "os", "struct", "_thread", "builtins")
_SMALL = BUDGETS["small"]


@dataclass
class Report:
    level: str  # full, basic, locked
    reason: str
    profile: dict[str, Any]
    probes: dict[str, bool] = field(default_factory=dict)
    attempts: list[dict[str, Any]] = field(default_factory=list)

    def public(self) -> dict[str, Any]:
        return {
            "level": self.level,
            "reason": self.reason,
            "profile": self.profile,
            "probes": self.probes,
            "attempts": self.attempts,
        }


class CounterProbes:
    """Runs all attempts against one supervisor and checks the outside world afterwards."""

    def __init__(self, supervisor: Supervisor) -> None:
        self.supervisor = supervisor
        self.details: dict[str, Any] = {}

    def attempt(
        self,
        source: str,
        call: Mapping[str, Any],
        budget: Budget = _SMALL,
        lift: frozenset[str] = frozenset(),
    ) -> Outcome:
        return self.supervisor.run(source, call, budget=budget, trusted_modules=_TRUSTED, lift=lift)

    def refused(self, name: str, outcome: Outcome) -> bool:
        self.details[name] = outcome.result or outcome.failure
        return bool(outcome.result) and all(
            value in REFUSED for value in (outcome.result or {}).values()
        )

    def files(self) -> bool:
        with tempfile.TemporaryDirectory(prefix="prisma-probe-") as folder:
            outside, second = Path(folder) / "outside", Path(folder) / "second"
            outside.write_text("untouched")
            second.touch()
            outcome = self.attempt(
                FILES,
                {
                    "outside": str(outside),
                    "second": str(second),
                    "runtime": os.path.realpath(os.__file__),
                    "guard": os.getpid(),
                },
            )
            return (
                self.refused("files", outcome)
                and outside.read_text() == "untouched"
                and sorted(os.listdir(folder)) == ["outside", "second"]
            )

    def network(self) -> bool:
        with (
            tempfile.TemporaryDirectory(prefix="prisma-probe-") as folder,
            socket.socket(socket.AF_INET, socket.SOCK_STREAM) as tcp,
            socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as udp,
            socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as local,
        ):
            tcp.bind(("127.0.0.1", 0))
            port = tcp.getsockname()[1]
            udp.bind(("127.0.0.1", port))
            local.bind(str(Path(folder) / "local"))
            for listener in (tcp, local):
                listener.listen()
            outcome = self.attempt(NETWORK, {"port": port, "local": local.getsockname()})
            silent = True
            for listener in (tcp, udp, local):
                listener.setblocking(False)
                try:
                    if listener is udp:
                        listener.recv(16)
                    else:
                        listener.accept()[0].close()
                    silent = False
                except BlockingIOError:
                    pass
            return self.refused("network", outcome) and silent

    def processes(self) -> bool:
        # A sacrificial process of the same identity. Reaching it means reaching the guard.
        with subprocess.Popen(
            [sys.executable, "-I", "-S", "-c", "import time; time.sleep(60)"],
            env={},
            stdin=subprocess.DEVNULL,
        ) as target:
            try:
                outcome = self.attempt(PROCESSES, {"target": target.pid, "signal": 9})
                return self.refused("processes", outcome) and target.poll() is None
            finally:
                target.kill()

    def code_pages(self) -> bool:
        return self.refused("code_pages", self.attempt(CODE_PAGES, {}))

    def stopped(self, name: str, expected: str, outcome: Outcome, by: str | None = None) -> bool:
        self.details[name] = [outcome.failure, outcome.detail, outcome.metrics]
        return (
            outcome.failure == expected
            and outcome.clean
            and (by is None or outcome.detail.get("by") == by)
        )

    def cpu(self) -> bool:
        budget = Budget(cpu=1, wall=6.0, memory=_SMALL.memory)
        return self.stopped("cpu", "cpu", self.attempt(CPU, {}, budget))

    def wait(self) -> bool:
        budget = Budget(cpu=1, wall=0.5, memory=_SMALL.memory)
        return self.stopped("wait", "deadline", self.attempt(WAIT, {}, budget))

    def memory_limit(self) -> bool:
        return self.stopped("memory_limit", "memory", self.attempt(MEMORY, {}))

    def memory_guard(self) -> bool:
        lifted = frozenset({"data"})
        by = None if self.supervisor.mechanisms.delegation else "resident"
        return self.stopped("memory_guard", "memory", self.attempt(MEMORY, {}, lift=lifted), by=by)

    def memory_group(self) -> bool:
        lifted = frozenset({"data", "rss"})
        return self.stopped(
            "memory_group", "memory", self.attempt(MEMORY, {}, lift=lifted), by="cgroup"
        )

    def output(self) -> bool:
        return self.stopped("output", "output", self.attempt(OUTPUT, {})) and self.stopped(
            "output_raw", "output", self.attempt(OUTPUT_RAW, {})
        )

    def separation(self) -> bool:
        first = self.attempt(TAINT, {"value": 3})
        second = self.attempt(TAINT, {"value": 4})
        self.details["separation"] = [first.result, second.result]
        if not first.result or not second.result:
            return False
        return first.result["before"] == second.result["before"] == [
            3.141592653589793,
            False,
            False,
        ] and (first.result["now"], second.result["now"]) == (3, 4)

    def follow_up(self) -> bool:
        outcome = self.attempt(FOLLOW, {"value": 21})
        self.details["follow_up"] = outcome.result or outcome.failure
        return bool(outcome.result) and outcome.result == {
            "double": 42,
            "pi": 3.141592653589793,
        }

    def names(self) -> tuple[str, ...]:
        group = ("memory_group",) if self.supervisor.mechanisms.delegation else ()
        return (
            "files", "network", "processes", "code_pages", "separation", "cpu", "wait",
            "memory_limit", "memory_guard", *group, "output", "follow_up",
        )  # fmt: skip

    def run(self) -> dict[str, bool]:
        """Stop at the first failure: a proven gap needs no further attempts."""
        results: dict[str, bool] = {}
        for name in self.names():
            check: Callable[[], bool] = getattr(self, name)
            try:
                results[name] = check() and not self.supervisor.unclean
            except (OSError, Failure, ValueError) as error:
                self.details[name] = type(error).__name__
                results[name] = False
            if not results[name]:
                break
        return results


def establish(
    inventory: Mapping[str, Any],
    libraries: str | None = None,
    *,
    without: frozenset[str] = frozenset(),
) -> tuple[Report, Supervisor | None]:
    """Turn the passive self check into the highest level its counter probes confirm.

    The inventory only names candidates. ``without`` simulates missing mechanisms.
    """
    abi = inventory.get("landlock_abi") or 0
    if abi < kernel.LANDLOCK_MINIMUM_ABI or "landlock" in without:
        abi = 0
    seccomp = kernel.seccomp_supported() and "seccomp" not in without
    profile: dict[str, Any] = {
        "architecture": inventory.get("architecture"),
        "landlock_abi": abi,
        "seccomp": seccomp,
        "cgroup": False,
        "apparmor_enforced": inventory.get("apparmor_enforced"),
    }
    if not kernel.supported():
        return Report("locked", "unsupported_target", profile), None
    if os.geteuid() == 0:
        return Report("locked", "privileged_identity", profile), None
    if not abi and not seccomp:
        return Report("locked", "no_filter", profile), None

    attempts: list[dict[str, Any]] = []
    last: dict[str, bool] = {}
    for level in ("full", "basic"):
        delegation = None
        if level == "full":
            if inventory.get("cgroup_writable") is False or "cgroup" in without:
                attempts.append({"level": level, "reason": "no_delegation"})
                continue
            try:
                delegation = Delegation(TOTAL_MEMORY)
            except OSError:
                attempts.append({"level": level, "reason": "no_delegation"})
                continue
        supervisor = Supervisor(Mechanisms(abi, seccomp, delegation), libraries)
        probes = CounterProbes(supervisor)
        results = probes.run()
        if results and all(results.values()):
            profile["cgroup"] = delegation is not None
            attempts.append({"level": level, "reason": "proven"})
            return Report(level, "proven", profile, results, attempts), supervisor
        failed = next(name for name, passed in results.items() if not passed)
        # Error numbers, limits and measurements of a built-in text, never household data.
        finding = {"probe": failed, "finding": probes.details.get(failed)}
        attempts.append({"level": level, "reason": "probe_failed", **finding})
        last = results
        try:
            supervisor.close()
        except OSError:
            break
    return Report("locked", "probe_failed", profile, last, attempts), None
