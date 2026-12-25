"""What tools add to the planner: resolution, setup, moves, output, views and switching."""

import hashlib
import json
from collections.abc import Awaitable, Callable, Mapping
from datetime import datetime
from typing import Any

from . import library, slots
from .model import canonical, checksum
from .persistence import State
from .registry import RegistryConfig
from .rules.blueprint import (
    Data,
    Program,
    compile_blueprint,
    python_inputs,
    swaps,
    tool_refs,
)
from .rules.composite import ROUNDS, Composite, bind, gather, prove, uses
from .rules.python_tool import PythonTool, build_call, missing_input, run_examples
from .rules.steps import MISSING
from .rules.readers import Report
from .rules.toolbox import AnyTool, Tool, category, load_tool, tool_key


def require(ok: Any, reason: str) -> None:
    if not ok:
        raise ValueError(reason)


def digest(source: str, tools: Mapping[str, str] | None = None) -> str:
    """Length-framed original bytes plus the sorted manifest of locked tool versions."""
    data = source.encode()
    manifest = [
        [ref, hashlib.sha256((tools or {})[ref].encode()).hexdigest()]
        for ref in sorted(tools or {})
    ]
    return hashlib.sha256(
        len(data).to_bytes(4, "big") + data + canonical(manifest).encode()
    ).hexdigest()


def family(type_id: str) -> str | None:
    """Blueprint id of a contract type, whatever tool variant it runs."""
    parts = type_id.split(".")
    return parts[1] if parts[0] == "blueprint" and len(parts) > 1 else None


def stored_tool(state: State, ref: str) -> str | None:
    row = state.peek("extension_version", "tool:" + ref)
    return str(row["source"]) if row else library.tools().get(ref)


def resolve(state: State, source: str, offered: Mapping[str, str]) -> dict[str, str]:
    """The exact source of every tool a blueprint names: brought along, stored or shipped."""
    return gather(tool_refs(source), finder(state, offered), swaps(source))


def finder(state: State, offered: Mapping[str, str]) -> Callable[[str], str | None]:
    def find(ref: str) -> str | None:
        known, brought = stored_tool(state, ref), offered.get(ref)
        require(not known or not brought or known == brought, "version_conflict")
        return brought or known

    return find


def compiled(source: str, tools: Mapping[str, str]) -> Program:
    return compile_blueprint(source, tuple(sorted(tools.items())))


async def calculate(tool: PythonTool, call: Data, now: datetime) -> Data:
    executor = slots.EXECUTORS.get("python")
    if executor is None:
        raise ValueError("python_unavailable")
    try:
        result: Data = await executor.calculate(tool, call, now)
    except Exception as failure:  # the executor reports its own failure codes
        raise ValueError("python_" + str(getattr(failure, "code", "failed"))) from None
    return result


def _caller(now: datetime) -> Callable[[PythonTool, Data, Data], Awaitable[Data]]:
    async def run(tool: PythonTool, values: Data, settings: Data) -> Data:
        inputs = python_inputs(tool, values, now)
        call = build_call(tool, inputs, settings, {}, now=now, run_id="plan")
        return await calculate(tool, call, now)

    return run


async def verify(program: Program, now: datetime) -> None:
    """Blueprints with Python steps run their examples through the separate process."""
    if program.external:
        try:
            await program.verify(_caller(now))
        finally:
            program.computed.clear()


async def evaluated(
    program: Program, inputs: Data, settings: Data, now: datetime, memory: Data | None = None
) -> Data:
    return (await continued(program, inputs, settings, now, memory))[0]


