"""All blueprint and tool clients share this planner and the serial authoring lane."""

import asyncio
import secrets
from datetime import datetime, timedelta
from typing import Any
from uuid import uuid4

from . import library, slots
from .authoring import finish_activation
from .blueprint_replay import replay
from .blueprint_runtime import carried, definition
from .extension_tools import (
    check_profiles,
    compiled,
    definition_program,
    digest,
    evaluated,
    family,
    from_template,
    moved_settings,
    profiles,
    promise,
    require,
    resolve,
    rewritten,
    setup_reports,
    source_rows,
    store_tool,
    stored_tool,
    test_tool,
    tool_users,
    verify,
    view_rows,
)
from .model import canonical, checksum
from .persistence import State
from .reconfiguration import context_effects
from .registry import RegistryConfig, storage_document
from .rules.blueprint import Data, Program, checked, compile_blueprint, instant, wire
from .rules.document import parse_blueprint
from .rules.readers import Report, judge
from .rules.toolbox import Tool, category, is_tool, load_tool, tool_key
from .runtime import Runtime
from .validation import validate_document

HUMAN = "ingress"
ACTIONS = {
    "create",
    "edit",
    "import",
    "export",
    "list",
    "show",
    "uses",
    "explain",
    "view",
    "suggest",
    "check",
    "test",
    "simulate",
    "replay",
    "preview",
    "stage",
    "activate",
    "rollback",
    "receipt",
    "accept",
    "reject",
    "withdraw",
    "policy",
    "access",
    "readers",
}
ITEMS = 1024


def key_role(state: State, actor: str) -> str:
    if actor == HUMAN:
        return "human"
    name, _, stamp = actor.partition(":")
    entry = state.peek("extension_policy", name)
    require(entry and checksum(entry.get("fingerprint")) == stamp, "access_denied")
    require(entry and entry["mode"] in ("prepare", "switch"), "access_denied")
    return str(entry["mode"]) if entry else "denied"


def by_id(state: State, kind: str, key: str) -> Data:
    row = state.peek("extension_" + kind, key)
    if row is None:
        raise ValueError("not_found")
    return dict(row)


def shipped(state: State, target: str) -> Data | None:
    """A shipped tool or recipe reads like a stored version that nothing uses yet."""
    if target.startswith("tool:"):
        source = library.tools().get(target[5:])
        if source is None:
            return None
        tool = load_tool(source)
        return {
            "source": source,
            "digest": digest(source),
            "id": tool.header.id,
            "version": tool.header.version,
            "name": tool.header.text.name,
            "kind": "tool",
            "category": category(tool),
            "shipped": True,
        }
    for source in library.recipes():
        head = parse_blueprint(source)
        if f"{head['id']}@{head['version']}" == target:
            tools = resolve(state, source, {})
            return {
                "source": source,
                "digest": digest(source, tools),
                "id": head["id"],
                "version": head["version"],
                "name": head["text"]["name"],
                "kind": "blueprint",
                "tools": tools,
                "shipped": True,
            }
    return None


def configured(config: RegistryConfig | None) -> dict[str, Data]:
    """Blueprint versions that a moved or restored configuration carries in its definitions."""
    rows: dict[str, Data] = {}
    # A plain type id sorts before its tool variants, so the file's own versions win.
    for definition_ in sorted(config.definitions if config else [], key=lambda d: d.type_id):
        if definition_.blueprint and family(definition_.type_id):
            head = parse_blueprint(definition_.blueprint)
            rows.setdefault(
                f"{head['id']}@{head['version']}",
                {
                    "source": definition_.blueprint,
                    "digest": digest(definition_.blueprint),
                    "id": head["id"],
                    "version": head["version"],
                    "name": head["text"]["name"],
                },
            )
    return rows


def configured_target(config: RegistryConfig, contract_id: str) -> Data:
    """What a contract runs, for one that no switch of this installation has bound yet."""
    contract = next((c for c in config.contracts if c.contract_id == contract_id), None)
    if contract is None or family(contract.type_id) is None:
        raise ValueError("not_found")
    return {
        "contract_id": contract_id,
        "target": f"{family(contract.type_id)}@{contract.type_version}",
        "inputs": {i.name: i.ref for i in contract.inputs},
        "settings": contract.parameters,
    }


def version_of(state: State, target: str, config: RegistryConfig | None = None) -> Data:
    row = (
        state.peek("extension_version", target)
        or configured(config).get(target)
        or shipped(state, target)
    )
    if row is None:
        raise ValueError("not_found")
    return dict(row)


