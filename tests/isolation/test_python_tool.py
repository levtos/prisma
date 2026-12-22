"""Tool file, reply check, library list and pauses. No process involved."""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from core_contracts import slots
from core_contracts.adapters.python_worker import (
    Pauses,
    PythonWorker,
    WorkerFailure,
    catalogue,
    modules_for,
)
from core_contracts.rules.python_tool import (
    build_call,
    check_reply,
    missing_input,
    parse_tool,
    run_examples,
)
from prisma_worker.samples import SAMPLES

ROOT = Path(__file__).parents[2]
SOURCE = (ROOT / "tests/fixtures/extensions/double_value.py").read_text(encoding="utf-8")
VECTORS = json.loads((ROOT / "tests/fixtures/extensions/calls.json").read_text(encoding="utf-8"))
NOW = datetime(2030, 1, 1, 12, 30, tzinfo=UTC)


def test_reference_file_matches_design_and_shared_vectors():
    design = (ROOT / "docs/design-prisma-2.0.md").read_text(encoding="utf-8")
    assert SOURCE in design
    tool = parse_tool(SOURCE)
    sample, reply, error = VECTORS["valid"]
    call = build_call(tool, sample["inputs"], {}, {}, now=NOW, run_id="sample")
    assert set(call) == set(sample) and call["inputs"] == sample["inputs"]
    assert call["now"] == sample["now"] and call["versions"][0]["digest"] == tool.digest
    assert check_reply(tool, reply, NOW)["outputs"] == {"result": 6}
    assert check_reply(tool, error, NOW)["reason"] == "evaluation_error"
    for invalid in VECTORS["invalid"][1:]:
        with pytest.raises(ValueError):
            check_reply(tool, invalid, NOW)


@pytest.mark.parametrize(
    ("old", "new", "message"),
    [
        ("# --- prisma", "#--- prisma", "missing_header"),
        ("# --- end\n", "", "invalid_header_line"),
        ("# kind: tool", "#  kind: tool", "invalid_yaml"),
        ("# id: double_value", "id: double_value", "invalid_header_line"),
        ("{python: 1}", "{formula: 1}", "unsupported_interface"),
        ("status: unknown, reason: input_unavailable", "status: valid, result: 0", "missing_test"),
        ("case: boundary", "case: normal", "duplicate_case"),
    ],
)
def test_header_errors(old, new, message):
    assert old in SOURCE
    with pytest.raises(ValueError, match=message):
        parse_tool(SOURCE.replace(old, new, 1))


def test_program_text_is_never_read_by_the_core():
    broken = SOURCE.partition("# --- end")[0] + "# --- end\nthis is ( not python\n"
    assert parse_tool(broken).source.endswith("not python\n")


async def test_missing_required_input_never_reaches_the_worker():
    tool = parse_tool(SOURCE)
    assert missing_input(tool, {"value": {"status": "unknown"}}) == "value"
    seen = []

    async def calculate(tool, call, now):
        seen.append(call["inputs"]["value"]["value"])
        reply = {"outputs": {"result": 2 * seen[-1]}, "used": ["value"]}
        return check_reply(tool, reply, now)

    report = await run_examples(tool, calculate)
    assert [row["passed"] for row in report] == [True] * 3 and seen == [3, 3, 10, 10]

    async def unsteady(tool, call, now):
        seen.append(0)
        reply = {"outputs": {"result": len(seen) % 20}, "used": ["value"]}
        return check_reply(tool, reply, now)

    assert (await run_examples(tool, unsteady))[0]["reason"] == "not_repeatable"

    async def wrong(tool, call, now):
        return check_reply(tool, {"outputs": {"result": 1}, "used": ["value"]}, now)

    assert (await run_examples(tool, wrong))[0]["reason"] == "unexpected_result"


def normalized(name):
    return name.lower().replace("-", "_").replace(".", "_")


