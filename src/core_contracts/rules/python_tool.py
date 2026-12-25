"""Python tool file for ``interface: 1``: header, call and the core's check of a reply.

The program text stays text in this process. It is neither parsed nor compiled here.
"""

import hashlib
import re
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal

from pydantic import Field

from ..model import utc
from .document import (
    Data,
    Input,
    Kept,
    Memory,
    Name,
    Port,
    Schedule,
    Setting,
    Strict,
    Text,
    checked,
    instant,
    kept_state,
    parse_blueprint,
    wire,
)

OPENING, CLOSING = "# --- prisma", "# --- end"
SOURCE_LIMIT = 1024 * 1024
ERROR_CODES = frozenset(
    {"evaluation_error", "input_unavailable", "invalid_value", "outside_interval"}
)
EPOCH = "1970-01-01T00:00:00Z"


class Entry(Strict):
    entry: Name


class ToolCase(Strict):
    case: Name
    now: str = EPOCH
    input: Data = Field(default_factory=dict)
    settings: Data = Field(default_factory=dict)
    # Continues with what an earlier case left in the tool's own memory.
    after: Name | None = None
    expect: Data = Field(min_length=1)


class ToolTests(Strict):
    cases: list[ToolCase] = Field(min_length=3, max_length=64)


class ToolHeader(Strict):
    kind: Literal["tool"]
    category: Name
    id: Name
    interface: Literal[1]
    version: int = Field(ge=1, le=2147483647)
    origin: Literal["local", "imported"]
    text: Text
    inputs: dict[Name, Input] = Field(min_length=1, max_length=32)
    settings: dict[Name, Setting] = Field(max_length=32)
    outputs: dict[Name, Port] = Field(min_length=1, max_length=32)
    requires: dict[Name, int]
    cost: Literal["small", "large"]
    compute: Entry
    state: dict[Name, Memory | Kept] = Field(max_length=16)
    schedule: Schedule
    tests: ToolTests


@dataclass(frozen=True)
class PythonTool:
    header: ToolHeader
    source: str
    digest: str

    @property
    def libraries(self) -> dict[str, int]:
        """Catalogue keys with the major version the author tested."""
        return {name: major for name, major in self.header.requires.items() if name != "python"}


def parse_tool(source: str) -> PythonTool:
    if type(source) is not str or len(source.encode()) > SOURCE_LIMIT:
        raise ValueError("file_size")
    lines = source.split("\n")
    if lines[0].rstrip("\r") != OPENING:
        raise ValueError("missing_header")
    header = []
    for line in lines[1:]:
        line = line.rstrip("\r")
        if line == CLOSING:
            break
        # Exactly one prefix; a bare comment sign stands for an empty line.
        if line != "#" and not line.startswith("# "):
            raise ValueError("invalid_header_line")
        header.append(line[2:])
    else:
        raise ValueError("unfinished_header")
    tool = ToolHeader.model_validate(parse_blueprint("\n" + "\n".join(header)))
    if tool.requires.get("python") != 1 or any(major < 0 for major in tool.requires.values()):
        raise ValueError("unsupported_interface")
    if tool.schedule.min_interval_s or tool.schedule.max_wait_s:
        raise ValueError("pace_blueprint_only")
    names = [set(tool.outputs), set(tool.state), {"status", "reason", "next_due"}]
    if len(set().union(*names)) != sum(map(len, names)):
        raise ValueError("name_collision")
    for setting in tool.settings.values():
        checked(setting, setting.default)
    known = [case.expect.get("status") for case in tool.tests.cases]
    if known.count("valid") < 2 or "unknown" not in known:
        raise ValueError("missing_test_case")
    if len({case.case for case in tool.tests.cases}) != len(tool.tests.cases):
        raise ValueError("duplicate_case")
    seen: set[str] = set()
    for case in tool.tests.cases:
        if case.after is not None and case.after not in seen:
            raise ValueError("unknown_case")
        seen.add(case.case)
    kept_state(tool.state, {k: v.initial for k, v in tool.state.items()})
    # The whole file is the version: text, help and examples belong to it.
    return PythonTool(tool, source, hashlib.sha256(source.encode()).hexdigest())


def missing_input(tool: PythonTool, inputs: Mapping[str, Any]) -> str | None:
    """Required values are settled in the core before any process hears of the call."""
    return next(
        (
            name
            for name, port in tool.header.inputs.items()
            if port.required
            and (inputs.get(name, {}).get("status") != "valid" or "value" not in inputs[name])
        ),
        None,
    )