def source_for(state: State, body: Data, actor: str, config: RegistryConfig | None = None) -> str:
    if "source" in body:
        source = body["source"]
    elif "draft_id" in body:
        draft = by_id(state, "draft", body["draft_id"])
        require(draft["actor"] == actor and draft["edit_no"] == body["edit_no"], "draft_conflict")
        source = draft["source"]
    else:
        source = version_of(state, body["target"], config)["source"]
    if not isinstance(source, str) or len(source.encode()) > 1048576:
        raise ValueError("file_size")
    return source


def offered(
    state: State, body: Data, actor: str, config: RegistryConfig | None = None
) -> dict[str, str]:
    """Tool files that travel with the blueprint: request, draft or stored version."""
    if "tools" in body:
        tools = body["tools"]
        require(
            isinstance(tools, dict)
            and len(tools) <= 32
            and all(isinstance(s, str) and len(s.encode()) <= 1048576 for s in tools.values()),
            "invalid_bindings",
        )
    elif "draft_id" in body:
        tools = by_id(state, "draft", body["draft_id"]).get("tools", {})
    elif "source" not in body:
        tools = version_of(state, body["target"], config).get("tools", {})
    else:
        tools = {}
    return dict(tools)


def candidate(
    config: RegistryConfig, groups: list[tuple[Program, list[Data]]], runtime: Runtime
) -> RegistryConfig:
    document = storage_document(config)
    definitions = document.setdefault("definitions", [])
    contracts = {c["contract_id"]: c for c in document["contracts"]}
    added: dict[tuple[str, int], Any] = {(d.type_id, d.type_version): d for d in config.definitions}
    seen: set[str] = set()
    for program, bindings in groups:
        model = definition(program)
        existing = added.get((model.type_id, model.type_version))
        if existing is None:
            definitions.append(model.model_dump(mode="json", by_alias=True))
            added[(model.type_id, model.type_version)] = model
        else:
            require(existing == model, "version_conflict")
        for entry in bindings:
            key = entry["contract_id"]
            require(
                key not in seen
                and (key not in contracts or family(contracts[key]["type_id"]) == program.spec.id),
                "contract_conflict",
            )
            seen.add(key)
            refs = entry["inputs"]
            settings = entry.get("settings", {})
            require(
                isinstance(refs, dict) and set(refs) == set(program.spec.inputs), "missing_binding"
            )
            require(
                isinstance(settings, dict) and not settings.keys() - program.spec.settings.keys(),
                "unknown_setting",
            )
            for name, val in settings.items():
                checked(program.spec.settings[name], val)
            contracts[key] = {
                **contracts.get(
                    key,
                    {
                        "contract_id": key,
                        "display_name": entry.get("name", model.display_name),
                        "enabled": True,
                    },
                ),
                "type_id": model.type_id,
                "type_version": model.type_version,
                "inputs": [{"name": k, "ref": v} for k, v in sorted(refs.items())],
                "parameters": settings,
            }
    if config.config_schema_version < 3:
        document.update(config_schema_version=3, fingerprint_version=3)
    document["contracts"] = list(contracts.values())
    return validate_document(document, runtime.types)


def proposed_from(config: RegistryConfig, plan: Data, runtime: Runtime) -> RegistryConfig:
    if plan.get("kind") == "tool":
        groups = [(compile_blueprint(e["blueprint"]), [e]) for e in plan["bindings"]]
    else:
        groups = [(compiled(plan["source"], plan.get("tools", {})), plan["bindings"])]
    return candidate(config, groups, runtime)


def reader_reports(state: State, contracts: set[str]) -> dict[str, list[Data]]:
    """Every registered source of reader expectations, merged per contract."""
    found: dict[str, list[Data]] = {}
    for _, read_reports in sorted(slots.READERS.items()):
        for report in read_reports(state, contracts):
            found.setdefault(report.contract_id, []).append(report.model_dump())
    return {key: sorted(rows, key=canonical) for key, rows in found.items()}


def impact(
    runtime: Runtime, state: State, old: RegistryConfig, new: RegistryConfig, ids: list[str]
) -> Data:
    affected = set(ids)
    structure = runtime._structure(old)
    # A candidate edits only selected contracts. Changes to incoming edges of
    # selected contracts cannot add a reachable reader outside their closure.
    frontier = list(affected)
    while frontier:
        owner = frontier.pop()
        for child in structure.contract_dependents.get(
            owner, set()
        ) | structure.refresh_readers.get(owner, set()):
            if child not in affected:
                affected.add(child)
                frontier.append(child)
    require(len(affected) <= 65536, "plan_limit")
    places = context_effects(state, old, new, runtime.types, runtime.latches)
    from_versions = {
        key: old.contracts[position].type_version
        if (position := structure.contract_positions.get(key)) is not None
        else None
        for key in ids
    }
    protected = state.tables["extension_policy"].get("protected", {}).get("ids", [])
    return {
        "selected": sorted(ids),
        "affected": sorted(affected),
        "previous": from_versions,
        "places": sorted(places, key=canonical),
        "readers": reader_reports(state, affected),
        "protected": sorted(affected.intersection(protected)),
        "ha": [
            c.contract_id for c in new.contracts if c.contract_id in affected and c.ha_projection
        ],
    }


