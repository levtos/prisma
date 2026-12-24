"""Version 1 declarative blueprint compiler and pure evaluation."""

import json
import re
from collections.abc import Awaitable, Callable, Mapping
from datetime import datetime
from fractions import Fraction
from functools import lru_cache
from typing import Any, Literal

from pydantic import Field

from ..model import canonical, checksum, utc
from ..value_origin import OriginDeclaration
from . import blueprint_evidence
from .blueprint_expression import Tree, ordered, parse, refs, run, unit_of
from .document import (
    Data,
    Input,
    Memory,
    Name,
    Port,
    Schedule,
    Setting,
    Strict,
    Text,
    checked,
    instant,
    parse_blueprint,
    wire,
)
from .python_tool import PythonTool, missing_input
from .toolbox import AnyTool, Scalar, Tool, after_gap, category, load_tool, tool_key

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

REF = r"^[a-z][a-z0-9_]{0,63}@[1-9]\d{0,9}$"
# A list collects named values as members, a mapping builds one record.
type Feed = str | list[Name] | dict[Name, Name]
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


class Guard(Strict):
    require: str
    otherwise: Name


class Expression(Strict):
    expr: str


class ToolStep(Strict):
    use: str = Field(pattern=REF)
    take: Name
    with_: dict[Name, Feed] = Field(alias="with", max_length=32)
    settings: dict[Name, Scalar] = Field(default_factory=dict, max_length=32)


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
    inputs: dict[Name, Source] = Field(min_length=1, max_length=32)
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
    # Set by Prisma when contracts move to other tool versions than the file names.
    variant: str | None = Field(default=None, pattern=r"^[0-9a-f]{8}$")


def used(spec: Blueprint) -> list[str]:
    steps = [s.use for s in spec.compute.steps.values() if isinstance(s, ToolStep)]
    return sorted({*steps, *(item.use for item in spec.attach)})


