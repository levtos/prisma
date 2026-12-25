"""Tools made of tools: fixed versions, no circles, one memory per place.

A file names the versions it uses. Loading it alone only checks its own words; ``bind``
joins it with the exact sources, checks every connection and runs its examples.
"""

import copy
from collections.abc import Awaitable, Callable, Iterable, Mapping
from datetime import datetime
from functools import lru_cache
from typing import Any

from ..model import checksum, utc
from .blueprint_expression import needed, parse, refs, run, unit_of
from .document import Data, Name, Port, ToolStep, checked, instant, kept_state, wire
from .python_tool import PythonTool
from .steps import MISSING, Desk, Run, Steps
from .toolbox import (
    CLASSES,
    AnyTool,
    Reject,
    Tool,
    ToolHeader,
    checked_value,
    load_tool,
    plain,
    tool_key,
)

# Shovel, pickaxe, pocket knife: eight stages, and no more work than a large blueprint.
DEPTH, TOOLS, WEIGHT = 8, 32, 512
ROUNDS = 16

type Calculate = Callable[[PythonTool, Data, Data, datetime], Awaitable[Data]]
# A source with the sources of everything it uses. Plain text, so it can be a cache key.
type Parts = tuple[tuple[str, str, Any], ...]


class Composite(Tool, Steps, Desk):
    def __init__(self, header: ToolHeader, source: str) -> None:
        Desk.__init__(self)
        self.linked = False
        self.external = False
        self.weight = 0
        super().__init__(header, source)

    def _compile(self) -> None:
        header, spec = self.header, self.spec
        if header.requires != {"tool": 1}:
            raise ValueError("unsupported_interface")
        self.names = {"now", *header.inputs, *header.settings, *spec.keep}
        if (
            len(self.names) != 1 + len(header.inputs) + len(header.settings) + len(spec.keep)
            or self.names & spec.steps.keys()
        ):
            raise ValueError("duplicate_name")
        if header.outputs.keys() & {"status", "reason", "next_due", "path"}:
            raise ValueError("reserved_output")
        if not header.outputs.keys() <= spec.steps.keys():
            raise ValueError("output_mismatch")
        if (
            spec.remember.keys() - spec.keep.keys()
            or set(spec.remember.values()) - self.names - spec.steps.keys()
            or spec.wake not in (None, *spec.steps)
        ):
            raise ValueError("unknown_name")
        kept_state(spec.keep, {name: rule.initial for name, rule in spec.keep.items()})
        self.checks = [(parse(guard.require), guard.otherwise) for guard in spec.guards]
        if any(refs(tree) - self.names for tree, _ in self.checks):
            raise ValueError("unknown_name")
        self.uses = sorted({s.use for s in spec.steps.values() if isinstance(s, ToolStep)})

    @property
    def remembers(self) -> bool:
        return bool(self.spec.keep) or any(
            isinstance(tool, Tool) and tool.remembers for tool in self.tools.values()
        )

    def link(self, tools: Mapping[str, AnyTool]) -> Composite:
        """The same file together with the tools it names. The loaded file stays unchanged."""
        made = copy.copy(self)
        Desk.__init__(made)
        made.tools, made.linked = dict(tools), True
        ports = {**self.header.inputs, **self.header.settings, **self.header.outputs}
        units = {name: port.unit for name, port in ports.items()}
        for tree, _ in self.checks:
            unit_of(tree, units)
        made.arrange(self.spec.steps, self.names, units)
        used = [made.tools[s.use] for s in made.wiring.values() if isinstance(s, ToolStep)]
        made.weight = len(made.wiring) + sum(getattr(tool, "weight", 1) for tool in used)
        if made.weight > WEIGHT:
            raise ValueError("tool_size")
        made.external = any(
            isinstance(tool, PythonTool) or getattr(tool, "external", False) for tool in used
        )
        made.digest = checksum([self.digest, sorted((k, t.digest) for k, t in tools.items())])
        # Examples with a Python part need the separate process: see ``settle``.
        made.tested = [] if made.external else made.examples()
        return made

    def examples(self) -> list[str]:
        return super().examples() if self.linked else []

    def evaluate(self, inputs: Data, settings: Data, state: Data, now: datetime) -> Data:
        """Alone, as in an example: the state is the whole memory of this one use."""
        memory: Data = copy.deepcopy(state)
        run_ = Run(utc(now), memory, self)
        outcome = self.step(inputs, settings, run_, "")
        return {**outcome, "state": memory}

    def step(self, values: Data, settings: Data, run_: Run, place: str) -> Data:
        header, start = self.header, len(run_.due)
        if set(values) - set(header.inputs) or set(settings) - set(header.settings):
            raise ValueError("binding_mismatch")
        states = run_.memory.setdefault("tools", {})
        slot = f"{place}:composite"
        status, reason, outputs = "valid", None, {}
        try:
            env = self._begin(values, settings, states.get(slot, {}), run_.now)
            for tree, otherwise in self.checks:
                if any(env[name] is None for name in needed(tree)):
                    raise Reject(MISSING)
                if run(tree, env) is not True:
                    raise Reject(otherwise)
            if (stopped := self.perform(env, run_, place)) is not None:
                raise Reject(stopped)
            for name, port in header.outputs.items():
                if env[name] is None:
                    raise Reject(MISSING)
                outputs[name] = plain(checked_value(port, env[name]))
            if self.spec.wake and (moment := env[self.spec.wake]) is not None:
                run_.due.append(instant(moment))
            kept = {
                **states.get(slot, {}),
                **{name: self._keep(name, env[step]) for name, step in self.spec.remember.items()},
            }
            states[slot] = kept_state(self.spec.keep, kept)
        except Reject as refusal:
            status, reason, outputs = refusal.status, refusal.reason, {}
        except ArithmeticError, AttributeError, IndexError, KeyError, TypeError, ValueError:
            status, reason, outputs = "unknown", "evaluation_error", {}
        due = [moment for moment in run_.due[start:] if moment > run_.now]
        return {
            "status": status,
            "reason": reason,
            "next_due": wire(min(due)) if due else None,
            "path": reason or "valid",
            "outputs": outputs,
        }

    def _begin(self, values: Data, settings: Data, kept: Data, now: datetime) -> Data:
        env: Data = {"now": now}
        for name, port in self.header.inputs.items():
            if (value := values.get(name)) is None and port.required:
                raise Reject(MISSING)
            env[name] = None if value is None else checked_value(port, value)
        for name, setting in self.header.settings.items():
            env[name] = checked_value(setting, settings.get(name, setting.default))
        for name, rule in self.spec.keep.items():
            value = kept.get(name, rule.initial)
            env[name] = None if value is None else checked(_port(rule.type), value)
        return env

    def _keep(self, name: Name, value: Any) -> Any:
        return None if value is None else wire(checked(_port(self.spec.keep[name].type), value))


