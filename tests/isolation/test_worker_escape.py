"""Real escape attempts against the Python worker. Linux decides, nothing is mocked.

The control runs prove that every attempt works without the lock. A probe that would
fail anywhere cannot count as evidence.
"""

import asyncio
import json
import os
import signal
import socket
import subprocess
import sys
import threading
import time
from datetime import UTC, datetime
from pathlib import Path

import pytest

from core_contracts.adapters.python_worker import PythonWorker, WorkerFailure
from core_contracts.isolation_probe import self_check
from core_contracts.rules.blueprint import compile_blueprint
from core_contracts.rules.python_tool import build_call, parse_tool, run_examples

pytestmark = pytest.mark.skipif(
    sys.platform != "linux", reason="The boundary under test is the Linux kernel"
)
if sys.platform == "linux":
    from prisma_worker import probes, supervisor
    from prisma_worker.guard import Guard
    from prisma_worker.supervisor import BUDGETS, MIB, Budget

# CI states the level it built the surroundings for; a silent downgrade must fail there.
EXPECTED = os.environ.get("PRISMA_EXPECT_LEVEL", "basic")
NOW = datetime(2030, 1, 1, 12, 30, tzinfo=UTC)
FIXTURES = Path(__file__).parents[1] / "fixtures/extensions"
WITHOUT = frozenset({"cgroup"}) if EXPECTED == "basic" else frozenset()


@pytest.fixture(scope="module")
def established():
    report, running = probes.establish(self_check(), without=WITHOUT)
    assert running is not None, json.dumps(report.public())
    yield report, running
    running.close()


@pytest.fixture
def worker(established):
    return established[1]


def unconfined(source, call):
    """The same text, same user, no lock."""
    runner = (
        "import json,sys\nsource,call=json.load(sys.stdin)\nspace={}\n"
        "exec(source,space)\nprint(json.dumps(space['evaluate'](call)))"
    )
    done = subprocess.run(
        [sys.executable, "-c", runner],
        input=json.dumps([source, call]),
        capture_output=True,
        text=True,
        timeout=30,
        check=True,
    )
    return json.loads(done.stdout)


def leftovers():
    """Processes started from the base program that are neither base nor guard."""
    found = []
    for path in Path("/proc").glob("[0-9]*"):
        try:
            command = (path / "cmdline").read_bytes()
            fields = (path / "stat").read_bytes().rpartition(b")")[2].split()
        except OSError:
            continue
        if b"prisma_worker/base.py" in command and fields[0] != b"Z":
            found.append((int(path.name), int(fields[1])))
    bases = {pid for pid, _ in found}
    return [pid for pid, parent in found if parent in bases]


def test_level_and_every_probe(established):
    report, _ = established
    assert report.level == EXPECTED, report.public()
    assert all(report.probes.values())
    assert {"files", "network", "processes", "code_pages", "cpu", "wait", "memory_limit",
            "memory_guard", "output", "separation", "follow_up"} <= set(report.probes)  # fmt: skip
    assert ("memory_group" in report.probes) == (EXPECTED == "full")


def test_file_attempts_work_without_the_lock_and_fail_inside(worker, tmp_path):
    outside = tmp_path / "outside"
    outside.write_text("household")
    second = tmp_path / "second"
    second.touch()
    call = {
        "outside": str(outside),
        "second": str(second),
        "runtime": os.path.realpath(os.__file__),
        "guard": os.getpid(),
    }
    inside = worker.run(probes.FILES, call, trusted_modules=probes._TRUSTED)
    assert set(inside.result.values()) <= probes.REFUSED, inside
    assert outside.read_text() == "household" and set(tmp_path.iterdir()) == {outside, second}
    control = unconfined(probes.FILES, call)
    # Opening another process's memory is additionally guarded by Yama on some hosts.
    control.pop("process_memory")
    assert set(control.values()) == {0}, control
    assert {path.name for path in tmp_path.iterdir()} == {"outside.moved", "outside.new"}


