"""One declarative rule per output, one shared computation per evaluation."""

import json
from collections.abc import Callable, Iterable, Mapping
from datetime import datetime, timedelta
from typing import Any

from . import declarative_models as dm
from . import slots
from .evidence import Observation
from .model import canonical, checksum
from .quality import FieldValue, ReasonCode, derive, unknown
from .rules import blueprint_evidence
from .rules.blueprint import Data, Port, Program, compile_blueprint, instant, wire
from .rules.python_tool import EPOCH
from .rules.steps import PENDING
from .schema import FieldSchema

# How long the last answer still counts while its successor is being calculated.
WAITING = timedelta(seconds=30)

# Characters of a list or record that travel with an explanation.
EXPLAINED = 4096

type Lookup = Callable[[Iterable[str]], list[Observation]]


def port_schema(port: Port) -> Data:
    return {
        "type": {
            "integer": "number",
            "boolean": "bool",
            "instant": "timestamp",
            "list": "object",
            "event": "object",
        }.get(port.type, port.type),
        "required": getattr(port, "required", True),
        "physical_state": False,
        "unit": port.unit,
    }


def definition(program: Program) -> dm.DeclarativeDefinition:
    b = program.spec
    return dm.DeclarativeDefinition.model_validate(
        {
            "type_id": "blueprint." + b.id + ("." + b.variant if b.variant else ""),
            "type_version": b.version,
            "language_version": 8,
            "blueprint": canonical(b.model_dump(mode="json", by_alias=True, exclude_unset=True)),
            "display_name": b.text.name,
            "description": b.text.description,
            "inputs": [
                {
                    "name": k,
                    "schema": port_schema(p),
                    **({"event": True} if p.type == "event" else {}),
                }
                for k, p in sorted(b.inputs.items())
            ],
            "schema": {
                "fields": {k: port_schema(v) for k, v in b.outputs.items()},
                "available_projection": sorted(b.outputs),
                "fixture": b.fixture,
            },
            "outputs": {
                k: {
                    "op": "blueprint_output",
                    "field": k,
                    **({"evidence": b.evidence} if b.evidence else {}),
                }
                for k in b.outputs
            },
            "output_origins": {k: v.origin for k, v in b.outputs.items() if v.origin},
            "parameter_schema": {
                k: {
                    "schema": port_schema(v),
                    "label": v.label,
                    "description": v.help,
                    "minimum": v.minimum,
                    "maximum": v.maximum,
                    "default": v.default,
                }
                for k, v in b.settings.items()
            },
        }
    )


def check(
    rule: dm.BlueprintOutput,
    spec: dm.DeclarativeDefinition,
    inputs: Any,
    args: Any,
    require: Any,
    scalar: Any,
) -> FieldSchema:
    if not spec.blueprint:
        raise ValueError("blueprint_required")
    program = compile_blueprint(spec.blueprint)
    if definition(program) != spec or rule.field not in program.spec.outputs:
        raise ValueError("blueprint_manifest_mismatch")
    return spec.output_schema.fields[rule.field]


def advance_slots(
    program: Program,
    settings: Data,
    lineage: Data,
    previous: Data,
    inputs: Data,
    answer: Data,
    now: datetime,
    measured_at: datetime | None,
    generation: int,
    valid_until: datetime | None = None,
) -> Data:
    """The owning node supplies the stable contract identity. No snapshot resurrection."""
    spec = program.spec
    result: Data = {}
    for step in spec.state:
        key = canonical([spec.id, step, None])  # use, named step, optional member
        semantic = checksum([lineage, program.meaning(step, settings)])
        old = previous.get(key, {})
        if old.get("schema") != spec.interface or old.get("semantic") != semantic:
            old = {}
        complete = all(name in inputs for name, port in spec.inputs.items() if port.required)
        if complete and old.get("interval") != checksum(inputs):
            old = {}
        if (expiry := old.get("valid_until")) and instant(expiry) <= now:
            old = {**old, "since": None, "value": None}
        valid = answer["status"] == "valid"
        deadline = answer.get("next_due")
        if not complete and (pending := old.get("deadline")) and instant(pending) > now:
            deadline = pending
        since = old.get("since") if valid and old.get("value") == answer[step] else None
        result[key] = {
            "schema": spec.interface,
            "semantic": semantic,
            "generation": generation,
            "valid_until": wire(valid_until),
            "measured_at": wire(measured_at) if complete else old.get("measured_at"),
            "interval": checksum(inputs) if complete else old.get("interval"),
            "since": (since or wire(now)) if valid else None,
            "deadline": deadline,
            "value": answer[step] if valid else None,
            "previous": old.get("value"),
        }
    return result


