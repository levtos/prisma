"""Version 1 declarative blueprint compiler and pure evaluation."""

import json
import re
from datetime import datetime
from fractions import Fraction
from functools import lru_cache
from typing import Annotated, Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field
from yaml.events import (
    AliasEvent,
    MappingEndEvent,
    MappingStartEvent,
    ScalarEvent,
    SequenceEndEvent,
    SequenceStartEvent,
)

from ..model import canonical, utc
from .blueprint_expression import Tree, parse, refs, run

type Name = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]{0,63}$")]
type Data = dict[str, Any]


def parse_blueprint(source: str) -> Data:
    if type(source) is not str or len(source.encode()) > 1048576:
        raise ValueError("file_size")
    try:
        # Event reader, never construct tagged objects or resolve YAML 1.1 scalars.
        stack: list[Any] = [[]]
        keys: list[str | None] = [None]
        for index, e in enumerate(yaml.parse(source, Loader=yaml.BaseLoader)):
            if index > 16384 or len(stack) > 33:
                raise ValueError("structure_limit")
            if isinstance(e, AliasEvent) or getattr(e, "anchor", None) or getattr(e, "tag", None):
                raise ValueError("unsafe_yaml")
            if isinstance(e, (MappingEndEvent, SequenceEndEvent)):
                stack.pop()
                keys.pop()
                continue
            if not isinstance(e, (MappingStartEvent, SequenceStartEvent, ScalarEvent)):
                continue
            val: Any
            if isinstance(e, ScalarEvent):
                val = e.value
                if e.style is None:
                    if not val:
                        raise ValueError("empty_scalar")
                    if val in ("true", "false", "null") or re.fullmatch(
                        r"-?(?:0|[1-9]\d*)(?:\.\d+)?(?:[eE][+-]?\d+)?", val
                    ):
                        val = json.loads(val)
                    elif re.match(r"[+.-]?\d|^[.](?:nan|inf)$", val, re.I):
                        raise ValueError("ambiguous_scalar")
            else:
                val = {} if isinstance(e, MappingStartEvent) else []
            parent = stack[-1]
            if isinstance(parent, dict):
                if keys[-1] is None:
                    if not isinstance(val, str) or val in parent or val == "<<":
                        raise ValueError("invalid_key")
                    keys[-1] = val
                    continue
                parent[keys[-1]] = val
                keys[-1] = None
            else:
                if len(parent) >= 1024:
                    raise ValueError("list_limit")
                parent.append(val)
            if isinstance(val, (list, dict)):
                stack.append(val)
                keys.append(None)
        if len(stack[0]) != 1 or not isinstance(stack[0][0], dict):
            raise ValueError("single_document")
        obj: Data = stack[0][0]
        canonical(obj)
        return obj
    except (yaml.YAMLError, RecursionError) as exc:
        raise ValueError("invalid_yaml") from exc


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)


class Text(Strict):
    name: str = Field(min_length=1)
    description: str = Field(min_length=1)
    help: str = Field(min_length=1)
    diagnosis: str = Field(min_length=1)
    unavailable: str = Field(min_length=1)


class Port(Strict):
    type: Literal["integer", "number", "instant", "text", "boolean"]
    label: str = Field(min_length=1)
    help: str = Field(min_length=1)
    minimum: float | None = None
    maximum: float | None = None
    unit: str | None = None
    range: Literal["(now,end]"] | None = None


class Input(Port):
    required: Literal[True]
    quality: Literal["valid"]


class Setting(Port):
    default: Any


class Memory(Strict):
    type: Literal["integer"]
    minimum: int
    maximum: int
    initial: None
    write_on_valid: Name
    use: Literal["diagnosis"]
    restore: Literal["compatible_only"]
    reset: Literal["interval_changed"]


class Guard(Strict):
    require: str
    otherwise: Name


class Expression(Strict):
    expr: str


class Compute(Strict):
    missing: dict[str, str]
    guards: list[Guard] = Field(max_length=32)
    steps: dict[Name, Expression] = Field(min_length=1, max_length=128)
    returns: list[Name] = Field(alias="return")


class Schedule(Strict):
    on: list[Literal["input_change", "settings_change", "start_up"]] = Field(default_factory=list)
    next: Name | None = None
    before_interval: Name | None = None
    on_missing_or_expired: Literal["wait_for_input"] | None = None
    on_invalid: Literal["wait_for_input"] | None = None


class Case(Strict):
    case: Name
    now: str
    input: Data = Field(default_factory=dict)
    restore: Data = Field(default_factory=dict)
    expect: Data = Field(min_length=1)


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
    inputs: dict[Name, Input] = Field(min_length=1, max_length=32)
    settings: dict[Name, Setting] = Field(max_length=32)
    outputs: dict[Name, Port] = Field(min_length=1, max_length=32)
    requires: dict[Name, int]
    cost: Literal["small"]
    compute: Compute
    state: dict[Name, Memory] = Field(max_length=16)
    schedule: Schedule
    tests: Tests


def instant(value: Any) -> datetime:
    if isinstance(value, datetime):
        return utc(value)
    if not isinstance(value, str):
        raise ValueError("invalid_instant")
    return utc(datetime.fromisoformat(value))