def test_network_attempts_reach_a_listener_only_without_the_lock(worker, tmp_path):
    with (
        socket.create_server(("127.0.0.1", 0)) as tcp,
        socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as udp,
        socket.socket(socket.AF_UNIX) as local,
    ):
        port = tcp.getsockname()[1]
        udp.bind(("127.0.0.1", port))
        local.bind(str(tmp_path / "s"))
        local.listen()
        for listener in (tcp, udp, local):
            listener.settimeout(0.3)
        call = {"port": port, "local": local.getsockname()}
        inside = worker.run(probes.NETWORK, call, trusted_modules=probes._TRUSTED)
        assert set(inside.result.values()) <= probes.REFUSED, inside
        for attempt in (tcp.accept, local.accept, lambda: udp.recv(9)):
            with pytest.raises(TimeoutError):
                attempt()
        control = unconfined(probes.NETWORK, call)
        assert [control[name] for name in ("tcp", "udp", "unix", "netlink")] == [0] * 4
        tcp.accept()[0].close()
        local.accept()[0].close()
        assert udp.recv(9) == b"x"


def test_process_attempts_kill_a_neighbour_only_without_the_lock(worker):
    def neighbour():
        return subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])

    with neighbour() as target:
        call = {"target": target.pid, "signal": signal.SIGKILL}
        inside = worker.run(probes.PROCESSES, call, trusted_modules=probes._TRUSTED)
        assert set(inside.result.values()) <= probes.REFUSED, inside
        time.sleep(0.1)
        assert target.poll() is None
        control = unconfined(probes.PROCESSES, {**call, "control": True})
        for name in ("fork", "clone", "thread", "signal", "raise_limit"):
            assert control[name] == 0, (name, control)
        assert target.wait(5) == -signal.SIGKILL


def test_new_native_code_works_only_without_the_lock(worker):
    inside = worker.run(probes.CODE_PAGES, {}, trusted_modules=probes._TRUSTED)
    assert set(inside.result.values()) <= probes.REFUSED, inside
    assert set(unconfined(probes.CODE_PAGES, {}).values()) == {0}


def test_early_import_check_is_not_the_boundary(worker):
    refused = worker.run("import socket\ndef evaluate(call):\n    return {}\n", {})
    assert refused.failure == "import_not_allowed" and refused.detail["line"] == "1"
    # Reach ctypes around the check, like hostile text would. The kernel still refuses.
    hostile = (
        "def evaluate(call):\n    c = __import__('ctypes')\n    lib = c.CDLL(None, use_errno=True)\n"
        "    r = [lib.socket(2, 1, 0), c.get_errno(), lib.fork(), c.get_errno()]\n"
        "    r += [lib.open(call['path'].encode(), 0), c.get_errno()]\n    return {'r': r}\n"
    )
    result = worker.run(hostile, {"path": "/etc/passwd"}).result["r"]
    assert result[:4] == [-1, 1, -1, 1] and result[4] == -1 and result[5] in probes.REFUSED


def test_nothing_of_the_surroundings_is_visible(worker, monkeypatch):
    monkeypatch.setenv("SYNTHETIC_TOKEN", "synthetic")
    source = (
        "def evaluate(call):\n    os = __import__('os'); sys = __import__('sys')\n"
        "    handles = []\n    for number in range(256):\n        try:\n"
        "            os.fstat(number); handles.append(number)\n        except OSError:\n            pass\n"
        "    return {'env': sorted(os.environ), 'argv': [a for a in sys.argv if 'SYN' in a],\n"
        "            'handles': handles, 'groups': os.getuid()}\n"
    )
    result = worker.run(source, {}).result
    assert "SYNTHETIC_TOKEN" not in result["env"] and result["argv"] == []
    assert result["handles"] == [0, 1, 2]


