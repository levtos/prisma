"""Named steps that use tools. Blueprints and composite tools share this one engine.

A run carries what belongs to the whole contract: its memory, the clock times it waits for
and the desk of the separate process. ``path`` names a step inside nested tools, so every
tool keeps its own memory no matter how deep it sits.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from fractions import Fraction
from typing import Any

from ..model import checksum
from .blueprint_expression import Tree, needed, ordered, parse, refs, run, unit_of
from .document import STRUCTURED, Data, Expression, ToolStep, instant, wire
from .python_tool import PythonTool, missing_input

MISSING = "input_unavailable"
PENDING = "calculation_pending"


class Desk:
    """Where Python steps ask and find their answers. Nothing is calculated here."""

    def __init__(self) -> None:
        self.computed: dict[str, Data] = {}
        self.missing: dict[str, tuple[PythonTool, Data, Data, datetime]] = {}


@dataclass
class Run:
    now: datetime
    memory: Data
    desk: Desk
    due: list[datetime] = field(default_factory=list)
    ran: set[str] = field(default_factory=set)
    trace: dict[str, Data] = field(default_factory=dict)


def tool_ref(tool: Any) -> str:
    return f"{tool.header.id}@{tool.header.version}"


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


class Steps:
    """``tools`` holds every tool under the name the file uses for it."""

    tools: dict[str, Any]
    wiring: Mapping[str, Expression | ToolStep]
    feeds: dict[str, dict[str, Tree]]
    steps: dict[str, Tree]

    def arrange(
        self,
        wiring: Mapping[str, Expression | ToolStep],
        names: set[str],
        units: dict[str, str | None],
    ) -> None:
        """Check every step and bring them into the order they depend on each other."""
        self.wiring, self.feeds = wiring, {}
        trees = {
            key: parse(step.expr) if isinstance(step, Expression) else self._wire(key, step, units)
            for key, step in wiring.items()
        }
        order = ordered({key: refs(tree) for key, tree in trees.items()}, set(names))
        self.steps = {key: trees[key] for key in order}
        for key, tree in self.steps.items():
            if key in self.feeds:
                tool = self.tools[wiring[key].use]  # type: ignore[union-attr]
                for slot, feed in self.feeds[key].items():
                    want = (tool.header.inputs.get(slot) or tool.header.settings[slot]).unit
                    if unit_of(feed, units) not in (None, want) and want is not None:
                        raise ValueError("unit_mismatch")
                continue
            inferred = unit_of(tree, units)
            if inferred is not None:
                if key in units and units[key] != inferred:
                    raise ValueError("unit_mismatch")
                units[key] = inferred

    def _wire(self, key: str, step: ToolStep, units: dict[str, str | None]) -> Tree:
        """Check one tool step. The result only names what the step depends on."""
        tool = self.tools[step.use]
        if not isinstance(tool, PythonTool) and not tool.kind.step:
            raise ValueError("not_a_step")
        ports, options = tool.header.inputs, tool.header.settings
        required = {name for name, port in ports.items() if getattr(port, "required", True)}
        # A setting takes a fixed value or, like an input, whatever the file calculates.
        fed = step.with_.keys() & options.keys()
        if (
            not required <= step.with_.keys() <= ports.keys() | options.keys()
            or step.take not in tool.header.outputs
            or step.settings.keys() - options.keys()
            or fed & step.settings.keys()
            or any(not isinstance(step.with_[name], str) for name in fed)
        ):
            raise ValueError(f"port_mismatch:{key}")
        found: set[str] = set()
        self.feeds[key] = {}
        for port, feed in step.with_.items():
            if isinstance(feed, str):
                self.feeds[key][port] = parse(feed)
                found |= refs(self.feeds[key][port])
            else:
                found |= set(feed if isinstance(feed, list) else feed.values())
        units[key] = tool.header.outputs[step.take].unit
        return ("tool", *(("ref", name) for name in sorted(found)))

    def perform(self, env: Data, run_: Run, path: str = "") -> str | None:
        """Fill ``env`` step by step. The result is the reason why it stopped, if it did."""
        for key, tree in self.steps.items():
            step = self.wiring[key]
            if isinstance(step, Expression):
                if any(env[name] is None for name in needed(tree)):
                    return MISSING
                env[key] = run(tree, env)
                continue
            place = f"{path}.{key}" if path else key
            outcome = self._use(key, step, env, run_, place)
            run_.trace[place] = {
                "tool": tool_ref(self.tools[step.use]),
                "status": outcome["status"],
                "reason": outcome["reason"],
                "path": outcome["path"],
            }
            if outcome["next_due"]:
                run_.due.append(instant(outcome["next_due"]))
            if outcome["status"] != "valid":
                return str(outcome["reason"])
            env[key] = self._value(step, outcome)
        return None

    def _use(self, key: str, step: ToolStep, env: Data, run_: Run, place: str) -> Data:
        tool = self.tools[step.use]
        values: Data = {}
        for port, feed in step.with_.items():
            if isinstance(feed, str):
                tree = self.feeds[key][port]
                missing = tree[0] != "ref" and any(env[name] is None for name in needed(tree))
                values[port] = None if missing else wire(run(tree, env))
            elif isinstance(feed, dict):
                record = {part: wire(env[name]) for part, name in feed.items()}
                values[port] = None if None in record.values() else record
            else:
                values[port] = [
                    {
                        "id": name,
                        "value": wire(env[name]),
                        "quality": "unusable" if env[name] is None else "healthy",
                        "at": wire(run_.now),
                    }
                    for name in feed
                ]
        settings = dict(step.settings)
        for name in tool.header.settings.keys() & values.keys():
            settings[name] = values.pop(name)
            if settings[name] is None:  # never quietly the default instead
                outcome = {"status": "unknown", "reason": MISSING, "path": MISSING}
                return {**outcome, "next_due": None, "outputs": {}}
        values = {port: value for port, value in values.items() if value is not None}
        # A state belongs to its step and kind: another kind of tool starts afresh.
        run_.ran.add(f"{place}:{tool.header.category}")
        if isinstance(tool, PythonTool):
            return self._external(tool, values, settings, run_, place)
        done: Data = tool.step(values, settings, run_, place)
        return done

    def _external(
        self, tool: PythonTool, values: Data, settings: Data, run_: Run, place: str
    ) -> Data:
        """Never calculates here: take the answer for exactly these inputs or ask for it."""
        idle: Data = {"next_due": None, "outputs": {}}
        memory = run_.memory
        if missing_input(tool, python_inputs(tool, values, run_.now)) is not None:
            return {**idle, "status": "unknown", "reason": MISSING, "path": "python"}
        digest = checksum([tool.digest, values, settings])
        stored = memory.get("results", {}).get(place, {})
        # Examples run at different times, and a tool may read the clock.
        asked = f"{digest}@{wire(run_.now)}"
        reply = run_.desk.computed.get(asked) or (
            stored.get("reply") if stored.get("digest") == digest else None
        )
        requests = memory.setdefault("requests", {})
        if reply and reply.get("next_due") and instant(reply["next_due"]) <= run_.now:
            reply = None
        if reply is None:
            requests[place] = {
                "tool": tool_ref(tool),
                "digest": digest,
                "inputs": values,
                "settings": settings,
            }
            run_.desk.missing[asked] = tool, values, settings, run_.now
            return {**idle, "status": "unknown", "reason": PENDING, "path": "pending"}
        requests.pop(place, None)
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
        if kind in STRUCTURED:
            return value
        if kind in ("integer", "number"):
            return Fraction(str(value))
        return instant(value) if kind == "instant" else value

    def places(self, path: str = "") -> dict[str, Any]:
        """Every tool below these steps under the slot of its memory."""
        found: dict[str, Any] = {}
        for key, step in self.wiring.items():
            if isinstance(step, ToolStep):
                tool, place = self.tools[step.use], f"{path}.{key}" if path else key
                found[f"{place}:{tool.header.category}"] = tool
                if isinstance(tool, Steps):
                    found |= tool.places(place)
        return found