def selected(bindings: Any) -> list[str]:
    require(
        isinstance(bindings, list)
        and len(bindings) <= ITEMS
        and all(isinstance(item, dict) for item in bindings),
        "invalid_bindings",
    )
    ids = [v.get("contract_id") for v in bindings]
    require(all(isinstance(x, str) for x in ids), "invalid_target")
    return [str(x) for x in ids]


async def compare(
    runtime: Runtime,
    state: State,
    config: RegistryConfig,
    proposed: RegistryConfig,
    ids: list[str],
    programs: dict[str, Program],
) -> tuple[Data, Data, dict[str, Data]]:
    """Effects, side by side answers and the new promise per selected contract."""
    await runtime._definition_versions(proposed)
    if runtime.state.active_revision != state.active_revision:
        raise ValueError("revision_conflict")
    effects = impact(runtime, state, config, proposed, ids)
    now = runtime.clock.now_utc()
    comparison: Data = {}
    missing: list[Data] = []
    setup: list[Data] = []
    protected = bool(effects["protected"])
    previous = {c.contract_id: c for c in config.contracts}
    promises = {name: promise(programs[name]) for name in ids}
    for c in proposed.contracts:
        name = c.contract_id
        if name not in ids:
            continue
        program = programs[name]
        values = runtime.inspect_inputs(c, proposed, state)
        observed = {k: v.value for k, v in values.items() if v.status == "valid" and v.usable(now)}
        before = None
        history: Data | None = None
        # Both sides start from what the running contract's tools remember now.
        node = state.peek("node_state", name) or {}
        remembered = node.get("rules", {}).get("blueprint", {}).get("memory", {})
        lineage = node.get("input_lineage", {})
        if name in previous:
            prev = previous[name]
            prior = await asyncio.to_thread(
                definition_program, config, prev.type_id, prev.type_version
            )
            if promise(prior) != promises[name]:
                protected = True
                require(
                    not any(
                        name != other and other in effects["affected"] and other not in ids
                        for other in effects["affected"]
                    ),
                    "incompatible_reader",
                )
            old_values = runtime.inspect_inputs(prev, config, state)
            before = await evaluated(
                prior,
                {
                    k: v.value
                    for k, v in old_values.items()
                    if v.status == "valid" and v.usable(now)
                },
                prev.parameters,
                now,
                carried(prior, prev.parameters, lineage, remembered),
            )
            if prior.external or program.external:
                history = {"complete": False, "reason": "python_replay"}
            else:
                history = await replay(runtime, prev, c, prior, program, now)
            if not history["complete"]:
                missing.append({"contract": name, "code": "history_context_missing"})
        memory = carried(program, c.parameters, lineage, remembered)
        after = await evaluated(program, observed, c.parameters, now, memory)
        check_profiles(program, after, now)
        entry = {"contract_id": name, "inputs": {i.name: i.ref for i in c.inputs}}
        setup.extend(setup_reports(program, entry, observed, now))
        comparison[name] = {"before": before, "history": history, "after": after}
    for owner, rows in effects["readers"].items():
        reports = [Report.model_validate(row) for row in rows]
        # Only a selected contract gets new answers; others just need a current report.
        wrong, unknown = judge(reports, promises.get(owner, {}), effects["previous"].get(owner))
        require(owner not in promises or not wrong, "incompatible_reader")
        missing += [{"contract": owner, "code": "reader_missing", "plugin": p} for p in unknown]
    effects.update(protected_change=protected, issues=missing)
    if setup:
        effects["setup"] = setup
    return effects, comparison, promises


def plan_for(
    runtime: Runtime,
    state: State,
    actor: str,
    target: str,
    fingerprint: str,
    source: str,
    bindings: list[Data],
    users: list[Data],
    effects: Data,
    comparison: Data,
    cases: list[str],
    form: Data,
) -> Data:
    return {
        "plan_id": str(uuid4()),
        "actor": actor,
        "revision": state.active_revision,
        "target": target,
        "digest": fingerprint,
        "source": source,
        "bindings": bindings,
        "effects": effects,
        "users": users,
        "verdict": "incomplete" if effects["issues"] else "green",
        "comparison": comparison,
        "cases": cases,
        "form": form,
        "expires_at": wire(runtime.clock.now_utc() + timedelta(minutes=15)),
    }