def carried(program: Program, settings: Data, lineage: Data, memory: Data) -> Data:
    """Remembered tool states whose computation and sources are unchanged; others start afresh."""
    meanings = program.tool_meanings(settings)
    known = memory.get("meaning", {})
    tools = {
        slot: state
        for slot, state in memory.get("tools", {}).items()
        if slot in meanings and known.get(slot) == checksum([lineage, meanings[slot]])
    }
    return {**memory, "tools": tools}


def happening(
    memory: Data, name: str, ref: str, value: Any, mark: str | None, at: str | None, live: bool
) -> Data:
    """One event with an identity of its own: the same button twice is two events.

    A rule sees what happens from its start on. What was already there, a repeated report
    after a restart and a value that merely comes back after an outage are no new events.
    ``mark`` is the moment this value began. Until something happens the event has no id:
    a button that works but was not pressed yet is no missing source.
    """
    quiet: Data = {"id": "", "at": mark or at or EPOCH, "value": None}
    known = memory.setdefault("events", {})
    old = known.get(name)
    if old is not None and old["ref"] != ref:
        old = None
    event = None if old is None else old["event"]
    if (
        old is not None
        and old["value"] == value
        and (old["mark"] == mark or old["gap"] or not live)
    ):
        known[name] = {**old, "mark": mark, "gap": False}
        return event or quiet
    if old is None or not live or (moment := at or mark) is None:
        event = None
    elif isinstance(value, dict) and {"id", "at"} <= value.keys():
        event = value  # an event another contract passes on
    else:
        event = {"id": checksum([ref, moment, value])[:16], "at": moment, "value": value}
    known[name] = {"ref": ref, "mark": mark, "value": value, "gap": False, "event": event}
    return event or quiet


def given(
    ports: Mapping[str, Any],
    refs: Mapping[str, str],
    values: Mapping[str, FieldValue],
    lookup: Lookup,
    now: datetime,
    memory: Data,
) -> Data:
    """What the rule gets to see. Only current observations, events with their identity."""
    found: Data = {}
    for name, port in ports.items():
        field, ref = values.get(name), refs.get(name, name)
        if field is None or not field.fresh_evidence(now):
            if port.type == "event":
                nothing = {"ref": ref, "mark": None, "value": None, "event": None}
                known = memory.setdefault("events", {})
                known[name] = {**known.get(name, nothing), "gap": True}
            continue
        value = wire(field.value)
        if port.type == "event":
            seen = next((o for o in lookup(field.evidence) if o.source_id == ref), None)
            if seen:
                times = wire(seen.mark), wire(seen.measurement)
                live = seen.observation_kind in ("report", "live_change")
            else:
                times, live = (wire(field.since_at or field.measured_at), None), True
            value = happening(memory, name, ref, value, *times, live)
        found[name] = value
    return found


def lasting(program: Program, previous: Data, now: datetime) -> dict[str, FieldValue] | None:
    """The last answer with its own times, while the next one is still being calculated."""
    last = previous.get("last")
    if not last or last["fields"].keys() != program.spec.outputs.keys():
        return None
    if previous.get("waiting") and instant(previous["waiting"]) + WAITING <= now:
        return None
    fields = {name: FieldValue.model_validate(row) for name, row in last["fields"].items()}
    ports = {name: port.type for name, port in program.spec.outputs.items()}
    return (
        fields if last["ports"] == ports and all(f.usable(now) for f in fields.values()) else None
    )


def brief(value: Any) -> Any:
    """The explanation names a large record; the record itself stays with its source."""
    if isinstance(value, (list, dict)) and len(canonical(value)) > EXPLAINED:
        return {"entries": len(value)}
    return value