def build_call(
    tool: PythonTool,
    inputs: Mapping[str, Mapping[str, Any]],
    settings: Mapping[str, Any],
    state: Mapping[str, Any],
    *,
    now: datetime,
    run_id: str,
    generation: int = 0,
    sequence: int = 0,
    zone: str = "UTC",
) -> Data:
    header = tool.header
    if set(inputs) != set(header.inputs) or set(settings) - set(header.settings):
        raise ValueError("binding_mismatch")
    for name, port in header.inputs.items():
        if port.required or "value" in inputs[name]:
            checked(port, inputs[name].get("value"))
    chosen = {name: settings.get(name, port.default) for name, port in header.settings.items()}
    return {
        "interface": header.interface,
        "run_id": run_id,
        "generation": generation,
        "sequence": sequence,
        "now": wire(utc(now)),
        "zone": zone,
        "inputs": {name: dict(value) for name, value in inputs.items()},
        "settings": {
            name: wire(checked(header.settings[name], value)) for name, value in chosen.items()
        },
        "state": {
            **{k: v.initial for k, v in header.state.items() if v.initial is not None},
            **state,
        },
        "versions": [{"id": header.id, "version": header.version, "digest": tool.digest}],
        "budget": {"steps": 0, "output_bytes": 262144},
    }


def _used(tool: PythonTool, value: Any) -> None:
    if (
        not isinstance(value, list)
        or not all(isinstance(name, str) for name in value)
        or set(value) - set(tool.header.inputs)
    ):
        raise ValueError("unknown_role")


def check_reply(tool: PythonTool, reply: Any, now: datetime) -> Data:
    """Accept a proposal only as a whole. Every deviation raises, nothing is repaired.

    ``used`` can never narrow the evidence: an opaque calculation rests on all inputs.
    """
    header = tool.header
    if not isinstance(reply, dict):
        raise ValueError("invalid_reply")
    if "error" in reply:
        error = reply["error"]
        if set(reply) != {"error"} or not isinstance(error, dict):
            raise ValueError("invalid_reply")
        if set(error) != {"code", "used"} or error["code"] not in ERROR_CODES:
            raise ValueError("unknown_error")
        _used(tool, error["used"])
        return {"status": "unknown", "reason": error["code"], "used": list(header.inputs)}
    if {"outputs", "used"} - set(reply) or set(reply) - {
        "outputs", "used", "state", "next_due", "details",
    }:  # fmt: skip
        raise ValueError("unknown_field")
    _used(tool, reply["used"])
    outputs, state = reply["outputs"], reply.get("state", {})
    if not isinstance(outputs, dict) or set(outputs) != set(header.outputs):
        raise ValueError("incomplete_outputs")
    if not isinstance(state, dict) or set(state) - set(header.state):
        raise ValueError("unknown_state")
    for name, value in state.items():
        rule = header.state[name]
        if isinstance(rule, Memory) and (
            type(value) is not int or not rule.minimum <= value <= rule.maximum
        ):
            raise ValueError("invalid_state")
    try:
        kept_state(header.state, state)
    except ValueError:
        raise ValueError("invalid_state") from None
    details = reply.get("details", {})
    if (
        not isinstance(details, dict)
        or len(details) > 32
        or not all(re.fullmatch(r"[a-z][a-z0-9_]{0,63}", name) for name in details)
        or not all(
            value is None or type(value) in (int, float, bool) or type(value) is str
            for value in details.values()
        )
        or any(len(value) > 4096 for value in details.values() if type(value) is str)
    ):
        raise ValueError("invalid_details")
    result = {
        "status": "valid",
        "reason": None,
        "outputs": {
            name: wire(checked(port, outputs[name])) for name, port in header.outputs.items()
        },
        "used": list(header.inputs),
        "state": state,
        "details": details,
        "next_due": None,
    }
    if "next_due" in reply:
        due = instant(reply["next_due"])
        if header.schedule.next is None or due <= now:
            raise ValueError("invalid_next_due")
        result["next_due"] = wire(due)
    return result


type Calculate = Callable[[PythonTool, Data, datetime], Awaitable[Data]]


async def run_examples(tool: PythonTool, calculate: Calculate) -> list[Data]:
    """Every example twice in fresh processes. Any difference blocks the version."""
    report: list[Data] = []
    left: dict[str, Data] = {}
    for case in tool.header.tests.cases:
        state = left.get(case.after or "", {})
        now = instant(case.now)
        inputs = {
            name: {
                "status": "unknown" if case.input.get(name) is None else "valid",
                "quality": "healthy",
                "reason": None,
                **({} if case.input.get(name) is None else {"value": case.input[name]}),
                "observed_at": wire(now),
                "received_at": wire(now),
                "evidence_ids": ["example"],
                "sequence": 1,
            }
            for name in tool.header.inputs
        }
        if missing_input(tool, inputs) is not None:
            answer: Data = {"status": "unknown", "reason": "input_unavailable"}
        else:
            call = build_call(tool, inputs, case.settings, state, now=now, run_id=case.case)
            answer = await calculate(tool, call, now)
            if answer != await calculate(tool, call, now):
                report.append({"case": case.case, "passed": False, "reason": "not_repeatable"})
                continue
        left[case.case] = answer.get("state") or state
        flat = {**answer.get("outputs", {}), **answer.get("state", {})}
        flat |= {name: answer.get(name) for name in ("status", "reason", "next_due")}
        passed = all(name in flat and flat[name] == want for name, want in case.expect.items())
        complete = answer["status"] != "valid" or not set(tool.header.outputs) - set(case.expect)
        report.append(
            {
                "case": case.case,
                "passed": passed and complete,
                "reason": None
                if passed and complete
                else "unexpected_result"
                if complete
                else "missing_expectation",
            }
        )
    return report