def sealed(plan: Data) -> Data:
    require(len(canonical(plan).encode()) <= 16 * 1024 * 1024, "plan_limit")
    plan["plan_digest"] = checksum(plan)
    return plan


async def preview(runtime: Runtime, body: Data, actor: str) -> tuple[Data, RegistryConfig]:
    state = runtime.state
    config = runtime.config
    if config is None:
        raise ValueError("registry_required")
    source = source_for(state, body, actor, config)
    if is_tool(source):
        return await preview_tool(runtime, state, config, body, actor, source)
    now = runtime.clock.now_utc()
    tools = resolve(state, source, offered(state, body, actor, config))
    program = await asyncio.to_thread(compiled, source, tools)
    await verify(program, now)
    b = program.spec
    key = f"{b.id}@{b.version}"
    old = state.peek("extension_version", key)
    require(
        not old or (old["source"] == source and old.get("tools", {}) == tools), "version_conflict"
    )
    users = [
        {
            "contract_id": c.contract_id,
            "inputs": {i.name: i.ref for i in c.inputs},
            "settings": c.parameters,
        }
        for c in config.contracts
        if family(c.type_id) == b.id
    ]
    bindings = body.get("bindings", users)
    ids = selected(bindings)
    previous = {c.contract_id: c for c in config.contracts}
    bindings = list(bindings)
    for index, entry in enumerate(bindings):
        if "template" in entry and "inputs" not in entry:
            entry = from_template(state, entry, key, now)
        prev = previous.get(entry["contract_id"])
        if prev and family(prev.type_id) == b.id:
            prior = await asyncio.to_thread(
                definition_program, config, prev.type_id, prev.type_version
            )
            held = state.peek("extension_binding", prev.contract_id) or {}
            entry = moved_settings(
                prior, program, entry, prev.parameters, held.get("migrated", {}), now
            )
        bindings[index] = entry
    proposed = await asyncio.to_thread(candidate, config, [(program, bindings)], runtime)
    effects, comparison, _ = await compare(
        runtime, state, config, proposed, ids, {name: program for name in ids}
    )
    effects["ranges"] = promise(program)
    if found := profiles(program):
        effects["profiles"] = found
    plan = plan_for(
        runtime,
        state,
        actor,
        key,
        digest(source, tools),
        source,
        bindings,
        users,
        effects,
        comparison,
        program.tested,
        b.model_dump(mode="json", by_alias=True, include={"text", "inputs", "outputs", "settings"}),
    )
    if tools:
        plan["tools"] = tools
    if "inputs" in body:
        moment = instant(body["now"]) if "now" in body else now
        plan["simulation"] = await evaluated(
            program, body["inputs"], body.get("settings", {}), moment
        )
    return sealed(plan), proposed


async def preview_tool(
    runtime: Runtime,
    state: State,
    config: RegistryConfig,
    body: Data,
    actor: str,
    source: str,
) -> tuple[Data, RegistryConfig]:
    """Adding a tool version changes nothing; moving its users is shown per contract."""
    now = runtime.clock.now_utc()
    tool, cases = await test_tool(source, now)
    ref = tool_key(tool)
    known = stored_tool(state, ref)
    require(known is None or known == source, "version_conflict")
    found = {
        contract.contract_id: (contract, program, old)
        for contract, program, old in await asyncio.to_thread(tool_users, config, tool.header.id)
    }
    users = [
        {
            "contract_id": key,
            "inputs": {i.name: i.ref for i in contract.inputs},
            "settings": contract.parameters,
        }
        for key, (contract, _, _) in found.items()
    ]
    wanted = body.get("bindings", users)
    ids = selected(wanted)
    bindings: list[Data] = []
    programs: dict[str, Program] = {}
    for item in wanted:
        key = item["contract_id"]
        require(key in found and key not in programs, "contract_conflict")
        contract, program, old = found[key]
        if old != ref:
            name = f"{program.spec.id}@{program.spec.version}"
            row = state.peek("extension_version", name) or {}
            text = rewritten(program, old, ref, source, row.get("tools", program.spec.lock))
            program = await asyncio.to_thread(compile_blueprint, text)
        await verify(program, now)
        programs[key] = program
        bindings.append(
            {
                "contract_id": key,
                "inputs": item.get("inputs", {i.name: i.ref for i in contract.inputs}),
                "settings": item.get("settings", contract.parameters),
                "blueprint": definition(program).blueprint,
                "target": f"{program.spec.id}@{program.spec.version}",
            }
        )
    proposed = await asyncio.to_thread(
        candidate, config, [(programs[e["contract_id"]], [e]) for e in bindings], runtime
    )
    effects, comparison, promises = await compare(runtime, state, config, proposed, ids, programs)
    effects["ranges"] = promises
    plan = plan_for(
        runtime,
        state,
        actor,
        "tool:" + ref,
        digest(source),
        source,
        bindings,
        users,
        effects,
        comparison,
        cases,
        tool.header.model_dump(mode="json", include={"text", "inputs", "outputs", "settings"}),
    )
    plan.update(kind="tool", category=category(tool))
    if "inputs" in body and not hasattr(tool, "libraries"):
        moment = instant(body["now"]) if "now" in body else now
        plan["simulation"] = tool.evaluate(
            body["inputs"], body.get("settings", {}), body.get("state", {}), moment
        )
    return sealed(plan), proposed


