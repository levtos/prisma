"""One declarative rule per output, one shared computation per evaluation."""

from typing import Any

from . import declarative_models as dm
from . import slots
from .model import canonical
from .quality import FieldValue, ReasonCode, derive, unknown
from .rules.blueprint import Data, Port, Program, compile_blueprint
from .schema import FieldSchema


def port_schema(port: Port) -> Data:
    return {
        "type": {"integer": "number", "boolean": "bool", "instant": "timestamp"}.get(
            port.type, port.type
        ),
        "required": True,
        "physical_state": False,
        "unit": port.unit,
    }


def definition(program: Program) -> dm.DeclarativeDefinition:
    b = program.spec
    return dm.DeclarativeDefinition.model_validate(
        {
            "type_id": "blueprint." + b.id,
            "type_version": b.version,
            "language_version": 8,
            "blueprint": canonical(b.model_dump(mode="json", by_alias=True, exclude_unset=True)),
            "display_name": b.text.name,
            "description": b.text.description,
            "inputs": [{"name": k, "schema": port_schema(p)} for k, p in sorted(b.inputs.items())],
            "schema": {
                "fields": {k: port_schema(v) for k, v in b.outputs.items()},
                "available_projection": sorted(b.outputs),
                "fixture": False,
            },
            "outputs": {k: {"op": "blueprint_output", "field": k} for k in b.outputs},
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


def compute(ev: Any) -> dict[str, FieldValue]:
    program = compile_blueprint(ev.definition.blueprint)
    spec = program.spec
    inputs = {k: v.value for k, v in ev.inputs.items() if v.status == "valid" and v.usable(ev.now)}
    try:
        answer = program.evaluate(inputs, ev.parameters, ev.now)
    except ValueError:
        answer = {"status": "unknown", "reason": "evaluation_error", "next_due": None}
    if ev.context:
        node = ev.context.node
        if answer.get("next_due"):
            node.setdefault("clock_due", []).append(answer["next_due"])
        previous = node.setdefault("rules", {}).get("blueprint", {})
        if previous.get("inputs") != inputs and len(inputs) == len(spec.inputs):
            previous = {}
        remembered = previous.get("state", {})
        node["rules"]["blueprint"] = {
            "version": spec.version,
            "inputs": inputs if len(inputs) == len(spec.inputs) else previous.get("inputs", {}),
            "previous": remembered,
            "state": {k: answer[k] for k in spec.state}
            if answer["status"] == "valid"
            else remembered,
            "result": answer,
        }
    if answer["status"] != "valid":
        missing = next((k for k in spec.inputs if k not in inputs), None)
        code = ReasonCode.INPUT_UNAVAILABLE if missing else ReasonCode.EVALUATION_ERROR
        return {k: unknown(code, missing or spec.id, ev.now) for k in spec.outputs}
    return {k: derive(answer[k], [ev.inputs[n] for n in spec.inputs], ev.now) for k in spec.outputs}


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
