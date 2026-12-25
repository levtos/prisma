"""Version 1 declarative blueprint compiler and pure evaluation."""

import json
import re
from collections.abc import Mapping
from datetime import datetime
from functools import lru_cache
from typing import Literal

from pydantic import Field

from ..model import canonical, utc
from ..value_origin import OriginDeclaration
from . import blueprint_evidence
from .blueprint_expression import Tree, needed, parse, refs, run, unit_of
from .composite import Calculate, Composite, bind, gather, prove, settle
from .document import (
    OUTPUT_BYTES,
    REF,
    STRUCTURED,
    Data,
    Expression,
    Guard,
    Input,
    Memory,
    Name,
    Port,
    Schedule,
    Setting,
    Strict,
    Text,
    ToolStep,
    checked,
    instant,
    parse_blueprint,
    wire,
)
from .python_tool import PythonTool
from .steps import MISSING, PENDING, Desk, Run, Steps, python_inputs
from .toolbox import AnyTool, Tool, after_gap, category

__all__ = [
    "Data",
    "Input",
    "Memory",
    "Name",
    "Port",
    "Program",
    "Schedule",
    "Setting",
    "Strict",
    "Text",
    "checked",
    "compile_blueprint",
    "instant",
    "parse_blueprint",
    "python_inputs",
    "tool_refs",
    "used",
    "wire",
]

ATTACHABLE = frozenset(
    {"output_profile", "problem", "view", "migration", "setup_check", "device_profile"}
)


class Source(Port):
    """A blueprint input. A tool step can cope with an optional one that is missing."""

    required: bool
    quality: Literal["valid"]


class Output(Port):
    """``origin`` marks a computed value as a model or a replacement, as built-in types can."""

    required: bool = Field(default=True, exclude_if=lambda value: value is True)
    origin: OriginDeclaration | None = Field(default=None, exclude_if=lambda value: value is None)


class Attach(Strict):
    """Setup, output, diagnosis and move tools hang on the blueprint, not in a step."""

    use: str = Field(pattern=REF)
    output: Name | None = None
    input: Name | None = None


class Compute(Strict):
    missing: dict[str, str]
    guards: list[Guard] = Field(max_length=32)
    steps: dict[Name, Expression | ToolStep] = Field(min_length=1, max_length=128)
    returns: list[Name] = Field(alias="return")


class Case(Strict):
    case: Name
    now: str
    input: Data = Field(default_factory=dict)
    settings: Data = Field(default_factory=dict, exclude_if=lambda value: not value)
    restore: Data = Field(default_factory=dict)
    expect: Data = Field(min_length=1)
    # Continues with the tool states an earlier case left behind, as tool tests do.
    after: Name | None = None


class Sequence(Strict):
    case: Name
    run: list[Name] = Field(min_length=2, max_length=64)
    expect_no_duplicate_due: Literal[True]


class Tests(Strict):
    defaults: Data
    cases: list[Case] = Field(min_length=3, max_length=64)
    sequences: list[Sequence] = Field(default_factory=list, max_length=4)


class Blueprint(Strict):
    kind: Literal["contract_blueprint"]
    id: Name
    version: int = Field(ge=1, le=2147483647)
    interface: Literal[1]
    origin: Literal["local", "imported"]
    text: Text
    # A rule may live on the clock and its settings alone.
    inputs: dict[Name, Source] = Field(max_length=32)
    settings: dict[Name, Setting] = Field(max_length=32)
    outputs: dict[Name, Output] = Field(min_length=1, max_length=32)
    requires: dict[Name, int]
    cost: Literal["small"]
    compute: Compute
    state: dict[Name, Memory] = Field(max_length=16)
    schedule: Schedule
    # "tracked": status, quality, reasons and origin of the deciding inputs stay visible.
    evidence: Literal["tracked"] | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    # Some templates of 1.3.0 mark their answers as test data. An exact successor does too.
    fixture: bool = Field(default=False, strict=True, exclude_if=lambda value: not value)
    tests: Tests
    attach: list[Attach] = Field(default_factory=list, max_length=16)
    # Sources of the exact tool versions. Prisma fills it, so a definition is complete.
    lock: dict[str, str] = Field(default_factory=dict, max_length=32)
    # Versions Prisma put inside a composite tool instead of the ones its file names.
    swap: dict[str, str] = Field(
        default_factory=dict, max_length=32, exclude_if=lambda value: not value
    )
    # Set by Prisma when contracts move to other tool versions than the file names.
    variant: str | None = Field(default=None, pattern=r"^[0-9a-f]{8}$")