def _port(kind: Any) -> Port:
    return Port(type=kind, label="-", help="-")


def _load(header: ToolHeader, source: str) -> Composite:
    """A tool that names no others is complete at once; the rest waits for ``bind``."""
    tool = Composite(header, source)
    return tool if tool.uses else tool.link({})


CLASSES["composite"] = _load


def uses(source: str) -> list[str]:
    """Tool versions a tool file names."""
    tool = load_tool(source)
    return tool.uses if isinstance(tool, Composite) else []


def gather(
    names: Iterable[str],
    find: Callable[[str], str | None],
    swap: Mapping[str, str] | None = None,
) -> dict[str, str]:
    """The exact source of every tool below these names, each one once."""
    swap = swap or {}
    found: dict[str, str] = {}
    height: dict[str, int] = {}

    def visit(ref: str, trail: tuple[str, ...]) -> int:
        if ref in trail:
            raise ValueError("tool_cycle:" + ref)
        if ref in height:
            return height[ref]
        if (source := find(ref)) is None:
            raise ValueError("unknown_tool:" + ref)
        if tool_key(load_tool(source)) != ref:
            raise ValueError("tool_mismatch:" + ref)
        if len(trail) >= DEPTH:
            raise ValueError("tool_depth")
        found[ref] = source
        if len(found) > TOOLS:
            raise ValueError("tool_count")
        below = [visit(swap.get(name, name), (*trail, ref)) for name in uses(source)]
        height[ref] = 1 + max(below, default=0)
        return height[ref]

    if any(visit(ref, ()) > DEPTH for ref in names):
        raise ValueError("tool_depth")
    return found


@lru_cache(maxsize=256)
def _bound(source: str, parts: Parts) -> AnyTool:
    tool = load_tool(source)
    if not isinstance(tool, Composite):
        return tool
    return tool.link({ref: _bound(text, below) for ref, text, below in parts})


def bind(sources: Mapping[str, str], swap: Mapping[str, str] | None = None) -> dict[str, AnyTool]:
    """Join gathered sources. ``swap`` puts a newer version where a file names an older one."""
    swap = swap or {}
    known: dict[str, Parts] = {}

    def parts(ref: str) -> Parts:
        if ref not in known:
            known[ref] = tuple(
                (name, sources[swap.get(name, name)], parts(swap.get(name, name)))
                for name in uses(sources[ref])
            )
        return known[ref]

    return {ref: _bound(source, parts(ref)) for ref, source in sources.items()}


async def settle(desk: Desk, examples: Callable[[], list[str]], calculate: Calculate) -> list[str]:
    """Run examples with Python parts: ask, calculate, repeat until nothing is missing."""
    for _ in range(ROUNDS):
        desk.missing.clear()
        try:
            tested = examples()
        except ValueError:
            if not desk.missing:
                raise
            tested = []
        if not desk.missing:
            return tested
        for asked, request in list(desk.missing.items()):
            desk.computed[asked] = await calculate(*request)
    raise ValueError("operation_budget")


async def prove(tools: Iterable[AnyTool], calculate: Calculate) -> None:
    """Examples of composite tools with Python parts, before anything rests on them."""
    for tool in tools:
        if isinstance(tool, Composite) and tool.external and not tool.tested:
            try:
                tool.tested = await settle(tool, tool.examples, calculate)
            finally:
                tool.computed.clear()
                tool.missing.clear()