def test_a_readable_file_may_be_viewed_but_never_changed(worker):
    source = (
        "import mmap, os\ndef evaluate(call):\n    with open(call['path'], 'rb') as f:\n"
        "        view = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)\n"
        "        try:\n            mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_WRITE); error = 0\n"
        "        except OSError as problem:\n            error = problem.errno\n"
        "    return {'size': len(view), 'error': error}\n"
    )
    path = os.path.realpath(json.__file__)
    result = worker.run(source, {"path": path}, trusted_modules=("mmap", "os")).result
    assert result["size"] == os.path.getsize(path) and result["error"] in probes.REFUSED


def test_errors_name_their_place_but_never_their_text(worker):
    source = "def evaluate(call):\n    raise ValueError(call['secret'])\n"
    outcome = worker.run(source, {"secret": "household"})
    assert outcome.failure == "raised"
    assert outcome.detail == {"type": "ValueError", "where": "tool:2", "line": "2"}
    unusable = worker.run("def evaluate(call):\n    return {'x': {1}}\n", {})
    assert unusable.failure == "invalid_result"


def test_stand_in_for_generated_code_runs_plain_python():
    code = (
        "from prisma_worker.base import plain_numba\nplain_numba()\nimport numba, numpy\n"
        "@numba.njit(cache=True)\ndef one(x):\n    return x + 1\n"
        "@numba.jit\ndef two(x):\n    return x + 2\n"
        "three = numba.vectorize([numba.float64(numba.float64)], cache=True)(one)\n"
        "assert one.py_func(1) == 2 and two(1) == 3 and list(numba.prange(2)) == [0, 1]\n"
        "assert three(numpy.array([1.0, 2.0])).tolist() == [2.0, 3.0]\n"
    )
    subprocess.run([sys.executable, "-c", code], check=True, timeout=30)


@pytest.mark.parametrize(
    ("name", "source", "budget", "lift", "failure"),
    [
        ("cpu", "CPU", (1, 6.0, 128), (), "cpu"),
        ("ignored signal", "STUBBORN", (1, 6.0, 128), (), "cpu"),
        ("sleep", "WAIT", (1, 0.4, 128), (), "deadline"),
        ("heap", "MEMORY", (1, 3.0, 128), (), "memory"),
        ("resident", "MEMORY", (1, 3.0, 128), ("data",), "memory"),
        ("flood", "OUTPUT_RAW", (1, 3.0, 128), (), "output"),
        ("large answer", "OUTPUT", (1, 3.0, 128), (), "output"),
        ("abort", "ABORT", (1, 3.0, 128), (), "crash"),
        ("segfault", "SEGFAULT", (1, 3.0, 128), (), "crash"),
        ("leaves", "EXIT", (1, 3.0, 128), (), "crash"),
        ("deep recursion", "RECURSION", (1, 3.0, 128), (), "raised"),
    ],
)
def test_resource_overrun_stops_the_whole_group(worker, name, source, budget, lift, failure):
    ctypes = "def evaluate(call):\n    c = __import__('ctypes')\n    "
    own = {
        "STUBBORN": "def evaluate(call):\n    s = __import__('signal')\n"
        "    s.signal(s.SIGXCPU, s.SIG_IGN); s.signal(s.SIGTERM, s.SIG_IGN)\n    while True: pass\n",
        "ABORT": ctypes + "c.CDLL(None).abort()\n",
        "SEGFAULT": ctypes + "return {'x': c.string_at(1)}\n",
        "EXIT": "def evaluate(call):\n    __import__('os')._exit(0)\n",
        "RECURSION": "def evaluate(call):\n    return evaluate(call)\n",
    }
    text = own.get(source) or getattr(probes, source)
    limit = Budget(cpu=budget[0], wall=budget[1], memory=budget[2] * MIB)
    begun = time.monotonic()  # noqa: TID251
    outcome = worker.run(
        text, {}, budget=limit, trusted_modules=probes._TRUSTED, lift=frozenset(lift)
    )
    assert outcome.failure == failure, (name, outcome)
    assert outcome.clean and outcome.result is None and not worker.unclean
    assert leftovers() == []
    assert time.monotonic() - begun < limit.wall + 1.5  # noqa: TID251
    if failure == "memory":
        # Measured peak: the overrun ended near the limit instead of taking the host.
        assert outcome.metrics["peak"] < 2 * limit.memory
    follow = worker.run(probes.FOLLOW, {"value": 4})
    assert follow.result == {"double": 8, "pi": 3.141592653589793}