def public(plan: Data) -> Data:
    return {k: v for k, v in plan.items() if k not in {"actor", "source", "bindings", "tools"}}


def read(runtime: Runtime, action: str, body: Data, actor: str) -> Data:
    state = runtime.state
    key = body.get("target", "")
    if action == "list":
        versions = [
            {
                **{k: row[k] for k in ("id", "version", "name", "digest")},
                "kind": row.get("kind", "blueprint"),
                **({"category": row["category"]} if "category" in row else {}),
            }
            for row in [
                *state.tables["extension_version"].values(),
                *(
                    row
                    for key, row in configured(runtime.config).items()
                    if key not in state.tables["extension_version"]
                ),
            ]
        ]
        return {
            "revision": state.active_revision,
            "versions": versions,
            "library": {
                "tools": [
                    {
                        "target": "tool:" + ref,
                        "category": category(load_tool(source)),
                        "name": load_tool(source).header.text.name,
                    }
                    for ref, source in sorted(library.tools().items())
                ],
                "recipes": [
                    {"target": f"{head['id']}@{head['version']}", "name": head["text"]["name"]}
                    for head in map(parse_blueprint, library.recipes())
                ],
            },
            "contracts": [
                {"name": c.display_name, "id": c.contract_id, "version": c.type_version}
                for c in runtime.config.contracts
                if c.type_id.startswith("blueprint.")
            ]
            if runtime.config
            else [],
            "sources": [
                {"ref": s.source_id, "name": s.display_name} for s in runtime.config.sources
            ]
            if runtime.config
            else [],
            "drafts": [
                {"draft_id": k, "edit_no": v["edit_no"]}
                for k, v in state.tables["extension_draft"].items()
                if v["actor"] == actor
            ],
            "pending": [
                {"pending_id": k, "display_revision": v["display_revision"], **public(v["plan"])}
                for k, v in state.tables["extension_pending"].items()
                if actor == HUMAN or actor == v["plan"]["actor"]
            ],
        }
    if action == "receipt":
        receipt = by_id(state, "receipt", body["request_id"])
        require(receipt["actor"] == actor or actor == HUMAN, "access_denied")
        return receipt
    if action == "explain":
        binding = state.peek("extension_binding", key)
        if binding is None:
            if runtime.config is None:
                raise ValueError("not_found")
            binding = configured_target(runtime.config, key)
        node = state.peek("node_state", key) or {}
        return {
            "binding": binding,
            "trace": node.get("rules", {}).get("blueprint", {}),
            "answer": state.peek("contract_state_current", key),
        }
    if action == "show" and body.get("draft_id"):
        draft = by_id(state, "draft", body["draft_id"])
        require(draft["actor"] == actor, "access_denied")
        return draft
    version = version_of(state, key, runtime.config)
    if action == "export":
        return {
            "kind": "extension_bundle",
            "interface": 1,
            "entries": [{k: version[k] for k in ("source", "digest")}]
            + [
                {"source": source, "digest": digest(source)}
                for _, source in sorted(version.get("tools", {}).items())
            ],
        }
    return version


def show_view(runtime: Runtime, body: Data, actor: str) -> Data:
    """A saved query on current answers. It reads only and hides what you may not see."""
    config = runtime.config
    if config is None:
        raise ValueError("registry_required")
    contract = next((c for c in config.contracts if c.contract_id == body.get("target")), None)
    if contract is None or family(contract.type_id) is None:
        raise ValueError("not_found")
    program = definition_program(config, contract.type_id, contract.type_version)
    attached = program.attached("view")
    require(attached, "not_found")
    rows = view_rows(runtime.state, config, program)
    role = "admin" if actor == HUMAN else "user"
    now = runtime.clock.now_utc()
    views = []
    for item, tool in attached:
        outcome = tool.evaluate({"rows": rows[:ITEMS], "role": role}, {}, {}, now)
        require(outcome["status"] == "valid", str(outcome["reason"]))
        views.append({"tool": item.use, **outcome["outputs"]})
    return {"views": views, "rows_truncated": len(rows) > ITEMS}


