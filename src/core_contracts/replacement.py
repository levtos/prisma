"""Shipped blueprints that answer exactly like a contract type built into 1.3.0.

Only a type in ``BLUEPRINTS`` can move, and only as an ordinary configuration change: one
contract has one type, so exactly one of the two ever publishes. Nothing here moves a
contract by itself. ``returned`` is the way back while the built-in type still exists.
"""

from functools import lru_cache
from typing import Any

from . import library
from .blueprint_runtime import definition
from .rules.blueprint import Program, compile_blueprint, parse_blueprint, tool_refs
from .rules.composite import gather
from .rules.replacements import BLUEPRINTS, ORIGINALS, TypeKey

type Document = dict[str, Any]


@lru_cache(maxsize=32)
def program(name: str) -> Program:
    source = next(s for s in library.recipes() if parse_blueprint(s)["id"] == name)
    tools = gather(tool_refs(source), library.tools().get)
    return compile_blueprint(source, tuple(sorted(tools.items())))


def _moved(document: Document, contract_ids: set[str], types: dict[TypeKey, TypeKey]) -> Document:
    rows, left = [], set(contract_ids)
    for row in document["contracts"]:
        if row["contract_id"] in contract_ids:
            target = types.get((row["type_id"], row["type_version"]))
            if target is None:
                raise ValueError("no_replacement")
            left.discard(row["contract_id"])
            row = {**row, "type_id": target[0], "type_version": target[1]}
        rows.append(row)
    if left:
        raise ValueError("not_found")
    return {**document, "contracts": rows}


def replaced(document: Document, contract_ids: set[str]) -> Document:
    """The same configuration with these contracts on their blueprint. Ids and inputs stay."""
    known = {(d["type_id"], d["type_version"]) for d in document.get("definitions", [])}
    types: dict[TypeKey, TypeKey] = {}
    added = []
    for row in document["contracts"]:
        key = (row["type_id"], row["type_version"])
        if row["contract_id"] not in contract_ids or key not in BLUEPRINTS:
            continue
        chosen = program(BLUEPRINTS[key])
        # The built-in type explains an input that was never bound in its own way.
        if {item["name"] for item in row["inputs"]} != chosen.spec.inputs.keys():
            raise ValueError("incomplete_binding")
        model = definition(chosen)
        types[key] = (model.type_id, model.type_version)
        if types[key] not in known:
            known.add(types[key])
            added.append(model.model_dump(mode="json", by_alias=True))
    result = _moved(document, contract_ids, types)
    return {**result, "definitions": [*document.get("definitions", []), *added]}


def returned(document: Document, contract_ids: set[str]) -> Document:
    """Back to the built-in type. Its template stayed in the configuration all along."""
    return _moved(document, contract_ids, ORIGINALS)