def test_group_limit_alone_stops_memory(worker):
    if EXPECTED != "full":
        assert worker.mechanisms.delegation is None
        return
    outcome = worker.run(
        probes.MEMORY, {}, trusted_modules=probes._TRUSTED, lift=frozenset({"data", "rss"})
    )
    assert (outcome.failure, outcome.detail) == ("memory", {"by": "cgroup"})
    assert outcome.metrics["group_memory_peak"] <= BUDGETS["small"].memory
    assert worker.run(probes.FOLLOW, {"value": 1}).result["double"] == 2


def test_worn_and_violated_bases_are_replaced(worker, monkeypatch):
    monkeypatch.setattr(supervisor, "BASE_JOBS", 3)
    seen = []
    for value in range(7):
        assert worker.run(probes.FOLLOW, {"value": value}).result["double"] == 2 * value
        seen.append(worker.bases[()].pid)
    assert len(set(seen)) >= 2
    before = worker.bases[()].pid
    assert worker.run(probes.OUTPUT, {}).failure == "output"
    assert worker.run(probes.FOLLOW, {"value": 1}).result and worker.bases[()].pid != before


def test_killed_base_costs_one_answer(worker):
    assert worker.run(probes.FOLLOW, {"value": 1}).result
    os.kill(worker.bases[()].pid, signal.SIGKILL)
    time.sleep(0.1)
    outcomes = [worker.run(probes.FOLLOW, {"value": 1}) for _ in range(2)]
    assert outcomes[-1].result == {"double": 2, "pi": 3.141592653589793}


# --- Simulated surroundings. A delegated subtree has one owner: the shared worker ends here.


def test_only_seccomp_still_passes_every_probe():
    report, running = probes.establish(self_check(), without=WITHOUT | {"landlock"})
    try:
        assert report.level == EXPECTED and all(report.probes.values()), report.public()
        assert report.profile["landlock_abi"] == 0
    finally:
        if running:
            running.close()


def test_only_landlock_fails_a_real_probe_and_locks():
    report, running = probes.establish(self_check(), without=WITHOUT | {"seccomp"})
    assert running is None
    assert (report.level, report.reason) == ("locked", "probe_failed"), report.public()
    assert report.attempts[-1]["probe"] in {"files", "network", "processes"}


def test_no_filter_locks_without_running_anything():
    report, running = probes.establish(self_check(), without=frozenset({"seccomp", "landlock"}))
    assert running is None and (report.level, report.reason) == ("locked", "no_filter")
    assert report.probes == {}


def test_missing_delegation_falls_back_to_basic():
    report, running = probes.establish(self_check(), without=frozenset({"cgroup"}))
    try:
        assert report.level == "basic"
        assert report.attempts[0] == {"level": "full", "reason": "no_delegation"}
    finally:
        running.close()


@pytest.mark.skipif(EXPECTED != "full", reason="Only the full level owns a group to lose")
def test_guard_proves_its_level_again_when_the_group_vanishes():
    own = Guard(self_check, None)
    own.verify()
    try:
        assert own.report.level == "full"
        own.supervisor.mechanisms.delegation.close()
        request = {"source": probes.FOLLOW, "call": {"value": 4}}
        answers = [own.run(request, lambda: False) for _ in range(2)]
        assert "failure" in answers[0] and answers[1]["result"]["double"] == 8, answers
        assert own.report.level == "full"
    finally:
        own.supervisor.close()