def suggest(runtime: Runtime, body: Data) -> Data:
    """Device profiles propose a source per role. Two fitting ones stay your choice."""
    config = runtime.config
    if config is None:
        raise ValueError("registry_required")
    target = body.get("target", "")
    version = version_of(runtime.state, target, config)
    if version.get("kind") == "tool":
        tool = load_tool(version["source"])
        require(category(tool) == "device_profile", "not_found")
        found = [("tool:" + tool_key(tool), tool)]
    else:
        program = compiled(version["source"], version.get("tools", {}))
        found = [(item.use, tool) for item, tool in program.attached("device_profile")]
    require(found, "not_found")
    rows = source_rows(config)
    results = []
    for name, tool in found:
        if not isinstance(tool, Tool):
            raise ValueError("not_found")
        kinds = {(slot.sensor_kind, slot.unit) for slot in tool.spec.roles.values()}
        fitting = [
            row
            for row in rows
            if any(
                kind in (None, row["sensor_kind"]) and unit in (None, row["unit"])
                for kind, unit in kinds
            )
        ]
        require(len(fitting) <= ITEMS, "plan_limit")
        outcome = tool.evaluate(
            {"sources": fitting, "choices": body.get("choices", {})},
            {},
            {},
            runtime.clock.now_utc(),
        )
        results.append(
            {
                "tool": name,
                "status": outcome["status"],
                "reason": outcome["reason"],
                "assignment": outcome["outputs"].get("assignment", {}),
            }
        )
    return {"suggestions": results}


async def execute(runtime: Runtime, action: str, body: Data, actor: str) -> Data:
    require(action in ACTIONS, "unknown_action")
    key_role(runtime.state, actor)
    if action == "uses":
        target = body.get("target")
        if not isinstance(target, str):
            return {"contracts": []}
        if not target.startswith("tool:"):
            owners = set(await runtime.store.extension_owners(target))
            if target in configured(runtime.config):
                owners |= {
                    c.contract_id
                    for c in runtime.config.contracts  # type: ignore[union-attr]
                    if f"{family(c.type_id)}@{c.type_version}" == target
                    and runtime.state.peek("extension_binding", c.contract_id) is None
                }
            return {"contracts": sorted(owners)}
        config, ref = runtime.config, target[5:]
        users = tool_users(config, ref.split("@")[0]) if config else []
        return {"contracts": sorted(c.contract_id for c, _, locked in users if locked == ref)}
    if action in ("list", "receipt", "show", "explain", "export"):
        return read(runtime, action, body, actor)
    if action == "view":
        return show_view(runtime, body, actor)
    if action == "suggest":
        return suggest(runtime, body)
    if "base_revision" in body:
        require(body["base_revision"] == runtime.state.active_revision, "revision_conflict")
    if body.get("dry_run") is True and action not in (
        "check",
        "test",
        "preview",
        "stage",
        "activate",
        "rollback",
        "simulate",
        "replay",
    ):
        raise ValueError("invalid_dry_run")
    if action == "import":
        bundle = body["bundle"]
        require(
            bundle["kind"] == "extension_bundle"
            and bundle["interface"] == 1
            and 1 <= len(bundle["entries"]) <= 33,
            "unsupported_interface",
        )
        entry, *others = bundle["entries"]
        tools = {}
        for other in others:
            require(other["digest"] == digest(other["source"]), "digest_mismatch")
            tools[tool_key(load_tool(other["source"]))] = other["source"]
        require(entry["digest"] == digest(entry["source"], tools), "digest_mismatch")
        body = {"source": entry["source"], **({"tools": tools} if tools else {})}
        await preview(runtime, {**body, "bindings": []}, actor)
        action = "create"
    if body.get("dry_run") is True or action in (
        "check",
        "test",
        "simulate",
        "replay",
        "preview",
        "stage",
    ):
        plan, _ = await preview(runtime, body, actor)
        if body.get("dry_run") is True or action not in ("preview", "stage"):
            return public(plan)
        return dict(await runtime.submit("extension_write", (action, actor, body, plan, None)))
    new_config = None
    plan = {}
    if action in ("activate", "rollback", "accept"):
        request = body["request_id"]
        require(isinstance(request, str) and 1 <= len(request) <= 128, "request_id_required")
        old = runtime.state.peek("extension_receipt", request)
        if old:
            require(
                old["actor"] == actor and old["request_digest"] == checksum(body),
                "request_conflict",
            )
            return dict(old)
        if action == "accept":
            require(actor == HUMAN, "access_denied")
            card = by_id(runtime.state, "pending", body["pending_id"])
            old_plan = card["plan"]
            key_role(runtime.state, old_plan["actor"])
            plan, new_config = await preview(
                runtime,
                {
                    "source": old_plan["source"],
                    "bindings": old_plan["bindings"],
                    "tools": old_plan.get("tools", {}),
                },
                actor,
            )
        else:
            plan = by_id(runtime.state, "probe", body["plan_id"])
            require(
                plan["actor"] == actor and plan["plan_digest"] == body["plan_digest"],
                "plan_conflict",
            )
            config = runtime.config
            if config is None:
                raise ValueError("registry_required")
            new_config = await asyncio.to_thread(proposed_from, config, plan, runtime)
    return dict(await runtime.submit("extension_write", (action, actor, body, plan, new_config)))


