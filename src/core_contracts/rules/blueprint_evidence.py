"""Blueprints whose answers carry the evidence of the inputs that decided them.

Without ``evidence: tracked`` a blueprint accepts only current values and explains a gap in
its own words. A tracked one keeps status, quality, reasons and origin of its inputs, as the
built-in contract types do. It remembers nothing and reads no clock.
"""

from collections.abc import Mapping
from datetime import datetime
from fractions import Fraction
from math import isfinite
from typing import TYPE_CHECKING, Any

from ..quality import FieldValue, ReasonCode, derive, unknown
from .blueprint_expression import Tree, run
from .document import STRUCTURED, Data, Port, wire
from .toolbox import category

if TYPE_CHECKING:
    from .blueprint import Program

type Fields = dict[str, FieldValue]

# Tools that only calculate: nothing remembered, nothing due.
CALCULATING = frozenset({"calculation", "formula"})


def check(program: Program) -> None:
    """What a tracked blueprint must not use; everything else is checked as usual."""
    b = program.spec
    ports = [*b.inputs.values(), *b.settings.values(), *b.outputs.values()]
    if (
        b.state
        or b.compute.guards
        or b.schedule.next
        or b.schedule.before_interval
        or program.attached("problem")
        or any(port.type == "instant" or port.type in STRUCTURED for port in ports)
    ):
        raise ValueError("evidence_unsupported")
    for step in b.compute.steps.values():
        if (ref := getattr(step, "use", None)) is None:
            continue
        if category(program.tools[ref]) not in CALCULATING or not all(
            isinstance(feed, str)
            for feed in step.with_.values()  # type: ignore[union-attr]
        ):
            raise ValueError("evidence_unsupported")


def plain(value: Any) -> FieldValue:
    return FieldValue(status="valid", value=value, quality="healthy")


def accepted(port: Port, value: Any) -> bool:
    if port.type in ("integer", "number"):
        return (
            type(value) in (int, float)
            and isfinite(value)
            and (port.type == "number" or value % 1 == 0)
            and (port.minimum is None or value >= port.minimum)
            and (port.maximum is None or value <= port.maximum)
        )
    return type(value) is bool if port.type == "boolean" else isinstance(value, str)


def _operands(tree: Tree, op: str) -> list[Tree]:
    """``a and b and c`` is one question with three parts, not two nested ones."""
    if tree[0] != op:
        return [tree]
    return [part for child in tree[1:] for part in _operands(child, op)]


def _expression(tree: Tree, env: Fields, now: datetime) -> FieldValue:
    op = tree[0]
    if op == "ref":
        return env[tree[1]]
    if op == "literal":
        return plain(wire(tree[1]))
    if op in ("and", "or"):
        parts = [_expression(part, env, now) for part in _operands(tree, op)]
        if any(part.usable(now) and type(part.value) is not bool for part in parts):
            raise ValueError("boolean_required")
        for part in parts:
            # One known "no" decides "and", one known "yes" decides "or", gaps or not.
            if part.usable(now) and part.value is (op == "or"):
                return derive(part.value, [part], now)
        return derive(op == "and", parts, now)
    args = [_expression(child, env, now) for child in tree[1:]]
    if op == "select":
        if not args[0].usable(now):
            return derive(None, [args[0]], now)
        if type(args[0].value) is not bool:
            raise ValueError("boolean_required")
        chosen = args[1] if args[0].value else args[2]
        return derive(chosen.value, [args[0], chosen], now)
    # A fixed word or number in the file is no evidence of its own.
    sources = [arg for arg, child in zip(args, tree[1:], strict=True) if child[0] != "literal"]
    if any(not source.usable(now) for source in sources):
        return derive(None, sources, now)
    values = [
        ("literal", Fraction(str(arg.value)) if type(arg.value) in (int, float) else arg.value)
        for arg in args
    ]
    return derive(wire(run((op, *values), {})), sources, now)


def answers(
    program: Program, inputs: Mapping[str, FieldValue], settings: Data, now: datetime
) -> Fields:
    """One answer per output. A gap in one of them leaves the others alone."""
    b = program.spec
    env: Fields = {}
    for name, port in b.inputs.items():
        field = inputs.get(name) or unknown(ReasonCode.INPUT_ABSENT, name, now)
        if field.usable(now) and not accepted(port, field.value):
            field = unknown(ReasonCode.INVALID_VALUE, name, now)
        env[name] = field
    for name, setting in b.settings.items():
        value = settings.get(name, setting.default)
        if not accepted(setting, value):
            raise ValueError("invalid_range")
        env[name] = plain(value)
    for key, tree in program.steps.items():
        step = b.compute.steps[key]
        if key not in program.feeds:
            env[key] = _expression(tree, env, now)
            continue
        feeds = {port: _expression(feed, env, now) for port, feed in program.feeds[key].items()}
        sources = list(feeds.values())
        if any(not source.usable(now) for source in sources):
            env[key] = derive(None, sources, now)
            continue
        outcome = program.tools[step.use].evaluate(  # type: ignore[union-attr]
            {port: field.value for port, field in feeds.items()},
            step.settings,  # type: ignore[union-attr]
            {},
            now,
        )
        if outcome["status"] != "valid":
            raise ValueError(outcome["reason"])
        env[key] = derive(outcome["outputs"][step.take], sources, now)  # type: ignore[union-attr]
    for name, out in b.outputs.items():
        if env[name].usable(now) and not accepted(out, env[name].value):
            raise ValueError("invalid_range")
    return {name: env[name] for name in b.outputs}


def summary(program: Program, inputs: Data, settings: Data, now: datetime) -> Data:
    """The plain form for examples and previews: known values in, one status out."""
    fields = answers(
        program, {k: plain(v) for k, v in inputs.items() if v is not None}, settings, now
    )
    open_ = next((field for field in fields.values() if not field.usable(now)), None)
    if open_:
        return {"status": "unknown", "reason": open_.reasons[0].code.value, "next_due": None}
    return {"status": "valid", "next_due": None, **{k: v.value for k, v in fields.items()}}