async def continued(
    program: Program, inputs: Data, settings: Data, now: datetime, memory: Data | None = None
) -> tuple[Data, Data]:
    """An answer together with what the tools remember for the next one."""
    run = _caller(now)
    try:
        for _ in range(ROUNDS):
            program.missing.clear()
            state = json.loads(canonical(memory or {}))
            result = program.evaluate(inputs, settings, now, state)
            if not program.missing:
                return result, state
            for key, (tool, values, chosen) in list(program.missing.items()):
                program.computed[key] = await run(tool, values, chosen)
        raise ValueError("operation_budget")
    finally:
        # The program is shared with running contracts; nothing planned may leak into them.
        program.computed.clear()
        program.missing.clear()


async def used_tool(
    tool: AnyTool, inputs: Data, settings: Data, now: datetime, memory: Data | None = None
) -> Data:
    """One calculation of a tool alone. ``state`` in the answer continues it."""
    if isinstance(tool, PythonTool):
        slot, values = memory or {}, python_inputs(tool, inputs, now)
        if missing_input(tool, values) is not None:
            gap = {"status": "unknown", "reason": MISSING, "next_due": None}
            return {**gap, "outputs": {}, "path": "python", "state": slot}
        call = build_call(tool, values, settings, slot, now=now, run_id="simulate")
        answer = await calculate(tool, call, now)
        return {**answer, "state": answer.get("state") or slot}
    if not isinstance(tool, Composite) or not tool.external:
        return tool.evaluate(inputs, settings, memory or {}, now)
    run = _caller(now)
    try:
        for _ in range(ROUNDS):
            tool.missing.clear()
            answer = tool.evaluate(inputs, settings, memory or {}, now)
            if not tool.missing:
                return answer
            for key, (part, values, chosen) in list(tool.missing.items()):
                tool.computed[key] = await run(part, values, chosen)
        raise ValueError("operation_budget")
    finally:
        tool.computed.clear()
        tool.missing.clear()


def together(state: State, source: str, offered: Mapping[str, str]) -> dict[str, str]:
    """A tool file with the sources of everything it uses."""
    ref = tool_key(load_tool(source))
    find = finder(state, offered)
    return gather([ref], lambda name: source if name == ref else find(name))


async def test_tool(
    source: str, now: datetime, sources: Mapping[str, str] | None = None
) -> tuple[Any, list[str]]:
    """Load a tool file and run all its examples; a wrong expectation blocks it."""
    tool = load_tool(source)
    if isinstance(tool, Composite):
        joined = bind(sources or {tool_key(tool): source})
        await prove(joined.values(), _caller(now))
        whole = joined[tool_key(tool)]
        assert isinstance(whole, Composite)
        return whole, whole.tested
    if not isinstance(tool, PythonTool):
        return tool, tool.tested
    report = await run_examples(tool, calculate)
    failed = [row["case"] for row in report if not row["passed"]]
    require(not failed, "example_mismatch:" + ",".join(failed)[:64])
    return tool, [row["case"] for row in report]


def from_template(state: State, entry: Data, target: str, now: datetime) -> Data:
    """A template pre-fills sources and settings of one more use of its blueprint."""
    ref = entry["template"]
    source = stored_tool(state, ref)
    if source is None:
        raise ValueError("unknown_tool:" + ref)
    tool = load_tool(source)
    require(isinstance(tool, Tool) and category(tool) == "template", "not_a_template")
    assert isinstance(tool, Tool)
    require(tool.spec.blueprint == target, "template_mismatch")
    outcome = tool.evaluate({"roles": entry.get("roles", {})}, {}, {}, now)
    require(outcome["status"] == "valid", str(outcome["reason"]))
    made = outcome["outputs"]["binding"]
    return {
        **{k: v for k, v in entry.items() if k != "roles"},
        "inputs": made["inputs"],
        "settings": {**made["settings"], **entry.get("settings", {})},
    }