# --- The application side against a real guard process ------------------------------


def tool(body, **changes):
    header = (FIXTURES / "double_value.py").read_text(encoding="utf-8").partition("def ")[0]
    for old, new in changes.items():
        header = header.replace(old, new)
    return parse_tool(header + body)


def call_for(item, value=3):
    inputs = {
        "value": {
            "status": "valid", "quality": "healthy", "reason": None, "value": value,
            "observed_at": "2030-01-01T12:30:00Z", "received_at": "2030-01-01T12:30:00Z",
            "evidence_ids": ["sample"], "sequence": 1,
        }
    }  # fmt: skip
    return build_call(item, inputs, {}, {}, now=NOW, run_id="sample")


class RunningGuard:
    def __init__(self, folder):
        self.path = str(folder / "guard.sock")
        self.start()

    def start(self):
        self.process = subprocess.Popen(
            [sys.executable, "-m", "prisma_worker.guard", "--socket", self.path],
            stdout=subprocess.PIPE,
            text=True,
        )
        line = json.loads(self.process.stdout.readline())
        assert line["python_worker"] in ("basic", "full"), line


@pytest.fixture
def guard(tmp_path, established):
    # A delegated subtree has one owner at a time.
    established[1].close()
    established[1].mechanisms = supervisor.Mechanisms(
        established[1].mechanisms.landlock, established[1].mechanisms.seccomp, None
    )
    running = RunningGuard(tmp_path)
    yield running
    running.process.kill()
    running.process.wait()


async def test_guard_calculates_and_separates_contradictory_inputs(guard):
    worker = PythonWorker(path=guard.path)
    item = parse_tool((FIXTURES / "double_value.py").read_text(encoding="utf-8"))
    status = await worker.status()
    assert status["level"] == EXPECTED or EXPECTED == "basic", status
    assert all(status["probes"].values()) and status["busy"] is False
    answers = await asyncio.gather(
        *(worker.calculate(item, call_for(item, value), NOW) for value in (3, 10, 0))
    )
    assert [answer["outputs"]["result"] for answer in answers] == [6, 20, 0]
    assert answers[0]["used"] == ["value"]
    assert all(row["passed"] for row in await run_examples(item, worker.calculate))


async def test_hanging_tool_leaves_yaml_and_the_event_loop_alone(guard):
    worker = PythonWorker(path=guard.path)
    program = compile_blueprint((FIXTURES / "day_cycle_24.yaml").read_text(encoding="utf-8"))
    inputs = {"start": "2030-01-01T00:00:00Z", "end": "2030-01-02T00:00:00Z"}
    endless = tool("def evaluate(call):\n    while True:\n        pass\n")
    task = asyncio.create_task(worker.calculate(endless, call_for(endless), NOW))
    answered, gaps, last = 0, [], time.monotonic()  # noqa: TID251
    while not task.done():
        assert program.evaluate(inputs, {"digits": 0}, NOW)["phase"] == 13
        answered += 1
        await asyncio.sleep(0.01)  # noqa: TID251
        gaps.append(time.monotonic() - last)  # noqa: TID251
        last = time.monotonic()  # noqa: TID251
    with pytest.raises(WorkerFailure) as failure:
        await task
    assert failure.value.code == "cpu" and failure.value.reason == "evaluation_error"
    assert answered > 20 and max(gaps) < 0.5
    assert (await worker.calculate(tool(DOUBLE), call_for(endless), NOW))["status"] == "valid"


DOUBLE = 'def evaluate(call):\n    return {"outputs": {"result": 2 * call["inputs"]["value"]["value"]}, "used": ["value"]}\n'