def used(spec: Blueprint) -> list[str]:
    steps = [s.use for s in spec.compute.steps.values() if isinstance(s, ToolStep)]
    return sorted({*steps, *(item.use for item in spec.attach)})


class Program(Steps, Desk):
    def __init__(self, b: Blueprint, library: Mapping[str, str]) -> None:
        Desk.__init__(self)
        direct = used(b)
        sources = gather(direct, lambda ref: b.lock.get(ref) or library.get(ref), b.swap)
        if b.lock.keys() - sources.keys() or set(b.swap.values()) - sources.keys():
            raise ValueError("unused_tool")
        if any(a.split("@")[0] != c.split("@")[0] or a == c for a, c in b.swap.items()):
            raise ValueError("tool_mismatch")
        self.tools: dict[str, AnyTool] = bind(sources, b.swap)
        if sources:
            b = b.model_copy(update={"lock": sources})
        self.spec = b
        c = b.compute
        needed = {"formula": 1, **({"tool": 1} if sources else {})}
        # A file may name the toolbox before its first tool step exists.
        offered = {"formula": 1, "tool": 1}
        if b.requires.items() <= offered.items() and not needed.keys() <= b.requires.keys():
            raise ValueError("incomplete_requires")
        if not b.requires.items() <= offered.items() or c.missing != {
            "status": "unknown",
            "reason": "input_unavailable",
        }:
            raise ValueError("unsupported_interface")
        if sorted(c.returns) != sorted(b.outputs) or not b.outputs.keys() <= c.steps.keys():
            raise ValueError("output_mismatch")
        if set(b.state) & (b.outputs.keys() | {"status", "reason", "next_due"}):
            raise ValueError("state_collision")
        if any(m.write_on_valid not in b.outputs for m in b.state.values()):
            raise ValueError("state_source")
        names = {"now", *b.inputs, *b.settings}
        if len(names) != len(b.inputs) + len(b.settings) + 1 or names & c.steps.keys():
            raise ValueError("duplicate_name")
        if set(b.outputs) & {"status", "reason", "next_due"}:
            raise ValueError("reserved_output")
        for p in b.settings.values():
            if p.type in STRUCTURED:
                raise ValueError("setting_type")
            checked(p, p.default)
        ports = [*b.inputs.items(), *b.outputs.items()]
        if b.evidence:
            # The contract types built into 1.3.0 set their readings no limits either.
            ports = [(k, p) for k, p in ports if (p.minimum, p.maximum) != (None, None)]
        for name, port in [*ports, *b.settings.items()]:
            if port.type in ("integer", "number") and (
                port.minimum is None or port.maximum is None or port.minimum > port.maximum
            ):
                raise ValueError(f"bounds_required:{name}")
        if b.schedule.next and (
            b.schedule.next not in b.outputs or b.outputs[b.schedule.next].type != "instant"
        ):
            raise ValueError("deadline_output")
        if b.schedule.before_interval and (
            b.schedule.before_interval not in b.inputs
            or b.inputs[b.schedule.before_interval].type != "instant"
        ):
            raise ValueError("deadline_input")
        if b.schedule.min_interval_s is None:
            if b.schedule.max_wait_s is not None:
                raise ValueError("pace_interval")
        elif (b.schedule.max_wait_s or b.schedule.min_interval_s) < b.schedule.min_interval_s:
            raise ValueError("pace_interval")
        self.guards = [(parse(g.require), g.otherwise) for g in c.guards]
        if any(refs(t) - names for t, _ in self.guards):
            raise ValueError("unknown_name")
        units = {k: v.unit for k, v in {**b.inputs, **b.settings, **b.outputs}.items()}
        self.arrange(c.steps, names, units)
        names |= self.steps.keys()
        for guard, _ in self.guards:
            unit_of(guard, units)
        self.slots = self.places()
        if b.schedule.min_interval_s is not None and (
            self.remembers()
            or any(isinstance(t, PythonTool) and t.header.state for t in self.slots.values())
        ):
            # Counters, sums, events and ordered steps would lose what is skipped.
            raise ValueError("pace_remembers")
        self._attached()
        if b.evidence:
            blueprint_evidence.check(self)
        for field in re.findall(r"{([^{}]*)}", b.text.diagnosis):
            if field not in names:
                raise ValueError("invalid_placeholder")

        def size(tree: Tree) -> int:
            return 1 if tree[0] in ("ref", "literal") else 1 + sum(size(t) for t in tree[1:])

        self.cost = (
            sum(size(t) for t, _ in self.guards)
            + sum(size(t) for t in self.steps.values())
            + 50 * sum(getattr(tool, "weight", 1) for tool in self.slots.values())
        )
        if (
            self.cost
            * (len(b.tests.cases) + sum(len(sequence.run) for sequence in b.tests.sequences))
            > 100000
        ):
            raise ValueError("operation_budget")
        # Python results come from the separate process: see ``verify``.
        self.external = any(isinstance(tool, PythonTool) for tool in self.slots.values())
        self.tested: list[str] = [] if self.external else self.examples()

    def _attached(self) -> None:
        b, profiled = self.spec, set()
        for item in b.attach:
            tool = self.tools[item.use]
            kind = category(tool)
            if not isinstance(tool, Tool) or kind not in ATTACHABLE:
                raise ValueError("not_attachable")
            spec = tool.spec
            if kind == "output_profile":
                port = b.outputs.get(item.output or "")
                if port is None:
                    raise ValueError("unknown_output")
                if port.unit != spec.unit:
                    raise ValueError("unit_mismatch")
                if spec.platform == "binary_sensor" and port.type != "boolean":
                    raise ValueError("port_mismatch")
                if item.output in profiled:
                    raise ValueError("duplicate_profile")
                profiled.add(item.output)
            elif kind == "problem" and item.input not in b.inputs:
                raise ValueError("unknown_input")
            elif kind == "migration" and spec.to_version != b.version:
                raise ValueError("version_conflict")
            elif kind in ("setup_check", "device_profile") and spec.roles.keys() - b.inputs.keys():
                raise ValueError("unknown_input")

    def attached(self, kind: str) -> list[tuple[Attach, Tool]]:
        return [
            (item, tool)
            for item in self.spec.attach
            if isinstance(tool := self.tools[item.use], Tool) and category(tool) == kind
        ]

    def evaluate(
        self,
        inputs: Data,
        settings: Data,
        now: datetime,
        memory: Data | None = None,
        show: Data | None = None,
    ) -> Data:
        """``memory`` carries tool states, findings and results; it is updated in place.

        ``show`` receives what every step came to, as far as the calculation went.
        """
        b = self.spec
        now = utc(now)
        if settings.keys() - b.settings.keys():
            raise ValueError("unknown_setting")
        if b.evidence:
            try:
                return blueprint_evidence.summary(self, inputs, settings, now)
            except (ArithmeticError, KeyError, TypeError) as exc:
                raise ValueError("evaluation_error") from exc
        memory = {} if memory is None else memory
        env: Data = {"now": now}
        failure: Data = {"status": "unknown", "next_due": None}
        run_ = Run(now, memory, self)
        extra: Data = {}

        def close(result: Data) -> Data:
            if show is not None:
                show.update({k: env[k] for k in b.compute.steps if k in env})
            if run_.trace:
                extra["trace"] = run_.trace
            if result["status"] != "valid" and result.get("reason") != PENDING:
                # Tools that did not run this time must not count the gap as time.
                # What a tool keeps for itself in its own words is no time and stays.
                states = memory.get("tools", {})
                for key in states.keys() - run_.ran:
                    if not isinstance(self.slots.get(key), (PythonTool, Composite)):
                        states[key] = after_gap(states[key])
            if moments := [m for m in run_.due if m > now]:
                if result["next_due"]:
                    moments.append(instant(result["next_due"]))
                result["next_due"] = wire(min(moments))
            return {**result, **extra}

        if findings := self._watch(inputs, now, memory, run_.due):
            extra["findings"] = findings
        if any(inputs.get(k) is None for k, port in b.inputs.items() if port.required):
            return close({**failure, **b.compute.missing})
        for k, port in b.inputs.items():
            env[k] = None if inputs.get(k) is None else checked(port, inputs[k])
        for k, p in b.settings.items():
            env[k] = checked(p, settings.get(k, p.default))
        try:
            for tree, reason in self.guards:
                if any(env[name] is None for name in needed(tree)):
                    return close({**failure, **b.compute.missing})
                if run(tree, env) is not True:
                    before = b.schedule.before_interval
                    if before and env[before] > now:
                        failure["next_due"] = wire(env[before])
                    return close({**failure, "reason": reason})
            if (stopped := self.perform(env, run_)) is not None:
                return close({**failure, "reason": stopped})
            result: Data = {"status": "valid", "next_due": None}
            for k, out in b.outputs.items():
                if env[k] is None:
                    return close({**failure, "reason": MISSING})
                value = checked(out, env[k])
                if out.type in STRUCTURED and len(canonical(value).encode()) > OUTPUT_BYTES:
                    raise ValueError("value_size")
                if out.range and not now < value <= env["end"]:
                    raise ValueError("deadline_range")
                result[k] = wire(value)
            if b.schedule.next:
                if env[b.schedule.next] <= now:
                    raise ValueError("past_deadline")
                result["next_due"] = result[b.schedule.next]
            for k, m in b.state.items():
                n = result[m.write_on_valid]
                if type(n) is not int or not m.minimum <= n <= m.maximum:
                    raise ValueError("state_range")
                result[k] = n
            return close(result)
        except (ArithmeticError, KeyError, TypeError) as exc:
            raise ValueError("evaluation_error") from exc

    def _watch(self, inputs: Data, now: datetime, memory: Data, due: list[datetime]) -> list[Data]:
        findings = []
        for item, tool in self.attached("problem"):
            slot = f"{item.use.split('@')[0]}:{item.input}"
            states = memory.setdefault("watch", {})
            present = inputs.get(item.input or "") is not None
            outcome = tool.evaluate({"present": present}, {}, states.get(slot, {}), now)
            states[slot] = outcome["state"]
            if outcome["next_due"]:
                due.append(instant(outcome["next_due"]))
            findings.append(
                {
                    "tool": item.use,
                    "input": item.input,
                    "open": outcome["outputs"]["open"],
                    "code": outcome["reason"],
                    "since": outcome["outputs"]["since"],
                }
            )
        return findings

    async def verify(self, calculate: Calculate) -> None:
        """Run the examples of a blueprint with Python steps through the executor."""
        await prove(self.tools.values(), calculate)
        self.tested = await settle(self, self.examples, calculate)

    def meaning(self, name: str, settings: Data) -> Data:
        """Only the transitive computation of this slot can invalidate it."""
        memory = self.spec.state[name]
        needed = {memory.write_on_valid}
        if self.spec.schedule.next:
            needed.add(self.spec.schedule.next)
        for guard, _ in self.guards:
            needed.update(refs(guard))
        for key in reversed(self.steps):
            if key in needed:
                needed.update(refs(self.steps[key]))
        return {
            "memory": memory.model_dump(),
            "steps": {
                k: v.expr if isinstance(v, Expression) else v.model_dump(by_alias=True)
                for k, v in self.spec.compute.steps.items()
                if k in needed
            },
            "guards": [g.model_dump() for g in self.spec.compute.guards],
            "schedule": self.spec.schedule.model_dump(exclude={"min_interval_s", "max_wait_s"}),
            "settings": {k: v for k, v in settings.items() if k in needed},
            "inputs": {
                k: v.model_dump(exclude={"label", "help"}) for k, v in self.spec.inputs.items()
            },
        }

    def remembers(self) -> bool:
        """True when an output can depend on what a step tool saw earlier."""
        return any(
            tool.kind.stateful or isinstance(tool, Composite) and bool(tool.spec.keep)
            for tool in self.slots.values()
            if isinstance(tool, Tool)
        )

    def tool_meanings(self, settings: Data) -> dict[str, Data]:
        """What each remembered tool state was computed from. Texts and versions do not count."""
        steps = self.spec.compute.steps

        def reads(key: str) -> set[str]:
            step = steps[key]
            if isinstance(step, Expression):
                return set(refs(self.steps[key]))
            names: set[str] = set()
            for port, feed in step.with_.items():
                if isinstance(feed, str):
                    names |= set(refs(self.feeds[key][port]))
                else:
                    names |= set(feed.values() if isinstance(feed, dict) else feed)
            return names

        found: dict[str, Data] = {}
        for key, step in steps.items():
            if isinstance(step, Expression):
                continue
            tool = self.tools[step.use]
            needed = reads(key)
            for earlier in reversed(self.steps):
                if earlier in needed:
                    needed |= reads(earlier)
            meaning: Data = {
                "rules": tool.digest
                if isinstance(tool, (PythonTool, Composite))
                else tool.spec.model_dump(mode="json"),
                "feeds": step.model_dump(mode="json", by_alias=True),
                "depends": {
                    k: v.model_dump(mode="json", by_alias=True, exclude={"use"})
                    for k, v in steps.items()
                    if k in needed
                },
                "settings": {
                    k: settings.get(k, p.default)
                    for k, p in self.spec.settings.items()
                    if k in needed
                },
            }
            del meaning["feeds"]["use"]
            found[f"{key}:{category(tool)}"] = meaning
            if isinstance(tool, Composite):
                # Whatever sits inside was computed by the same combination.
                found |= dict.fromkeys(tool.places(key), meaning)
        return found

    def examples(self) -> list[str]:
        b = self.spec
        tests = b.tests
        cases = {c.case: c for c in tests.cases}
        if len(cases) != len(tests.cases):
            raise ValueError("duplicate_case")
        if b.state and (not tests.sequences or not any(c.restore for c in cases.values())):
            raise ValueError("sequence_required")
        valid = 0
        left: dict[str, tuple[str, datetime]] = {}
        for c in cases.values():
            if c.restore.keys() - b.state.keys():
                raise ValueError("invalid_restore")
            memory: Data = {}
            if c.after is not None:
                if c.after not in left:
                    raise ValueError("unknown_case")
                if instant(c.now) < left[c.after][1]:
                    raise ValueError("unordered_sequence")
                memory = json.loads(left[c.after][0])
            result = self.evaluate(
                {**tests.defaults, **c.input}, c.settings, instant(c.now), memory
            )
            left[c.case] = canonical(memory), instant(c.now)
            if result["status"] == "valid":
                valid += 1
                if b.outputs.keys() - c.expect.keys():
                    raise ValueError("missing_expectation")
            elif "reason" not in c.expect:
                raise ValueError("missing_reason")
            if "status" not in c.expect or any(
                key not in result or type(value) is not type(result[key]) or result[key] != value
                for key, value in c.expect.items()
            ):
                raise ValueError("example_mismatch:" + c.case)
        if valid < 2 or valid == len(cases):
            raise ValueError("coverage_required")
        for seq in tests.sequences:
            if set(seq.run) - cases.keys():
                raise ValueError("unknown_case")
            history = [cases[key] for key in seq.run]
            if not any(c.expect["status"] == "unknown" for c in history) or not (
                any(c.restore for c in history) or not b.state
            ):
                raise ValueError("sequence_incomplete")
            previous: datetime | None = None
            deadline: datetime | None = None
            seen: set[datetime] = set()
            # Order and restart of tool states are part of a sequence.
            memory = {}
            for item in history:
                now = instant(item.now)
                if previous and now < previous:
                    # An outage injects missing input into the current instant.
                    # Its standalone case can have an earlier clock.
                    if item.expect.get("reason") != "input_unavailable":
                        raise ValueError("unordered_sequence")
                    now = previous
                if deadline and deadline <= now:
                    if deadline in seen:
                        raise ValueError("duplicate_due")
                    seen.add(deadline)
                result = self.evaluate({**tests.defaults, **item.input}, item.settings, now, memory)
                deadline = instant(result["next_due"]) if result["next_due"] else None
                previous = now
        return list(cases)


def tool_refs(source: str) -> list[str]:
    """Tool versions a blueprint names itself."""
    return used(Blueprint.model_validate(parse_blueprint(source)))


def swaps(source: str) -> dict[str, str]:
    """Versions that stand in for others inside the tools of a blueprint."""
    return Blueprint.model_validate(parse_blueprint(source)).swap


@lru_cache(maxsize=32)
def compile_blueprint(source: str, library: tuple[tuple[str, str], ...] = ()) -> Program:
    return Program(Blueprint.model_validate(parse_blueprint(source)), dict(library))