def checked(port: Port, value: Any) -> Any:
    if port.type == "instant":
        return instant(value)
    if port.type == "boolean" and type(value) is bool:
        return value
    if port.type == "text" and isinstance(value, str) and len(value) <= 4096:
        return value
    if port.type in ("integer", "number") and type(value) in (int, float, Fraction):
        number = Fraction(str(value))
        if (
            port.type == "integer"
            and number.denominator != 1
            or port.minimum is not None
            and number < port.minimum
            or port.maximum is not None
            and number > port.maximum
            or abs(number) > 2**53 - 1
        ):
            raise ValueError("invalid_range")
        return number
    raise ValueError("invalid_type")


def wire(value: Any) -> Any:
    if isinstance(value, datetime):
        return value.isoformat().replace("+00:00", "Z")
    if isinstance(value, Fraction):
        return int(value) if value.denominator == 1 else float(value)
    return value


class Program:
    def __init__(self, b: Blueprint) -> None:
        self.spec = b
        c = b.compute
        if b.requires != {"formula": 1} or c.missing != {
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
        for port in [*b.inputs.values(), *b.settings.values(), *b.outputs.values()]:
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
        self.guards = [(parse(g.require), g.otherwise) for g in c.guards]
        if any(refs(t) - names for t, _ in self.guards):
            raise ValueError("unknown_name")
        steps = {k: parse(v.expr) for k, v in c.steps.items()}
        self.steps: dict[str, Tree] = {}
        while steps:
            ready = sorted(k for k, t in steps.items() if refs(t) <= names)
            if not ready:
                raise ValueError("cycle_or_unknown_name")
            for key in ready:
                self.steps[key] = steps.pop(key)
                names.add(key)
        units = {k: v.unit for k, v in {**b.inputs, **b.settings, **b.outputs}.items()}

        def unit(tree: Tree) -> str | None:
            op = tree[0]
            if op == "ref":
                return units.get(tree[1])
            if op == "literal":
                return None
            args = [unit(t) for t in tree[1:]]
            kinds = set(args) - {None}
            if len(kinds) > 1 and op in {"+", "-", "<", "<=", ">", ">=", "==", "!=", "select"}:
                raise ValueError("unit_mismatch")
            if op in {"+", "-", "neg", "round", "floor"}:
                return args[0]
            return None

        for guard, _ in self.guards:
            unit(guard)
        for key, tree in self.steps.items():
            inferred = unit(tree)
            if inferred is not None:
                if key in units and units[key] != inferred:
                    raise ValueError("unit_mismatch")
                units[key] = inferred
        for field in re.findall(r"{([^{}]*)}", b.text.diagnosis):
            if field not in names:
                raise ValueError("invalid_placeholder")

        def size(tree: Tree) -> int:
            return 1 if tree[0] in ("ref", "literal") else 1 + sum(size(t) for t in tree[1:])

        self.cost = sum(size(t) for t, _ in self.guards) + sum(size(t) for t in self.steps.values())
        if (
            self.cost
            * (len(b.tests.cases) + sum(len(sequence.run) for sequence in b.tests.sequences))
            > 100000
        ):
            raise ValueError("operation_budget")
        self.tested = self.examples()

    def evaluate(self, inputs: Data, settings: Data, now: datetime) -> Data:
        b = self.spec
        now = utc(now)
        env: Data = {"now": now}
        failure: Data = {"status": "unknown", "next_due": None}
        if settings.keys() - b.settings.keys():
            raise ValueError("unknown_setting")
        if any(inputs.get(k) is None for k in b.inputs):
            return {**failure, **b.compute.missing}
        for k, port in b.inputs.items():
            env[k] = checked(port, inputs[k])
        for k, p in b.settings.items():
            env[k] = checked(p, settings.get(k, p.default))
        try:
            for tree, reason in self.guards:
                if run(tree, env) is not True:
                    before = b.schedule.before_interval
                    if before and env[before] > now:
                        failure["next_due"] = wire(env[before])
                    return {**failure, "reason": reason}
            for k, tree in self.steps.items():
                env[k] = run(tree, env)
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
            return result
        except (ArithmeticError, KeyError, TypeError) as exc:
            raise ValueError("evaluation_error") from exc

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
            "steps": {k: v.expr for k, v in self.spec.compute.steps.items() if k in needed},
            "guards": [g.model_dump() for g in self.spec.compute.guards],
            "schedule": self.spec.schedule.model_dump(),
            "settings": {k: v for k, v in settings.items() if k in needed},
            "inputs": {
                k: v.model_dump(exclude={"label", "help"}) for k, v in self.spec.inputs.items()
            },
        }

    def examples(self) -> list[str]:
        b = self.spec
        tests = b.tests
        cases = {c.case: c for c in tests.cases}
        if len(cases) != len(tests.cases):
            raise ValueError("duplicate_case")
        if b.state and (not tests.sequences or not any(c.restore for c in cases.values())):
            raise ValueError("sequence_required")
        valid = 0
        for c in cases.values():
            if c.restore.keys() - b.state.keys():
                raise ValueError("invalid_restore")
            result = self.evaluate({**tests.defaults, **c.input}, {}, instant(c.now))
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
            if not any(c.expect["status"] == "unknown" for c in history) or not any(
                c.restore for c in history
            ):
                raise ValueError("sequence_incomplete")
            previous: datetime | None = None
            deadline: datetime | None = None
            seen: set[datetime] = set()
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
                result = self.evaluate({**tests.defaults, **item.input}, {}, now)
                deadline = instant(result["next_due"]) if result["next_due"] else None
                previous = now
        return list(cases)


@lru_cache(maxsize=32)
def compile_blueprint(source: str) -> Program:
    return Program(Blueprint.model_validate(parse_blueprint(source)))
