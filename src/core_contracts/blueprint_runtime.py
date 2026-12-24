"""One declarative rule per output, one shared computation per evaluation."""

import json
from datetime import datetime
from typing import Any

from . import declarative_models as dm
from . import slots
from .model import canonical, checksum
from .quality import FieldValue, ReasonCode, derive, unknown
from .rules import blueprint_evidence
from .rules.blueprint import Data, Port, Program, compile_blueprint, instant, wire
from .schema import FieldSchema


def port_schema(port: Port) -> Data:
    return {
        "type": {"integer": "number", "boolean": "bool", "instant": "timestamp"}.get(
            port.type, port.type
        ),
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
            "inputs": [{"name": k, "schema": port_schema(p)} for k, p in sorted(b.inputs.items())],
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


def compute(ev: Any) -> dict[str, FieldValue]:
    program = compile_blueprint(ev.definition.blueprint)
    spec = program.spec
    if spec.evidence:
        return blueprint_evidence.answers(program, ev.inputs, ev.parameters, ev.now)
    inputs = {k: wire(v.value) for k, v in ev.inputs.items() if v.fresh_evidence(ev.now)}
    remembered: dict[str, Any] = {}
    lineage: Data = {}
    if ev.context:
        lineage = ev.context.node.get("input_lineage", {})
        kept = ev.context.node.get("rules", {}).get("blueprint", {}).get("memory", {})
        remembered = carried(program, ev.parameters, lineage, json.loads(canonical(kept)))
    memory_now = json.loads(canonical(remembered))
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
    if ev.context:
        ctx = ev.context
        node = ctx.node
        previous = node.setdefault("rules", {}).get("blueprint", {})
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
        node.setdefault("clock_due", []).extend(sorted(deadlines))
        node["rules"]["blueprint"] = {
            "version": spec.version,
            "evaluated_at": wire(ev.now),
            "inputs": inputs,
            "previous": {
                k: v["previous"]
                for k, v in zip(spec.state, memory.values(), strict=True)
                if v["previous"] is not None
            },
            "state": {k: answer[k] for k in spec.state} if answer["status"] == "valid" else {},
            "slots": memory,
            "result": answer,
            **({"memory": remembered} if remembered else {}),
        }
    if answer["status"] != "valid":
        missing = next((k for k, p in spec.inputs.items() if p.required and k not in inputs), None)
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