def test_catalogue_covers_every_decision_and_the_lock():
    libraries = catalogue()["libraries"]
    assert len(libraries) == 78
    admitted = {name for name, item in libraries.items() if item["decision"] == "admitted"}
    assert admitted == set(SAMPLES)
    for name, item in libraries.items():
        if name in admitted:
            assert item["modules"] and "large" in item["classes"]
        else:
            assert item["reason"] and item["alternative"]
    lines = (ROOT / "wuschel/libraries/amd64.lock").read_text(encoding="utf-8").splitlines()
    locked = {
        normalized(line.partition("==")[0]): line.partition("==")[2].split()[0]
        for line in lines
        if "==" in line and not line.startswith((" ", "#"))
    }
    assert {name: locked.get(normalized(name)) for name in admitted} == {
        name: libraries[name]["version"] for name in admitted
    }
    # Refused packages stay out. One comes along as a dependency and is named where it matters.
    refused = {normalized(name) for name in set(libraries) - admitted}
    assert refused & set(locked) == {"lunardate"}
    assert "lunardate" in libraries["workalendar"]["note"]
    assert "lunardate" not in modules_for(parse_tool(SOURCE), libraries)


def test_tools_and_core_share_one_set_of_time_zones():
    version = catalogue()["libraries"]["tzdata"]["version"]
    assert f'"tzdata=={version}"' in (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert 'PYTHONTZPATH=""' in (ROOT / "wuschel/Dockerfile").read_text(encoding="utf-8")


def test_library_needs_are_checked_before_the_run():
    libraries = catalogue()["libraries"]

    def needs(text):
        return parse_tool(SOURCE.replace("{python: 1}", "{python: 1, " + text + "}"))

    assert "numpy" in modules_for(needs("numpy: 2"), libraries)
    for text, message in (
        ("orjson: 3", "library_not_available"),
        ("unheard: 1", "library_not_available"),
        ("numpy: 1", "library_version_changed"),
    ):
        with pytest.raises(ValueError, match=message):
            modules_for(needs(text), libraries)
    heavy = {"numpy": {**libraries["numpy"], "classes": ["large"]}}
    with pytest.raises(ValueError, match="library_needs_large_class"):
        modules_for(needs("numpy: 2"), heavy)


def test_pause_after_three_equal_failures_doubles_and_survives_restart():
    pauses, now = Pauses(), NOW
    pauses.failed("a", "cpu", now)
    pauses.failed("a", "cpu", now)
    pauses.failed("a", "memory", now)
    assert pauses.remaining("a", now) == 0
    for _ in range(2):
        pauses.failed("a", "memory", now)
    assert pauses.remaining("a", now) == 60 and pauses.remaining("b", now) == 0
    restored = Pauses()
    restored.restore(json.loads(json.dumps(pauses.snapshot())))
    assert restored.remaining("a", now + timedelta(seconds=20)) == 40
    for seconds in (120, 240, 480, 960, 1800, 1800):
        now += timedelta(seconds=restored.remaining("a", now))
        assert restored.remaining("a", now) == 0
        restored.failed("a", "crash", now)
        assert restored.remaining("a", now) == seconds
    restored.succeeded("a")
    assert restored.remaining("a", now) == 0


async def test_absent_guard_only_locks_python(tmp_path):
    worker = PythonWorker(path=str(tmp_path / "absent"))
    status = await worker.status()
    assert (status["level"], status["reason"], status["busy"]) == ("locked", "not_running", False)
    tool = parse_tool(SOURCE)
    call = build_call(tool, VECTORS["valid"][0]["inputs"], {}, {}, now=NOW, run_id="sample")
    with pytest.raises(WorkerFailure) as failure:
        await worker.calculate(tool, call, NOW)
    assert failure.value.reason == "isolation_unavailable"


def test_only_the_wiring_names_the_executor():
    import core_contracts.wiring  # noqa: F401

    assert isinstance(slots.EXECUTORS["python"], PythonWorker)


def test_image_starts_the_guard_without_rights_or_environment():
    entry = (ROOT / "wuschel/rootfs/entrypoint.sh").read_text(encoding="utf-8")
    start = entry.partition("start_python_guard() {")[2].partition("\n}\n")[0]
    for part in (
        "env -i",
        "--reuid=10002",
        "--clear-groups",
        "--no-new-privs",
        "--bounding-set=-all",
    ):
        assert part in start