async def write(
    runtime: Runtime,
    state: State,
    operation: str,
    payload: Any,
    now: datetime,
    config: RegistryConfig | None,
) -> Data:
    action, actor, body, plan, new = payload
    mode = key_role(state, actor)
    tables = state.tables
    policy = tables["extension_policy"]
    cards = tables["extension_pending"]
    probes = tables["extension_probe"]
    if action in ("activate", "rollback", "accept"):
        duplicate = state.peek("extension_receipt", body["request_id"])
        if duplicate:
            require(
                duplicate["actor"] == actor and duplicate["request_digest"] == checksum(body),
                "request_conflict",
            )
            return dict(duplicate)
    if action in ("access", "policy"):
        require(actor == HUMAN, "access_denied")
        if action == "access":
            name = body["name"]
            require(
                name in ("cli", "mcp") and body["mode"] in ("off", "prepare", "switch"),
                "invalid_access",
            )
            token = secrets.token_urlsafe(32) if body.get("rotate") else None
            previous = policy.get(name, {})
            fingerprint = checksum(token) if token else previous.get("fingerprint")
            require(fingerprint or body["mode"] == "off", "key_required")
            if body["mode"] == "off" or token:
                for k, v in list(probes.items()):
                    if v["actor"].startswith(name + ":"):
                        del probes[k]
            policy[name] = {
                "mode": body["mode"],
                "fingerprint": fingerprint if body["mode"] != "off" else None,
            }
            result = {"name": name, "mode": body["mode"], "token": token}
        else:
            ids = body["ids"]
            limit = body["limit"]
            require(
                type(limit) is int
                and 1 <= limit <= 1000
                and isinstance(ids, list)
                and all(isinstance(s, str) for s in ids),
                "invalid_policy",
            )
            policy["protected"] = {"ids": sorted(set(ids)), "limit": limit}
            result = dict(policy["protected"])
    elif action == "readers":
        require(actor == HUMAN, "access_denied")
        report = Report.model_validate(
            {**body.get("reader", {}), "contract_id": body.get("contract_id")}
        )
        known = dict(policy.get("readers", {}))
        rows = [r for r in known.get(report.contract_id, []) if r["plugin"] != report.plugin]
        if not body.get("remove"):
            rows.append(report.model_dump(exclude={"contract_id"}))
        require(len(rows) <= 64, "plan_limit")
        known[report.contract_id] = rows
        if not rows:
            del known[report.contract_id]
        policy["readers"] = known
        result = {"contract_id": report.contract_id, "readers": rows}
    elif action in ("create", "edit"):
        key = str(uuid4()) if action == "create" else body["draft_id"]
        edit = 0
        if action == "edit":
            draft = by_id(state, "draft", key)
            require(
                draft["actor"] == actor and draft["edit_no"] == body["edit_no"], "draft_conflict"
            )
            edit = draft["edit_no"]
        source = source_for(state, {"source": body["source"]}, actor)
        tools = offered(state, body, actor) if "tools" in body else {}
        tables["extension_draft"][key] = {
            "actor": actor,
            "edit_no": edit + 1,
            "source": source,
            "base_revision": state.active_revision,
            **({"tools": tools} if tools else {}),
        }
        result = {"draft_id": key, "edit_no": edit + 1}
    elif action in ("withdraw", "reject"):
        key = body["pending_id"]
        card = by_id(state, "pending", key)
        require(card["display_revision"] == body["display_revision"], "pending_conflict")
        require(actor == (HUMAN if action == "reject" else card["plan"]["actor"]), "access_denied")
        del cards[key]
        result = {"pending_id": key, "closed": True}
    else:
        if config is None:
            raise ValueError("registry_required")
        require(state.active_revision == plan["revision"], "revision_conflict")
        require(now < instant(plan["expires_at"]), "plan_expired")
        if action in ("preview", "stage"):
            for k, v in list(probes.items()):
                if now >= instant(v["expires_at"]):
                    del probes[k]
            require(len(probes) < 128, "plan_limit")
            probes[plan["plan_id"]] = plan
            result = public(plan)
            if action == "stage":
                key = str(uuid4())
                cards[key] = {"plan": plan, "display_revision": 1}
                result.update(pending_id=key, display_revision=1)
        else:
            return await switch(runtime, state, config, new, now, action, actor, mode, body, plan)
    await runtime._commit(state)
    return result