def moved_settings(
    prior: Program, program: Program, entry: Data, current: Data, held: Data, now: datetime
) -> Data:
    """Carry settings across a version switch with the move the newer file declares."""
    old, new = prior.spec.version, program.spec.version
    if old == new or entry.get("settings", current) != current:
        return entry
    newer, revert = (program, False) if new > old else (prior, True)
    for _, tool in newer.attached("migration"):
        if {tool.spec.from_version, tool.spec.to_version} != {old, new}:
            continue
        if revert and not held:
            continue
        values = {"settings": current, "version": old}
        if revert:
            values |= {"previous": held, "revert": True}
        outcome = tool.evaluate(values, {}, {}, now)
        require(outcome["status"] == "valid", str(outcome["reason"]))
        result = outcome["outputs"]
        kept = {k: v for k, v in entry.items() if k != "migrated"}
        if not revert:
            kept["migrated"] = result["previous"]
        return {**kept, "settings": result["settings"]}
    return entry


def setup_reports(program: Program, entry: Data, values: Data, now: datetime) -> list[Data]:
    """An unbound required role blocks; a bound source that is down only shows."""
    health = {name: "failed" for name in entry["inputs"] if name not in values}
    reports = []
    for item, tool in program.attached("setup_check"):
        outcome = tool.evaluate({"bindings": entry["inputs"], "health": health}, {}, {}, now)
        require(outcome["status"] == "valid", str(outcome["reason"]))
        reports.append(
            {
                "contract": entry["contract_id"],
                "tool": item.use,
                "failed": outcome["outputs"]["failed"],
            }
        )
    return reports


def promise(program: Program) -> Data:
    """Everything each output can say. An output profile narrows text to its choices."""
    ranges = {k: p.model_dump(exclude={"label", "help"}) for k, p in program.spec.outputs.items()}
    for item, tool in program.attached("output_profile"):
        if tool.spec.options is not None and item.output:
            ranges[item.output]["options"] = tool.spec.options
    return ranges


def profiles(program: Program) -> list[Data]:
    return [
        {"output": item.output, "tool": item.use, **tool.spec.model_dump()}
        for item, tool in program.attached("output_profile")
    ]


def check_profiles(program: Program, answer: Data, now: datetime) -> None:
    for item, tool in program.attached("output_profile"):
        value = answer.get(item.output or "")
        if value is not None:
            outcome = tool.evaluate({"value": value}, {}, {}, now)
            require(outcome["status"] == "valid", f"profile_mismatch:{item.output}")


def definition_program(config: RegistryConfig, type_id: str, version: int) -> Program:
    for item in config.definitions:
        if (item.type_id, item.type_version) == (type_id, version) and item.blueprint:
            return compile_blueprint(item.blueprint)
    raise ValueError("not_found")


def view_rows(state: State, config: RegistryConfig, program: Program) -> list[Data]:
    """Current fields of every contract of this blueprint. Protected ones are admin only."""
    protected = set(state.tables["extension_policy"].get("protected", {}).get("ids", []))
    rows = []
    for contract in config.contracts:
        if family(contract.type_id) != program.spec.id:
            continue
        current = state.peek("contract_state_current", contract.contract_id) or {}
        for name in program.spec.outputs:
            field = current.get("fields", {}).get(name, {})
            rows.append(
                {
                    "contract": contract.display_name,
                    "field": name,
                    "value": field.get("value"),
                    "status": field.get("status", "unknown"),
                    "quality": field.get("quality", "degraded"),
                    "since": field.get("since_at"),
                    "access": "admin" if contract.contract_id in protected else "user",
                }
            )
    return rows


def source_rows(config: RegistryConfig) -> list[Data]:
    return [
        {
            "ref": s.source_id,
            "source_type": s.source_type,
            "sensor_kind": s.sensor_kind,
            "unit": s.value_schema.unit if s.value_schema else None,
        }
        for s in config.sources
    ]


def tool_users(config: RegistryConfig, tool_id: str) -> list[tuple[Any, Program, str]]:
    """Contracts with this tool anywhere below them: contract, program and version used."""
    users = []
    for contract in config.contracts:
        if family(contract.type_id) is None:
            continue
        program = definition_program(config, contract.type_id, contract.type_version)
        for ref in sorted(program.spec.lock, key=lambda ref: int(ref.split("@")[1])):
            if ref.split("@")[0] == tool_id:
                users.append((contract, program, ref))
    return users