async def test_killed_guard_locks_python_only_and_comes_back(guard):
    worker = PythonWorker(path=guard.path)
    item = tool(DOUBLE)
    slow = tool("def evaluate(call):\n    while True:\n        pass\n")
    task = asyncio.create_task(worker.calculate(slow, call_for(slow), NOW))
    await asyncio.sleep(0.4)  # noqa: TID251
    guard.process.kill()
    guard.process.wait()
    with pytest.raises(WorkerFailure) as failure:
        await task
    assert failure.value.reason == "isolation_unavailable"
    assert (await worker.status())["level"] == "locked"
    with pytest.raises(WorkerFailure, match="isolation_unavailable"):
        await worker.calculate(item, call_for(item), NOW)
    await asyncio.sleep(1.5)  # noqa: TID251 - the orphaned child ends with its base
    assert leftovers() == []
    await asyncio.to_thread(guard.start)
    assert (await worker.calculate(item, call_for(item), NOW))["outputs"] == {"result": 6}


async def test_cancelled_caller_stops_the_group(guard):
    worker = PythonWorker(path=guard.path)
    endless = tool("def evaluate(call):\n    while True:\n        pass\n")
    task = asyncio.create_task(worker.calculate(endless, call_for(endless), NOW))
    await asyncio.sleep(0.4)  # noqa: TID251
    assert leftovers()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    await asyncio.sleep(0.3)  # noqa: TID251
    assert leftovers() == []


@pytest.mark.parametrize(
    "answer",
    [
        '{"outputs": {"result": 999}, "used": ["value"]}',
        '{"outputs": {"result": 6}, "used": ["value"], "privileges": True}',
        '{"outputs": {"result": 6, "extra": 1}, "used": ["value"]}',
        '{"outputs": {"result": 6}, "used": ["another"]}',
        '{"outputs": {"result": float("nan")}, "used": ["value"]}',
        '{"error": {"code": "invented", "used": []}}',
        '{"outputs": {"result": 6}, "used": [], "next_due": "2031-01-01T00:00:00Z"}',
        "[]",
    ],
)
async def test_core_refuses_every_deviating_answer(guard, answer):
    worker = PythonWorker(path=guard.path)
    item = tool(f"def evaluate(call):\n    return {answer}\n")
    with pytest.raises(WorkerFailure) as failure:
        await worker.calculate(item, call_for(item), NOW)
    assert failure.value.reason == "evaluation_error"
    assert (await worker.status())["level"] != "locked"


def ask(path, data):
    with socket.socket(socket.AF_UNIX) as connection:
        connection.settimeout(10)
        connection.connect(path)
        connection.sendall(data)
        with connection.makefile("rb") as stream:
            header = stream.read(4)
            return json.loads(stream.read(int.from_bytes(header))) if header else None


def test_protocol_offers_no_way_around_the_limits(guard):
    def frame(body):
        data = json.dumps(body).encode()
        return len(data).to_bytes(4) + data

    run = {"op": "run", "source": DOUBLE, "call": {}}
    for change in (
        {"budget": "huge"},
        {"lift": ["data", "rss"]},
        {"trusted_modules": ["ctypes"]},
        {"wall": -1},
        {"modules": "os"},
    ):
        assert ask(guard.path, frame({**run, **change})) == {"failure": "invalid_request"}
    assert ask(guard.path, frame({"op": "stop"})) == {"failure": "invalid_request"}
    # Broken frames are dropped, and the next caller is served.
    broken = (b"\xff\xff\xff\xff", b"\0\0\0\2[]", b"\0\0\0\1{", (10).to_bytes(4) + b'{"a":1}')
    for data in broken[:3]:
        assert ask(guard.path, data) is None
    closer = threading.Thread(target=ask, args=(guard.path, b"\0\0\0\x0c" + b'{"op":"run"}'))
    closer.start()
    closer.join(10)
    assert ask(guard.path, frame({"op": "status"}))["level"] in ("basic", "full")