class Program:
    def __init__(self, b: Blueprint, library: Mapping[str, str]) -> None:
        self.tools: dict[str, AnyTool] = {}
        sources: dict[str, str] = {}
        for ref in used(b):
            source = b.lock.get(ref) or library.get(ref)
            if source is None:
                raise ValueError("unknown_tool:" + ref)
            tool = load_tool(source)
            if tool_key(tool) != ref:
                raise ValueError("tool_mismatch:" + ref)
            self.tools[ref], sources[ref] = tool, source
        if b.lock.keys() - sources.keys():
            raise ValueError("unused_tool")
        if sources:
            b = b.model_copy(update={"lock": sources})
        self.spec = b
        c = b.compute
        needed = {"formula": 1, **({"tool": 1} if sources else {})}
        if b.requires != needed or c.missing != {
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
            checked(p, p.default)
        ports = [*b.inputs.values(), *b.outputs.values()]
        if b.evidence:
            # The contract types built into 1.3.0 set their readings no limits either.
            ports = [p for p in ports if (p.minimum, p.maximum) != (None, None)]
        for port in [*ports, *b.settings.values()]:
            if port.type in ("integer", "number") and (
                port.minimum is None or port.maximum is None or port.minimum > port.maximum
            ):
                raise ValueError("bounds_required")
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
        elif self.remembers() or any(
            isinstance(tool, PythonTool) and tool.header.state for tool in self.tools.values()
        ):
            # Counters, sums, events and ordered steps would lose what is skipped.
            raise ValueError("pace_remembers")
        self.guards = [(parse(g.require), g.otherwise) for g in c.guards]
        if any(refs(t) - names for t, _ in self.guards):
            raise ValueError("unknown_name")
        units = {k: v.unit for k, v in {**b.inputs, **b.settings, **b.outputs}.items()}
        trees: dict[str, Tree] = {}
        self.feeds: dict[str, dict[str, Tree]] = {}
        for key, step in c.steps.items():
            trees[key] = (
                parse(step.expr) if isinstance(step, Expression) else self._wire(key, step, units)
            )
        self.steps: dict[str, Tree] = {
            key: trees[key] for key in ordered({k: refs(t) for k, t in trees.items()}, set(names))
        }
        names |= self.steps.keys()
        for guard, _ in self.guards:
            unit_of(guard, units)
        for key, tree in self.steps.items():
            if key in self.feeds:
                tool = self.tools[c.steps[key].use]  # type: ignore[union-attr]
                for slot, feed in self.feeds[key].items():
                    want = tool.header.inputs[slot].unit
                    if unit_of(feed, units) not in (None, want) and want is not None:
                        raise ValueError("unit_mismatch")
                continue
            inferred = unit_of(tree, units)
            if inferred is not None:
                if key in units and units[key] != inferred:
                    raise ValueError("unit_mismatch")
                units[key] = inferred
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
            + 50 * len(self.feeds)
        )
        if (
            self.cost
            * (len(b.tests.cases) + sum(len(sequence.run) for sequence in b.tests.sequences))
            > 100000
        ):
            raise ValueError("operation_budget")
        # Python results come from the separate process: see ``verify``.
        self.computed: dict[str, Data] = {}
        self.missing: dict[str, tuple[PythonTool, Data, Data]] = {}
        self.external = any(isinstance(tool, PythonTool) for tool in self.tools.values())
        self.tested: list[str] = [] if self.external else self.examples()

    def _wire(self, key: str, step: ToolStep, units: dict[str, str | None]) -> Tree:
        """Check one tool step. The result only names what the step depends on."""
        tool = self.tools[step.use]
        if isinstance(tool, Tool) and not tool.kind.step:
            raise ValueError("not_a_step")
        ports = tool.header.inputs
        required = {name for name, port in ports.items() if getattr(port, "required", True)}
        if not required <= step.with_.keys() <= ports.keys():
            raise ValueError("port_mismatch")
        if (
            step.take not in tool.header.outputs
            or step.settings.keys() - tool.header.settings.keys()
        ):
            raise ValueError("port_mismatch")
        needed: set[str] = set()
        self.feeds[key] = {}
        for port, feed in step.with_.items():
            if isinstance(feed, str):
                self.feeds[key][port] = parse(feed)
                needed |= refs(self.feeds[key][port])
            else:
                needed |= set(feed if isinstance(feed, list) else feed.values())
        units[key] = tool.header.outputs[step.take].unit
        return ("tool", *(("ref", name) for name in sorted(needed)))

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
        self, inputs: Data, settings: Data, now: datetime, memory: Data | None = None
    ) -> Data:
        """``memory`` carries tool states, findings and results; it is updated in place."""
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
        due: list[datetime] = []
        extra: Data = {}
        ran: set[str] = set()

        def close(result: Data) -> Data:
            if result["status"] != "valid" and result.get("reason") != "calculation_pending":
                # Tools that did not run this time must not count the gap as time.
                states = memory.get("tools", {})
                for key in states.keys() - ran:
                    states[key] = after_gap(states[key])
            if moments := [m for m in due if m > now]:
                if result["next_due"]:
                    moments.append(instant(result["next_due"]))
                result["next_due"] = wire(min(moments))
            return {**result, **extra}

        if findings := self._watch(inputs, now, memory, due):
            extra["findings"] = findings
        if any(inputs.get(k) is None for k, port in b.inputs.items() if port.required):
            return close({**failure, **b.compute.missing})
        for k, port in b.inputs.items():
            env[k] = None if inputs.get(k) is None else checked(port, inputs[k])
        for k, p in b.settings.items():
            env[k] = checked(p, settings.get(k, p.default))
        try:
            for tree, reason in self.guards:
                if any(env[name] is None for name in refs(tree)):
                    return close({**failure, **b.compute.missing})
                if run(tree, env) is not True:
                    before = b.schedule.before_interval
                    if before and env[before] > now:
                        failure["next_due"] = wire(env[before])
                    return close({**failure, "reason": reason})
            for k, tree in self.steps.items():
                step = b.compute.steps[k]
                if isinstance(step, Expression):
                    if any(env[name] is None for name in refs(tree)):
                        return close({**failure, **b.compute.missing})
                    env[k] = run(tree, env)
                    continue
                outcome = self._use(k, step, env, memory, now)
                ran.add(f"{k}:{category(self.tools[step.use])}")
                extra.setdefault("trace", {})[k] = {
                    "tool": step.use,
                    "status": outcome["status"],
                    "reason": outcome["reason"],
                    "path": outcome["path"],
                }
                if outcome["next_due"]:
                    due.append(instant(outcome["next_due"]))
                if outcome["status"] != "valid":
                    return close({**failure, "reason": outcome["reason"]})
                env[k] = self._value(step, outcome)
            result: Data = {"status": "valid", "next_due": None}
            for k, out in b.outputs.items():
                value = checked(out, env[k])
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

    def _use(self, key: str, step: ToolStep, env: Data, memory: Data, now: datetime) -> Data:
        tool = self.tools[step.use]
        values: Data = {}
        for port, feed in step.with_.items():
            if isinstance(feed, str):
                values[port] = wire(run(self.feeds[key][port], env))
            elif isinstance(feed, dict):
                record = {part: wire(env[name]) for part, name in feed.items()}
                values[port] = None if None in record.values() else record
            else:
                values[port] = [
                    {
                        "id": name,
                        "value": wire(env[name]),
                        "quality": "unusable" if env[name] is None else "healthy",
                        "at": wire(now),
                    }
                    for name in feed
                ]
        values = {port: value for port, value in values.items() if value is not None}
        if isinstance(tool, PythonTool):
            return self._external(key, step, tool, values, memory, now)
        # A state belongs to its step and kind: another kind of tool starts afresh.
        slot = f"{key}:{category(tool)}"
        states = memory.setdefault("tools", {})
        outcome = tool.evaluate(values, step.settings, states.get(slot, {}), now)
        states[slot] = outcome.pop("state")
        return outcome

    def _external(
        self,
        key: str,
        step: ToolStep,
        tool: PythonTool,
        values: Data,
        memory: Data,
        now: datetime,
    ) -> Data:
        """Never calculates here: take the answer for exactly these inputs or ask for it."""
        idle: Data = {"next_due": None, "outputs": {}}
        if missing_input(tool, python_inputs(tool, values, now)) is not None:
            return {**idle, "status": "unknown", "reason": "input_unavailable", "path": "python"}
        digest = checksum([tool.digest, values, step.settings])
        stored = memory.get("results", {}).get(key, {})
        reply = self.computed.get(digest) or (
            stored.get("reply") if stored.get("digest") == digest else None
        )
        requests = memory.setdefault("requests", {})
        if reply and reply.get("next_due") and instant(reply["next_due"]) <= now:
            reply = None
        if reply is None:
            requests[key] = {
                "tool": step.use,
                "digest": digest,
                "inputs": values,
                "settings": step.settings,
            }
            self.missing[digest] = tool, values, step.settings
            return {**idle, "status": "unknown", "reason": "calculation_pending", "path": "pending"}
        requests.pop(key, None)
        return {
            "status": reply["status"],
            "reason": reply.get("reason"),
            "next_due": reply.get("next_due"),
            "outputs": reply.get("outputs", {}),
            "path": "python",
        }

    def _value(self, step: ToolStep, outcome: Data) -> Any:
        """A tool result re-enters the expression domain with its declared type."""
        value = outcome["outputs"].get(step.take)
        kind = self.tools[step.use].header.outputs[step.take].type
        if value is None:
            raise ValueError("evaluation_error")
        if kind in ("integer", "number"):
            return Fraction(str(value))
        return instant(value) if kind == "instant" else value

    async def verify(self, calculate: Callable[[PythonTool, Data, Data], Awaitable[Data]]) -> None:
        """Run the examples of a blueprint with Python steps through the executor."""
        for _ in range(16):
            self.missing.clear()
            try:
                self.tested = self.examples()
            except ValueError:
                if not self.missing:
                    raise
            if not self.missing:
                return
            for digest, (tool, values, settings) in list(self.missing.items()):
                self.computed[digest] = await calculate(tool, values, settings)
        raise ValueError("operation_budget")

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
        tools = [
            self.tools[step.use]
            for step in self.spec.compute.steps.values()
            if isinstance(step, ToolStep)
        ]
        return any(isinstance(tool, Tool) and tool.kind.stateful for tool in tools)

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
            found[f"{key}:{category(tool)}"] = {
                "rules": tool.digest
                if isinstance(tool, PythonTool)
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
            del found[f"{key}:{category(tool)}"]["feeds"]["use"]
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
            result = self.evaluate({**tests.defaults, **c.input}, {}, instant(c.now), memory)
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
                result = self.evaluate({**tests.defaults, **item.input}, {}, now, memory)
                deadline = instant(result["next_due"]) if result["next_due"] else None
                previous = now
        return list(cases)


def python_inputs(tool: PythonTool, values: Data, now: datetime) -> Data:
    return {
        name: {
            "status": "unknown" if values.get(name) is None else "valid",
            "quality": "healthy",
            "reason": None,
            **({} if values.get(name) is None else {"value": values[name]}),
            "observed_at": wire(now),
            "received_at": wire(now),
            "evidence_ids": ["blueprint"],
            "sequence": 1,
        }
        for name in tool.header.inputs
    }


def tool_refs(source: str) -> list[str]:
    """Tool versions a blueprint file names, before anything is compiled."""
    return used(Blueprint.model_validate(parse_blueprint(source)))


@lru_cache(maxsize=32)
def compile_blueprint(source: str, library: tuple[tuple[str, str], ...] = ()) -> Program:
    return Program(Blueprint.model_validate(parse_blueprint(source)), dict(library))