def rewritten(
    program: Program, old: str, new: str, sources: Mapping[str, str], original: Mapping[str, str]
) -> str:
    """The same blueprint with one tool version exchanged, wherever it is used.

    A step of the blueprint names the new version itself. Inside another tool the file
    stays as it is, and ``swap`` notes which version stands in its place.
    """
    spec = program.spec.model_dump(mode="json", by_alias=True, exclude_unset=True)
    spec.pop("variant", None)
    for step in spec["compute"]["steps"].values():
        if step.get("use") == old:
            step["use"] = new
    for item in spec.get("attach", []):
        if item["use"] == old:
            item["use"] = new
    swap = dict(spec.pop("swap", {}))
    known = {**spec["lock"], **sources}
    named = {name for source in known.values() for name in uses(source)}
    for name in named:
        if swap.get(name, name) == old:
            swap[name] = new
    names = {step["use"] for step in spec["compute"]["steps"].values() if "use" in step}
    names |= {item["use"] for item in spec.get("attach", [])}
    # A version newly brought in may name others; only what is really used stays locked.
    lock = gather(sorted(names), known.get, swap)
    inside = {name for source in lock.values() for name in uses(source)}
    swap = {name: chosen for name, chosen in sorted(swap.items()) if name in inside - {chosen}}
    spec["lock"] = lock
    if swap:
        spec["swap"] = swap
    # Back on the file's own versions means back on the plain type.
    if spec["lock"] != dict(original) or swap:
        rows = [*((ref, digest(text)) for ref, text in lock.items()), *swap.items()]
        spec["variant"] = checksum(sorted(rows))[:8]
    return canonical(spec)


async def above(state: State, tool_id: str, new: str, source: str, now: datetime) -> list[Data]:
    """Tools that use this one, and whether they still pass their examples with the new file."""
    stored = {
        f"{row['id']}@{row['version']}": str(row["source"])
        for row in dict.values(state.tables["extension_version"])
        if row.get("kind") == "tool"
    }
    known = {**library.tools(), **stored, new: source}
    found = []
    for ref in sorted(known):
        if ref == new or not uses(known[ref]):
            continue
        try:
            below = gather([ref], known.get)
        except ValueError:
            continue
        older = [name for name in below if name.split("@")[0] == tool_id and name != ref]
        if not older or ref.split("@")[0] == tool_id:
            continue
        swap = {name: new for name in older if name != new}
        issue = None
        try:
            joined = bind(gather([ref], known.get, swap), swap)
            await prove(joined.values(), _caller(now))
        except ValueError as error:
            issue = str(error)[:80]
        found.append(
            {
                "target": "tool:" + ref,
                "name": load_tool(known[ref]).header.text.name,
                "issue": issue,
            }
        )
    return found


def store_tool(versions: Any, source: str) -> None:
    tool = load_tool(source)
    key = "tool:" + tool_key(tool)
    if key in versions:
        require(versions[key]["source"] == source, "version_conflict")
        return
    versions[key] = {
        "source": source,
        "digest": digest(source),
        "id": tool.header.id,
        "version": tool.header.version,
        "name": tool.header.text.name,
        "manifest": tool.header.requires,
        "tree": None,
        "kind": "tool",
        "category": category(tool),
    }


def registered_reports(state: State, contracts: set[str]) -> list[Report]:
    """Known plugins the user registered; the SDK report replaces the empty ranges."""
    known = state.tables["extension_policy"].get("readers", {})
    return [
        Report.model_validate({**row, "contract_id": contract})
        for contract in contracts
        for row in known.get(contract, [])
    ]


slots.READERS["registered"] = registered_reports