async def switch(
    runtime: Runtime,
    state: State,
    config: RegistryConfig,
    new: RegistryConfig,
    now: datetime,
    action: str,
    actor: str,
    mode: str,
    body: Data,
    plan: Data,
) -> Data:
    tables = state.tables
    receipts = tables["extension_receipt"]
    request = body["request_id"]
    ai = actor != HUMAN
    if action == "accept":
        key = body["pending_id"]
        card = by_id(state, "pending", key)
        require(
            actor == HUMAN and body["display_revision"] == card["display_revision"],
            "pending_conflict",
        )
        origin = card["plan"]["actor"]
        key_role(state, origin)
        if card["plan"]["effects"] != plan["effects"]:
            previous = card["plan"]["effects"]
            updated = {**plan, "actor": origin}
            revision = card["display_revision"] + 1
            tables["extension_pending"][key] = {"plan": updated, "display_revision": revision}
            await runtime._commit(state)
            return {
                **public(plan),
                "previous_effects": previous,
                "display_revision": revision,
                "pending_id": key,
            }
        del tables["extension_pending"][key]
    else:
        origin = actor
        current = by_id(state, "probe", body["plan_id"])
        require(current == plan and current["actor"] == actor, "plan_conflict")
        del tables["extension_probe"][body["plan_id"]]
    effects = plan["effects"]
    actual = impact(runtime, state, config, new, effects["selected"])
    require(all(v == effects[k] for k, v in actual.items()), "activation_effects_conflict")
    if ai:
        require(mode == "switch", "access_denied")
        slots_used = sorted(
            instant(v["at"])
            for v in receipts.values()
            if v["ai"] and instant(v["at"]) > now - timedelta(hours=1)
        )
        limit = tables["extension_policy"].get("protected", {}).get("limit", 20)
        limited = len(slots_used) >= limit
        if limited or effects["protected_change"] or plan["verdict"] != "green":
            pending = str(uuid4())
            tables["extension_pending"][pending] = {"plan": plan, "display_revision": 1}
            await runtime._commit(state)
            return {
                "pending_id": pending,
                "display_revision": 1,
                "retry_at": wire(slots_used[-limit] + timedelta(hours=1)) if limited else None,
            }
    target = plan["target"]
    versions = tables["extension_version"]
    if plan.get("kind") == "tool":
        store_tool(versions, plan["source"])
    else:
        tools = plan.get("tools", {})
        spec = compiled(plan["source"], tools).spec
        if target in versions:
            require(versions[target]["digest"] == plan["digest"], "version_conflict")
        else:
            versions[target] = {
                "source": plan["source"],
                "digest": plan["digest"],
                "id": spec.id,
                "version": spec.version,
                "name": spec.text.name,
                "manifest": spec.requires,
                "tree": spec.compute.model_dump(mode="json", by_alias=True),
                **({"tools": tools} if tools else {}),
            }
        for source in tools.values():
            store_tool(versions, source)
    inverse = []
    for item in plan["bindings"]:
        owner = item["contract_id"]
        old = tables["extension_binding"].get(owner)
        inverse.append({"contract_id": owner, "before": old})
        chosen = item.get("target", target)
        tables["extension_binding"][owner] = {
            **{k: v for k, v in item.items() if k != "blueprint"},
            "target": chosen,
            "generation": state.active_revision + 1,
            "since": wire(now),
        }
        tables["extension_dependency"][owner] = {
            "owner": owner,
            "target": chosen,
            "inputs": item["inputs"],
            "state_ref": owner,
        }
    receipt = {
        "request_id": request,
        "request_digest": checksum(body),
        "actor": actor,
        "prepared_by": origin,
        "revision": state.active_revision + 1,
        "target": target,
        "at": wire(now),
        "ai": ai,
        "reason": str(body.get("reason", ""))[:256],
        "inverse": inverse,
        "effects": effects,
    }
    receipts[request] = receipt
    await finish_activation(
        runtime,
        state,
        "extension_switch",
        {"_actor": {"role": "admin", "kind": "extension"}},
        now,
        config,
        new,
        runtime.latches,
        draft=None,
        checked=actual["places"],
    )
    return receipt


slots.OPERATIONS["extension_write"] = slots.Operation(write, state="prepared_activation")