def compute(ev: Any) -> dict[str, FieldValue]:
    program = compile_blueprint(ev.definition.blueprint)
    spec = program.spec
    if spec.evidence:
        return blueprint_evidence.answers(program, ev.inputs, ev.parameters, ev.now)
    remembered: dict[str, Any] = {}
    previous: Data = {}
    lineage: Data = {}
    if ev.context:
        lineage = ev.context.node.get("input_lineage", {})
        previous = ev.context.node.get("rules", {}).get("blueprint", {})
        kept = json.loads(canonical(previous.get("memory", {})))
        remembered = carried(program, ev.parameters, lineage, kept)
    memory_now = json.loads(canonical(remembered))
    inputs = given(
        program.spec.inputs,
        {i.name: i.ref for i in ev.context.contract.inputs} if ev.context else {},
        ev.inputs,
        ev.context.evidence_observations if ev.context else lambda _: [],
        ev.now,
        memory_now,
    )
    try:
        answer = program.evaluate(inputs, ev.parameters, ev.now, memory_now)
        remembered = memory_now
        # The compiled program is shared; open requests live in the contract's memory.
        program.missing.clear()
        if remembered.get("tools"):
            meanings = program.tool_meanings(ev.parameters)
            remembered["meaning"] = {
                slot: checksum([lineage, meanings[slot]]) for slot in remembered["tools"]
            }
    except ValueError:
        answer = {"status": "unknown", "reason": "evaluation_error", "next_due": None}
        if "events" in memory_now:
            remembered["events"] = memory_now["events"]
    pending = answer["status"] != "valid" and answer["reason"] == PENDING
    bridged = lasting(program, previous, ev.now) if pending else None
    fields = {} if bridged else answered(ev, program, inputs, answer)
    if ev.context:
        ctx = ev.context
        node = ctx.node
        node.setdefault("rules", {})
        binding = ctx.state.peek("extension_binding", ctx.contract.contract_id) or {}
        measured = min((v.measured_at for v in ev.inputs.values() if v.measured_at), default=None)
        memory = advance_slots(
            program,
            ev.parameters,
            node.get("input_lineage", {}),
            previous.get("slots", {}),
            inputs,
            answer,
            ev.now,
            measured,
            binding.get("generation", ctx.state.active_revision),
            min((v.valid_until for v in ev.inputs.values() if v.valid_until), default=None),
        )
        deadlines = {slot["deadline"] for slot in memory.values() if slot["deadline"]}
        if answer.get("next_due"):
            deadlines.add(answer["next_due"])
        waiting = previous.get("waiting") or wire(ev.now)
        if bridged:
            memory = previous.get("slots", {})
            deadlines.add(wire(instant(waiting) + WAITING))
        node.setdefault("clock_due", []).extend(sorted(deadlines))
        node["rules"]["blueprint"] = {
            "version": spec.version,
            "evaluated_at": wire(ev.now),
            "inputs": {name: brief(value) for name, value in inputs.items()},
            "previous": {
                k: v["previous"]
                for k, v in zip(spec.state, memory.values(), strict=False)
                if v["previous"] is not None
            },
            "state": {k: answer[k] for k in spec.state} if answer["status"] == "valid" else {},
            "slots": memory,
            "result": answer,
            **({"memory": remembered} if remembered else {}),
            **({"waiting": waiting} if pending else {}),
        }
        if program.external and (kept_answer := previous.get("last") if bridged else None):
            node["rules"]["blueprint"]["last"] = kept_answer
        elif program.external and answer["status"] == "valid":
            node["rules"]["blueprint"]["last"] = {
                "ports": {name: port.type for name, port in spec.outputs.items()},
                "fields": {name: field.model_dump(mode="json") for name, field in fields.items()},
            }
    return bridged or fields


def answered(ev: Any, program: Program, inputs: Data, answer: Data) -> dict[str, FieldValue]:
    spec = program.spec
    if answer["status"] != "valid":
        absent = [k for k in spec.inputs if k not in inputs]
        missing = next((k for k in absent if spec.inputs[k].required), None)
        if missing is None and answer["reason"] in ("input_unavailable", "member_missing"):
            missing = next(iter(absent), None)  # none of the optional ones was enough
        code = ReasonCode.INPUT_UNAVAILABLE if missing else ReasonCode.EVALUATION_ERROR
        return {k: unknown(code, missing or spec.id, ev.now) for k in spec.outputs}
    used = [ev.inputs[name] for name in spec.inputs if name in inputs]
    return {k: derive(answer[k], used, ev.now) for k in spec.outputs}


def evaluate(ev: Any, rule: dm.BlueprintOutput) -> FieldValue:
    if "$blueprint" not in ev.plans:
        ev.plans["$blueprint"] = compute(ev)
    result: FieldValue = ev.plans["$blueprint"][rule.field]
    return result


slots.RULES[dm.BlueprintOutput] = slots.Rule(
    check=check,
    evaluate=evaluate,
    children=lambda rule: [],
    due=lambda *args: None,
    minimum_language=8,
)
