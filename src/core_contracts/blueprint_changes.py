"""All blueprint and tool clients share this planner and the serial authoring lane."""

import asyncio
import json
import secrets
from contextlib import suppress
from datetime import datetime, timedelta
from itertools import count
from typing import Any, cast
from uuid import uuid4

from . import library, slots
from .authoring import finish_activation
from .blueprint_replay import replay
from .blueprint_runtime import carried, definition, given
from .blueprint_trial import trial, usable
from .extension_actions import (
    ACTIONS,
    HOUR,
    KEYS,
    MODES,
    OVERLAP_MINUTES,
    allowed,
    live_fingerprints,
    refusal,
)
from .extension_documents import (
    described,
    head_of,
    is_shipped_change,
    next_version,
    outline,
    render,
    revised,
    shipped_ids,
    slug,
)
from .extension_tools import (
    above,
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
    together,
    tool_users,
    used_tool,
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
ITEMS = 1024
CARDS = 256


def owner_of(actor: str) -> str:
    """Drafts, cards and receipts belong to the access, plans to exactly one key."""
    return actor.partition(":")[0]


def key_role(state: State, actor: str, now: datetime) -> str:
    if actor == HUMAN:
        return "human"
    name, _, stamp = actor.partition(":")
    entry = state.peek("extension_policy", name)
    known = {checksum(fingerprint) for fingerprint in live_fingerprints(entry, now)}
    require(entry and stamp in known, "access_denied")
    return str(entry["mode"]) if entry else "off"


def authorize(state: State, actor: str, action: str, now: datetime, dry_run: bool) -> str:
    mode = key_role(state, actor, now)
    # A pure trial of a switch is a preview and needs no more than that.
    needed = "preview" if dry_run and action in ("activate", "rollback") else action
    require(actor == HUMAN or allowed(mode, needed), "access_denied")
    return mode


def locked(state: State, actor: str) -> bool:
    """A revoked access voids its open releases. A rotated key does not."""
    entry = state.peek("extension_policy", owner_of(actor)) or {}
    return actor != HUMAN and entry.get("mode", "off") == "off"


def budget(state: State, now: datetime) -> Data:
    """One sliding hour for all keys and transports, left edge open."""
    used = sorted(
        instant(row["at"])
        for row in dict.values(state.tables["extension_receipt"])
        if row["ai"] and instant(row["at"]) > now - HOUR
    )
    limit = (state.peek("extension_policy", "protected") or {}).get("limit", 20)
    full = len(used) >= limit
    return {
        "limit": limit,
        "used": len(used),
        "next_at": wire(used[-limit] + HOUR) if full else None,
    }


def target_marked(state: State, target: str) -> bool:
    """Your mark on a tool ("tool:id") or a blueprint ("blueprint:id") covers all versions."""
    name = target.split("@")[0]
    ids = (state.peek("extension_policy", "protected") or {}).get("ids", [])
    return (name if name.startswith("tool:") else "blueprint:" + name) in ids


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
        require(
            owner_of(draft["actor"]) == owner_of(actor) and draft["edit_no"] == body["edit_no"],
            "draft_conflict",
        )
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


def edited(state: State, body: Data, actor: str, config: RegistryConfig | None) -> Data:
    """Changed fields become a file again, under the next free version of their id."""
    document = body["document"]
    require(isinstance(document, dict), "invalid_definition")
    rest = {k: v for k, v in body.items() if k != "document"}
    base = source_for(state, rest, actor, config)
    tools = {**head_of(base).get("lock", {}), **offered(state, rest, actor, config)}
    text = base
    if document != outline(base)["document"]:
        number = next_version(state, config, document, is_tool(base))
        swap = head_of(base).get("swap")
        text = render({**document, "version": number, **({"swap": swap} if swap else {})}, base)
    rest = {k: v for k, v in rest.items() if k not in ("target", "source", "tools")}
    return {**rest, "source": text, **({"tools": tools} if tools else {})}


def begun(state: State, body: Data, actor: str, config: RegistryConfig | None) -> Data:
    """A new file of your own: a small beginning or a copy, under a free id and your name."""
    name, start = body["copy"], body.get("start")
    require(isinstance(name, str) and 1 <= len(name.strip()) <= 80, "name_required")
    if start is None:
        source = source_for(state, body, actor, config)
        tools = {**head_of(source).get("lock", {}), **offered(state, body, actor, config)}
    else:
        require(start in library.starts(), "unknown_option")
        source, tools = library.starts()[start], {}
    taken = set(shipped_ids(True)) | set(shipped_ids(False))
    taken |= {row["id"] for row in dict.values(state.tables["extension_version"])}
    if config:
        taken |= {item.type_id.split(".")[1] for item in config.definitions if item.blueprint}
    for draft in dict.values(state.tables["extension_draft"]):
        with suppress(ValueError, KeyError, TypeError, StopIteration):
            taken.add(head_of(draft["source"])["id"])
    base = slug(name) or "eigenes"
    free = (f"{base}_{number}" if number > 1 else base for number in count(1))
    tool_id = next(candidate for candidate in free if candidate not in taken)
    text = revised(source, version=1, tool_id=tool_id, name=name.strip())
    return {"source": text, **({"tools": tools} if tools else {})}


def renumbered(state: State, body: Data, config: RegistryConfig | None) -> Data:
    """Your text under the next free number, so it never collides with a stored version."""
    source = source_for(state, {"source": body["source"]}, HUMAN)
    rest = {k: v for k, v in body.items() if k != "renumber"}
    try:
        head = head_of(source)
        stored = shipped(state, key := f"{head['id']}@{head['version']}")
        stored = stored or state.peek("extension_version", key)
        number = next_version(state, config, head, is_tool(source))
        if number != head["version"] and not (stored and stored["source"] == source):
            rest["source"] = revised(source, version=number)
    except ValueError, KeyError, TypeError, StopIteration:
        # A half-finished text is kept as it is; the check names what is missing.
        pass
    return rest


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
            # An optional source may stay open; the rule then calculates without it.
            needed = {k for k, port in program.spec.inputs.items() if port.required}
            require(
                isinstance(refs, dict) and needed <= refs.keys() <= program.spec.inputs.keys(),
                "missing_binding",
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
    if plan.get("remove"):
        return without(config, plan["remove"], runtime)
    if plan.get("kind") == "tool":
        groups = [(compile_blueprint(e["blueprint"]), [e]) for e in plan["bindings"]]
    else:
        groups = [(compiled(plan["source"], plan.get("tools", {})), plan["bindings"])]
    return candidate(config, groups, runtime)


def without(config: RegistryConfig, ids: list[str], runtime: Runtime) -> RegistryConfig:
    document = storage_document(config)
    document["contracts"] = [c for c in document["contracts"] if c["contract_id"] not in ids]
    return validate_document(document, runtime.types)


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
    protection: list[Data] = [{"code": "marked", "contract": k} for k in effects["protected"]]
    previous = {c.contract_id: c for c in config.contracts}
    promises = {name: promise(programs[name]) for name in ids}
    for c in proposed.contracts:
        name = c.contract_id
        if name not in ids:
            continue
        program = programs[name]
        values = runtime.inspect_inputs(c, proposed, state)
        before = None
        history: Data | None = None
        lookup = runtime._observations(state).evidence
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
                protection.append({"code": "range_changed", "contract": name})
                require(
                    not any(
                        name != other and other in effects["affected"] and other not in ids
                        for other in effects["affected"]
                    ),
                    "incompatible_reader",
                )
            old_values = runtime.inspect_inputs(prev, config, state)
            old_memory = carried(prior, prev.parameters, lineage, json.loads(canonical(remembered)))
            old_refs = {i.name: i.ref for i in prev.inputs}
            seen = given(prior.spec.inputs, old_refs, old_values, lookup, now, old_memory)
            before = await evaluated(prior, seen, prev.parameters, now, old_memory)
            if prior.external or program.external:
                history = {"complete": False, "reason": "python_replay"}
            else:
                history = await replay(runtime, prev, c, prior, program, now)
            if not history["complete"]:
                missing.append({"contract": name, "code": "history_context_missing"})
        memory = carried(program, c.parameters, lineage, json.loads(canonical(remembered)))
        observed = given(
            program.spec.inputs, {i.name: i.ref for i in c.inputs}, values, lookup, now, memory
        )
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
    effects.update(protected_change=bool(protection), protection=protection, issues=missing)
    if setup:
        effects["setup"] = setup
    return effects, comparison, promises


def guard_target(state: State, effects: Data, target: str, source: str) -> None:
    """Marks and shipped files protect the whole plan, whatever it selects."""
    name = target.removeprefix("tool:").split("@")[0]
    if target_marked(state, target):
        effects["protection"].append({"code": "marked", "contract": None})
    if is_shipped_change(source, name):
        effects["protection"].append({"code": "shipped", "contract": None})
    effects["protected_change"] = bool(effects["protection"])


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
    affected = set(effects["affected"])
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
        "names": {
            c.contract_id: c.display_name
            for c in (runtime.config.contracts if runtime.config else [])
            if c.contract_id in affected
        },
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
    if "receipt" in body:
        back = await reversal(runtime, state, config, body["receipt"], actor)
        if "remove" in back:
            return await preview_removal(runtime, state, config, back, actor)
        # Undoing is a new, fully checked switch. A selection of its own needs its own plan.
        body = {**{k: v for k, v in body.items() if k in ("inputs", "settings", "now")}, **back}
    if "document" in body:
        body = edited(state, body, actor, config)
    source = source_for(state, body, actor, config)
    if is_tool(source):
        return await preview_tool(runtime, state, config, body, actor, source)
    now = runtime.clock.now_utc()
    tools = resolve(state, source, offered(state, body, actor, config))
    program = await asyncio.to_thread(compiled, source, tools)
    await verify(program)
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
    guard_target(state, effects, key, source)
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
    if "undoes" in body:
        plan["undoes"] = body["undoes"]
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
    parts = await asyncio.to_thread(together, state, source, offered(state, body, actor, config))
    tool, cases = await test_tool(source, parts)
    ref = tool_key(tool)
    known = stored_tool(state, ref)
    require(known is None or known == source, "version_conflict")
    found = {}
    several = set()
    for contract, program, old in await asyncio.to_thread(tool_users, config, tool.header.id):
        # A chain may use two versions. The newest other one moves; the rest stays as it is.
        if contract.contract_id in found:
            several.add(contract.contract_id)
            if old == ref:
                continue
        found[contract.contract_id] = contract, program, old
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
    before: dict[str, str] = {}
    for item in wanted:
        key = item["contract_id"]
        require(key in found and key not in programs, "contract_conflict")
        contract, program, old = found[key]
        if old != ref:
            name = f"{program.spec.id}@{program.spec.version}"
            row = state.peek("extension_version", name) or {}
            text = rewritten(program, old, ref, parts, row.get("tools", program.spec.lock))
            program = await asyncio.to_thread(compile_blueprint, text)
        await verify(program)
        programs[key] = program
        if key not in several:
            before[key] = old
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
    if found_tools := await above(state, tool.header.id, ref, source, now):
        effects["tools"] = found_tools
    guard_target(state, effects, "tool:" + ref, source)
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
    plan.update(kind="tool", category=category(tool), previous_tools=before)
    if len(parts) > 1:
        plan["tools"] = {name: text for name, text in parts.items() if name != ref}
    if "undoes" in body:
        plan["undoes"] = body["undoes"]
    if "inputs" in body:
        moment = instant(body["now"]) if "now" in body else now
        settings = body.get("settings", {})
        plan["simulation"] = await used_tool(
            tool, body["inputs"], settings, moment, body.get("state", {})
        )
    return sealed(plan), proposed


def settled(state: State, config: RegistryConfig, receipt: Data) -> bool:
    """Only the latest switch of its contracts can be undone, on today's state."""
    present = {c.contract_id for c in config.contracts}
    for row in receipt["inverse"]:
        binding = state.peek("extension_binding", row["contract_id"])
        if row["contract_id"] in receipt.get("removed", []):
            if row["contract_id"] in present:
                return False
        elif (
            row["contract_id"] not in present
            or not binding
            or binding["generation"] != receipt["revision"]
        ):
            return False
    return True


async def reversal(
    runtime: Runtime, state: State, config: RegistryConfig, request: str, actor: str
) -> Data:
    """The way back a receipt recorded, as the input of an ordinary preview."""
    receipt = by_id(state, "receipt", request)
    require(actor == HUMAN or owner_of(receipt["actor"]) == owner_of(actor), "access_denied")
    rows = receipt["inverse"]
    require(rows, "rollback_unavailable")
    require(settled(state, config, receipt), "rollback_conflict")
    base: Data = {"undoes": request, "receipt": request}
    if all(row["before"] is None for row in rows):
        return {**base, "remove": [row["contract_id"] for row in rows]}
    require(all(row["before"] for row in rows), "rollback_unavailable")
    del base["receipt"]
    if receipt["target"].startswith("tool:"):
        targets = {row.get("tool") for row in rows}
        require(len(targets) == 1 and None not in targets, "rollback_unavailable")
        chosen = [
            {
                "contract_id": row["contract_id"],
                "inputs": row["before"]["inputs"],
                "settings": row["before"].get("settings", {}),
            }
            for row in rows
        ]
        return {**base, "target": f"tool:{targets.pop()}", "bindings": chosen}
    targets = {row["before"]["target"] for row in rows}
    require(len(targets) == 1, "rollback_unavailable")
    target = targets.pop()
    version = version_of(state, target, config)
    program = await asyncio.to_thread(compiled, version["source"], version.get("tools", {}))
    current = {c.contract_id: c for c in config.contracts}
    chosen = []
    for row in rows:
        entry = {
            "contract_id": row["contract_id"],
            "inputs": row["before"]["inputs"],
            "settings": row["before"].get("settings", {}),
        }
        contract = current.get(row["contract_id"])
        if contract is None:
            entry["name"] = row.get("name") or program.spec.text.name
        else:
            prior = await asyncio.to_thread(
                definition_program, config, contract.type_id, contract.type_version
            )
            held = (state.peek("extension_binding", contract.contract_id) or {}).get("migrated", {})
            today = {**entry, "settings": contract.parameters}
            now = runtime.clock.now_utc()
            if moved_settings(prior, program, today, contract.parameters, held, now) is not today:
                # A declared move carries today's settings back instead of old ones.
                entry = today
        chosen.append(entry)
    return {**base, "target": target, "bindings": chosen}


async def preview_removal(
    runtime: Runtime, state: State, config: RegistryConfig, back: Data, actor: str
) -> tuple[Data, RegistryConfig]:
    """Undoing the first use takes the new contract away again. Always your decision."""
    ids = back["remove"]
    receipt = by_id(state, "receipt", back["receipt"])
    version = version_of(state, receipt["target"], config)
    proposed = await asyncio.to_thread(without, config, ids, runtime)
    effects = impact(runtime, state, config, proposed, ids)
    require(set(effects["affected"]) == set(ids), "rollback_in_use")
    protection = [{"code": "marked", "contract": k} for k in effects["protected"]]
    protection += [{"code": "removal", "contract": k} for k in sorted(ids)]
    effects.update(protected_change=True, protection=protection, issues=[], ranges={})
    comparison = {
        key: {
            "before": (state.peek("node_state", key) or {})
            .get("rules", {})
            .get("blueprint", {})
            .get("result"),
            "history": None,
            "after": None,
        }
        for key in ids
    }
    program = await asyncio.to_thread(compiled, version["source"], version.get("tools", {}))
    plan = plan_for(
        runtime,
        state,
        actor,
        receipt["target"],
        version["digest"],
        version["source"],
        [],
        [],
        effects,
        comparison,
        program.tested,
        program.spec.model_dump(
            mode="json", by_alias=True, include={"text", "inputs", "outputs", "settings"}
        ),
    )
    plan.update(remove=ids, receipt=back["receipt"], undoes=back["undoes"])
    return sealed(plan), proposed


def differences(old: Data, new: Data) -> list[Data]:
    return [
        {"key": key, "before": old.get(key), "after": new.get(key)}
        for key in sorted(old.keys() | new.keys())
        if old.get(key) != new.get(key)
    ]


def replanned(plan: Data) -> Data:
    """The stored content and selection of a card as the input of a fresh preview."""
    if plan.get("remove"):
        return {"receipt": plan["receipt"]}
    body = {"source": plan["source"], "tools": plan.get("tools", {})}
    if "undoes" in plan:
        body["undoes"] = plan["undoes"]
    return body if plan["bindings"] is None else {**body, "bindings": plan["bindings"]}


def failed_plan(state: State, body: Data, actor: str, config: RegistryConfig | None) -> Data:
    """What a card can show about a file that did not pass."""
    if "document" in body:
        body = edited(state, body, actor, config)
    source = source_for(state, body, actor, config)
    try:
        head = head_of(source)
        text = {key: str(head["text"][key])[:512] for key in ("name", "help")}
        target = f"{'tool:' if is_tool(source) else ''}{head['id']}@{int(head['version'])}"
    except ValueError, KeyError, TypeError, StopIteration:
        text, target = {"name": "", "help": ""}, ""
    return {
        "actor": actor,
        "target": target,
        "source": source,
        "tools": offered(state, body, actor, config),
        "bindings": body.get("bindings"),
        "users": [],
        "verdict": "failed",
        "effects": {"affected": [], "selected": [], "issues": [], "protected_change": False},
        "comparison": {},
        "cases": [],
        "form": {"text": text, "inputs": {}, "outputs": {}, "settings": {}},
    }


def public(plan: Data) -> Data:
    return {k: v for k, v in plan.items() if k not in {"actor", "source", "bindings", "tools"}}


def card_row(state: State, key: str, card: Data) -> Data:
    """A waiting card. It never expires; only its short-lived plan does."""
    plan = card["plan"]
    return {
        "pending_id": key,
        "display_revision": card["display_revision"],
        "origin": owner_of(plan["actor"]),
        "locked": locked(state, plan["actor"]),
        **{k: card.get(k) for k in ("at", "reason", "retry_at", "failure", "changes")},
        **public(plan),
    }


async def read_library(runtime: Runtime) -> None:
    """Read every stored file once after a start, so the first list does not wait for it."""
    sources = [str(v["source"]) for v in dict.values(runtime.state.tables["extension_version"])]
    for source in (*sources, *library.tools().values(), *library.recipes()):
        await asyncio.to_thread(described, source)


def overview(runtime: Runtime, actor: str) -> Data:
    state, config, now = runtime.state, runtime.config, runtime.clock.now_utc()
    marks = set((state.peek("extension_policy", "protected") or {}).get("ids", []))
    locks: dict[tuple[str, int], list[str]] = {}
    contracts = []
    uses: dict[str, int] = {}
    if config:
        for item in config.definitions:
            if item.blueprint and family(item.type_id):
                # Prisma writes this text itself, always as canonical JSON.
                locks[(item.type_id, item.type_version)] = sorted(
                    json.loads(item.blueprint).get("lock", {})
                )
        for c in config.contracts:
            if (name := family(c.type_id)) is None:
                continue
            target, tools = f"{name}@{c.type_version}", locks.get((c.type_id, c.type_version), [])
            for ref in (target, *("tool:" + tool for tool in tools)):
                uses[ref] = uses.get(ref, 0) + 1
            contracts.append(
                {
                    "name": c.display_name,
                    "id": c.contract_id,
                    "version": c.type_version,
                    "target": target,
                    "tools": tools,
                    "protected": c.contract_id in marks,
                }
            )

    def row(target: str, source: str) -> Data:
        name = target.removeprefix("tool:").split("@")[0]
        mark = "tool:" + name if target.startswith("tool:") else "blueprint:" + name
        return {
            "target": target,
            "uses": uses.get(target, 0),
            "mark": mark,
            "protected": mark in marks,
            **described(source),
        }

    stored = dict.values(state.tables["extension_version"])
    known = {
        f"{'tool:' if v.get('kind') == 'tool' else ''}{v['id']}@{v['version']}": v for v in stored
    }
    known |= {k: v for k, v in configured(config).items() if k not in known}
    return {
        "revision": state.active_revision,
        "versions": [
            {
                **{k: v[k] for k in ("id", "version", "name", "digest")},
                "kind": v.get("kind", "blueprint"),
                **({"category": v["category"]} if "category" in v else {}),
                **row(target, v["source"]),
            }
            for target, v in known.items()
        ],
        "library": {
            "tools": [
                {
                    "category": category(load_tool(source)),
                    "name": load_tool(source).header.text.name,
                    **row("tool:" + ref, source),
                }
                for ref, source in sorted(library.tools().items())
            ],
            "recipes": [
                {"name": head["text"]["name"], **row(f"{head['id']}@{head['version']}", source)}
                for source in library.recipes()
                for head in (head_of(source),)
            ],
        },
        "contracts": contracts,
        "sources": [
            {
                "ref": s.source_id,
                "name": s.display_name,
                "type": s.value_schema.type if s.value_schema else None,
                "unit": s.value_schema.unit if s.value_schema else None,
            }
            for s in config.sources
        ]
        if config
        else [],
        "drafts": [
            {
                "draft_id": k,
                "edit_no": v["edit_no"],
                "name": v.get("name", ""),
                "version": v.get("version"),
            }
            for k, v in dict.items(state.tables["extension_draft"])
            if owner_of(v["actor"]) == owner_of(actor)
        ],
        "pending": [
            card_row(state, k, v)
            for k, v in dict.items(state.tables["extension_pending"])
            if actor == HUMAN or owner_of(actor) == owner_of(v["plan"]["actor"])
        ],
        "budget": budget(state, now),
        **({"access": access_rows(state, now), "marks": sorted(marks)} if actor == HUMAN else {}),
    }


def access_rows(state: State, now: datetime) -> list[Data]:
    """What you may see of an access: never a key and never its check value."""
    rows = []
    for name in KEYS:
        entry = state.peek("extension_policy", name) or {}
        until = (entry.get("previous") or {}).get("until")
        rows.append(
            {
                "name": name,
                "mode": entry.get("mode", "off"),
                "issued": bool(entry.get("fingerprint")),
                "issued_at": entry.get("issued_at"),
                "overlap_until": until if len(live_fingerprints(entry, now)) > 1 else None,
            }
        )
    return rows


PAGE = 50


def difference(state: State, config: RegistryConfig | None, before: Data, after: Data) -> Data:
    """What a switch changed for one contract, read from the two stored versions.

    `values` are settings with another value, `parts` everything else of the blueprint
    that works differently. Names and help texts alone are no change of behaviour.
    """
    try:
        rows = [version_of(state, row["target"], config) for row in (before, after)]
        heads = [head_of(row["source"]) for row in rows]
    except ValueError:
        return {"missing": True}
    # A tool version is part of the step that uses it, so the steps cover the tools too.
    keys = ("inputs", "compute", "outputs", "state", "schedule", "requires", "attach")
    parts = [key for key in keys if (heads[0].get(key) or None) != (heads[1].get(key) or None)]
    ports = [head.get("settings") or {} for head in heads]
    shapes = [
        {
            name: {
                k: v
                for k, v in port.items()
                if v is not None and k not in ("default", "label", "help")
            }
            for name, port in side.items()
        }
        for side in ports
    ]
    if shapes[0] != shapes[1]:
        parts.append("settings")
    values = []
    for name, port in ports[1].items():
        if name not in ports[0]:
            continue
        was = before.get("settings", {}).get(name, ports[0][name].get("default"))
        now = after.get("settings", {}).get(name, port.get("default"))
        if was != now:
            unit = port.get("unit")
            values.append({"label": port["label"], "unit": unit, "before": was, "after": now})
    return {"values": values, "parts": parts}


def switched(state: State, receipt: Data, contract_id: str) -> Data | None:
    """What a contract ran right after this switch: the next switch kept it, or it still runs."""
    later = sorted(
        (
            row
            for row in dict.values(state.tables["extension_receipt"])
            if row["revision"] > receipt["revision"]
        ),
        key=lambda row: row["revision"],
    )
    for row in later:
        for entry in row["inverse"]:
            if entry["contract_id"] == contract_id:
                return cast("Data | None", entry["before"])
    binding = state.peek("extension_binding", contract_id)
    if binding and binding.get("generation") == receipt["revision"]:
        return dict(binding)
    return None


def activity(runtime: Runtime, body: Data, actor: str) -> Data:
    """Finished switches, newest first: who prepared, who released, what changed, why."""
    state, config = runtime.state, runtime.config
    offset = body.get("offset", 0)
    require(type(offset) is int and offset >= 0, "invalid_definition")
    mine = [
        row
        for row in dict.values(state.tables["extension_receipt"])
        if actor == HUMAN
        or owner_of(actor) in (owner_of(row["actor"]), owner_of(row["prepared_by"]))
    ]
    mine.sort(key=lambda row: row["revision"], reverse=True)
    names = {c.contract_id: c.display_name for c in config.contracts} if config else {}
    undone = {row["undoes"] for row in mine if row.get("undoes")}

    def number(ref: str | None) -> int | None:
        return int(ref.split("@")[1]) if ref else None

    def compared(entry: Data, receipt: Data) -> Data | None:
        if not entry["before"] or entry["contract_id"] in receipt.get("removed", []):
            return None
        after = switched(state, receipt, entry["contract_id"])
        return difference(state, config, entry["before"], after) if after else {"missing": True}

    items = []
    for row in mine[offset : offset + PAGE]:
        version = version_of(state, row["target"], config)
        tool = row["target"].startswith("tool:")
        removed = row.get("removed", [])
        items.append(
            {
                "request_id": row["request_id"],
                "at": row["at"],
                "ai": row["ai"],
                "by": owner_of(row["actor"]),
                "prepared_by": owner_of(row["prepared_by"]),
                "reason": row["reason"],
                "revision": row["revision"],
                "target": row["target"],
                "name": version["name"],
                "version": version["version"],
                "contracts": [
                    {
                        "id": entry["contract_id"],
                        "name": names.get(entry["contract_id"]) or entry.get("name"),
                        "before": number(
                            entry.get("tool") if tool else (entry["before"] or {}).get("target")
                        ),
                        "after": None if entry["contract_id"] in removed else number(row["target"]),
                        # A tool switch changes no setting of the blueprint; its versions say it.
                        "difference": None if tool else compared(entry, row),
                    }
                    for entry in row["inverse"]
                ],
                "undo": "done"
                if row["request_id"] in undone
                else "none"
                if not row["inverse"]
                else "possible"
                if config and settled(state, config, row)
                else "newer",
            }
        )
    more = offset + PAGE
    return {
        "items": items,
        "next_offset": more if more < len(mine) else None,
        "budget": budget(state, runtime.clock.now_utc()),
    }


def explained(runtime: Runtime, key: str) -> Data:
    state, config = runtime.state, runtime.config
    if config is None:
        raise ValueError("not_found")
    binding = state.peek("extension_binding", key) or configured_target(config, key)
    contract = next((c for c in config.contracts if c.contract_id == key), None)
    if contract is None or family(contract.type_id) is None:
        raise ValueError("not_found")
    program = definition_program(config, contract.type_id, contract.type_version)
    sources = {s.source_id: s.display_name for s in config.sources}
    return {
        "binding": binding,
        "trace": (state.peek("node_state", key) or {}).get("rules", {}).get("blueprint", {}),
        "answer": state.peek("contract_state_current", key),
        "name": contract.display_name,
        "form": program.spec.model_dump(
            mode="json", by_alias=True, include={"text", "inputs", "outputs", "settings"}
        ),
        "sources": {i.name: sources.get(i.ref) for i in contract.inputs},
        "settings": {
            k: contract.parameters.get(k, port.default) for k, port in program.spec.settings.items()
        },
        "versions": [
            {
                "kind": "blueprint",
                "target": f"{program.spec.id}@{program.spec.version}",
                "name": program.spec.text.name,
                "version": program.spec.version,
            },
            *(
                {
                    "kind": "tool",
                    "target": "tool:" + ref,
                    "name": tool.header.text.name,
                    "version": tool.header.version,
                }
                for ref, tool in program.tools.items()
            ),
        ],
    }


def read(runtime: Runtime, action: str, body: Data, actor: str) -> Data:
    state = runtime.state
    key = body.get("target", "")
    if action == "list":
        if body.get("only") == "pending":
            cards = dict.values(state.tables["extension_pending"])
            mine = [c for c in cards if owner_of(actor) in (HUMAN, owner_of(c["plan"]["actor"]))]
            return {"revision": state.active_revision, "waiting": len(mine)}
        return overview(runtime, actor)
    if action == "activity":
        return activity(runtime, body, actor)
    if action == "receipt":
        receipt = by_id(state, "receipt", body["request_id"])
        require(owner_of(receipt["actor"]) == owner_of(actor) or actor == HUMAN, "access_denied")
        return receipt
    if action == "explain":
        return explained(runtime, key)
    if action == "show" and body.get("draft_id"):
        draft = by_id(state, "draft", body["draft_id"])
        require(owner_of(draft["actor"]) == owner_of(actor), "access_denied")
        return {**draft, **(outline(draft["source"]) if body.get("outline") else {})}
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
    return {**version, **(outline(version["source"]) if body.get("outline") else {})}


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
    dry_run = body.get("dry_run") is True
    authorize(runtime.state, actor, action, runtime.clock.now_utc(), dry_run)
    # Set by the service alone: which receipt a switch undoes.
    body = {k: v for k, v in body.items() if k != "undoes"}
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
    if action in ("list", "receipt", "show", "explain", "export", "activity"):
        return read(runtime, action, body, actor)
    if action in ("view", "query"):
        return show_view(runtime, body, actor)
    if action == "suggest":
        return suggest(runtime, body)
    if action == "usable":
        rows = await asyncio.to_thread(usable, runtime, runtime.state)
        if actor != HUMAN:  # an access learns what exists, not what the house reports
            rows = [{k: v for k, v in row.items() if k not in ("value", "at")} for row in rows]
        return {"rows": rows}
    if action == "trial":
        state, config = runtime.state, runtime.config
        if "document" in body:
            body = await asyncio.to_thread(edited, state, body, actor, config)
        source = source_for(state, body, actor, config)
        return await trial(runtime, source, offered(state, body, actor, config), body)
    if action == "equivalence":
        from .replacement_check import check

        return await check(runtime)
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
    if action == "create" and "copy" in body:
        body = await asyncio.to_thread(begun, runtime.state, body, actor, runtime.config)
    if action in ("create", "edit") and body.get("renumber") is True:
        body = await asyncio.to_thread(renumbered, runtime.state, body, runtime.config)
    if action in ("create", "edit") and "document" in body:
        body = await asyncio.to_thread(edited, runtime.state, body, actor, runtime.config)
    if body.get("dry_run") is True or action in (
        "check",
        "test",
        "simulate",
        "replay",
        "preview",
        "stage",
    ):
        try:
            plan, _ = await preview(runtime, body, actor)
        except (TypeError, KeyError, ValueError) as error:
            issue = refusal(error)
            if action != "stage" or dry_run or actor == HUMAN or issue["code"] in TRANSIENT:
                raise
            # Your list shows what a helper could not finish, and why.
            stub = failed_plan(runtime.state, body, actor, runtime.config)
            return dict(
                await runtime.submit(
                    "extension_write", ("stage_failed", actor, {**body, "issue": issue}, stub, None)
                )
            )
        if body.get("dry_run") is True or action not in ("preview", "stage"):
            # A check can run for a while: an access locked or a key ended meanwhile gets nothing.
            authorize(runtime.state, actor, action, runtime.clock.now_utc(), dry_run)
            return public(plan)
        return dict(await runtime.submit("extension_write", (action, actor, body, plan, None)))
    new_config = None
    plan = {}
    if action == "recheck":
        card = by_id(runtime.state, "pending", body["pending_id"])
        plan, new_config = await fresh(runtime, card["plan"], body, actor)
        if new_config is None:
            return plan
    if action in ("activate", "rollback", "accept"):
        request = body["request_id"]
        require(isinstance(request, str) and 1 <= len(request) <= 128, "request_id_required")
        old = runtime.state.peek("extension_receipt", request)
        if old:
            require(
                owner_of(old["actor"]) == owner_of(actor)
                and old["request_digest"] == checksum(body),
                "request_conflict",
            )
            return dict(old)
        if action == "accept":
            card = by_id(runtime.state, "pending", body["pending_id"])
            require(card["display_revision"] == body["display_revision"], "pending_conflict")
            require(not locked(runtime.state, card["plan"]["actor"]), "origin_locked")
            require(not card.get("failure"), "pending_failed")
            plan, new_config = await fresh(runtime, card["plan"], body, actor)
            if new_config is None:
                return plan
        elif "plan_id" not in body:
            # One command of a key plans and switches; you always see the preview first.
            require(actor != HUMAN, "plan_conflict")
            plan, new_config = await preview(runtime, body, actor)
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


# Something moved on while checking. That is no finding about the content.
TRANSIENT = {"revision_conflict", "draft_conflict", "access_denied"}


async def fresh(
    runtime: Runtime, stored: Data, body: Data, actor: str
) -> tuple[Data, RegistryConfig | None]:
    """Check a card again on today's state. A new error stays on the card and blocks it."""
    try:
        return await preview(runtime, replanned(stored), actor)
    except (TypeError, KeyError, ValueError) as error:
        issue = refusal(error)
        if issue["code"] in TRANSIENT:
            raise
        failed: tuple[Any, ...] = ("card_failed", actor, {**body, "issue": issue}, {}, None)
        return dict(await runtime.submit("extension_write", failed)), None


async def write(
    runtime: Runtime,
    state: State,
    operation: str,
    payload: Any,
    now: datetime,
    config: RegistryConfig | None,
) -> Data:
    action, actor, body, plan, new = payload
    mode = key_role(state, actor, now)
    needed = "stage" if action == "stage_failed" else action
    require(actor == HUMAN or allowed(mode, needed), "access_denied")
    tables = state.tables
    policy = tables["extension_policy"]
    cards = tables["extension_pending"]
    probes = tables["extension_probe"]
    if action in ("activate", "rollback", "accept"):
        duplicate = state.peek("extension_receipt", body["request_id"])
        if duplicate:
            require(
                owner_of(duplicate["actor"]) == owner_of(actor)
                and duplicate["request_digest"] == checksum(body),
                "request_conflict",
            )
            return dict(duplicate)
    if action in ("access", "policy"):
        require(actor == HUMAN, "access_denied")
        if action == "access":
            result = change_access(policy, probes, body, now)
        else:
            held = policy.get("protected", {"ids": [], "limit": 20})
            ids, limit = body.get("ids", held["ids"]), body.get("limit", held["limit"])
            require(
                type(limit) is int
                and 1 <= limit <= 1000
                and isinstance(ids, list)
                and len(ids) <= ITEMS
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
                owner_of(draft["actor"]) == owner_of(actor) and draft["edit_no"] == body["edit_no"],
                "draft_conflict",
            )
            edit = draft["edit_no"]
        source = source_for(state, {"source": body["source"]}, actor)
        tools = offered(state, body, actor) if "tools" in body else {}
        tables["extension_draft"][key] = {
            "actor": actor,
            "edit_no": edit + 1,
            "source": source,
            "base_revision": state.active_revision,
            **draft_title(source),
            **({"tools": tools} if tools else {}),
        }
        result = {"draft_id": key, "edit_no": edit + 1, **draft_title(source)}
    elif action in ("withdraw", "reject"):
        key = body["pending_id"]
        card = by_id(state, "pending", key)
        require(card["display_revision"] == body["display_revision"], "pending_conflict")
        require(
            actor == HUMAN
            if action == "reject"
            else owner_of(card["plan"]["actor"]) == owner_of(actor),
            "access_denied",
        )
        del cards[key]
        result = {"pending_id": key, "closed": True}
    elif action == "stage_failed":
        same = (
            k
            for k, v in cards.items()
            if v.get("failure")
            and owner_of(v["plan"]["actor"]) == owner_of(actor)
            and v["plan"]["target"] == plan["target"]
        )
        key = next(same, None) or str(uuid4())
        revision = cards[key]["display_revision"] + 1 if key in cards else 1
        require(key in cards or len(cards) < CARDS, "pending_limit")
        cards[key] = {**new_card(plan, body, now), "failure": body["issue"]}
        cards[key]["display_revision"] = revision
        result = {**public(plan), "issues": [body["issue"]], "pending_id": key}
        result["display_revision"] = revision
    elif action == "card_failed":
        key = body["pending_id"]
        card = by_id(state, "pending", key)
        require(card["display_revision"] == body["display_revision"], "pending_conflict")
        revision = card["display_revision"] + 1
        cards[key] = {**card, "failure": body["issue"], "display_revision": revision}
        result = card_row(state, key, cards[key])
    else:
        if config is None:
            raise ValueError("registry_required")
        require(state.active_revision == plan["revision"], "revision_conflict")
        require(now < instant(plan["expires_at"]), "plan_expired")
        if action == "recheck":
            key = body["pending_id"]
            card = by_id(state, "pending", key)
            require(card["display_revision"] == body["display_revision"], "pending_conflict")
            cards[key] = renewed(card, plan)
            result = card_row(state, key, cards[key])
        elif action in ("preview", "stage"):
            for k, v in list(probes.items()):
                if now >= instant(v["expires_at"]):
                    del probes[k]
            require(len(probes) < 128, "plan_limit")
            probes[plan["plan_id"]] = plan
            result = public(plan)
            if action == "stage":
                require(len(cards) < CARDS, "pending_limit")
                key = str(uuid4())
                cards[key] = new_card(plan, body, now)
                result.update(pending_id=key, display_revision=1)
        else:
            return await switch(runtime, state, config, new, now, action, actor, mode, body, plan)
    await runtime._commit(state)
    return result


def draft_title(source: str) -> Data:
    """A draft may still be broken; then its row only has no name yet."""
    try:
        head = head_of(source)
        return {"name": str(head["text"]["name"])[:128], "version": int(head["version"])}
    except ValueError, KeyError, TypeError, StopIteration:
        return {"name": "", "version": None}


def new_card(plan: Data, body: Data, now: datetime) -> Data:
    reason = str(body.get("reason", ""))[:256]
    return {"plan": plan, "display_revision": 1, "at": wire(now), "reason": reason}


def renewed(card: Data, plan: Data) -> Data:
    """The same card with today's effects. What changed since your last look stays visible."""
    old = card["plan"]
    kept = {k: v for k, v in card.items() if k not in ("failure", "changes")}
    changes = [] if card.get("failure") else differences(old["effects"], plan["effects"])
    return {
        **kept,
        "plan": {**plan, "actor": old["actor"]},
        "display_revision": card["display_revision"] + 1,
        **({"changes": changes} if changes else {}),
    }


def change_access(policy: Any, probes: Any, body: Data, now: datetime) -> Data:
    """Rights and key of one access. The key leaves in this one answer, never again."""
    name, mode = body["name"], body["mode"]
    overlap = body.get("overlap_minutes", 0)
    require(name in KEYS and mode in MODES, "invalid_access")
    require(type(overlap) is int and 0 <= overlap <= OVERLAP_MINUTES, "invalid_access")
    held = policy.get(name, {})
    if mode == "off":
        # Locking ends every key at once, a running rotation included.
        entry: Data = {"mode": "off", "fingerprint": None}
        token = None
    else:
        token = secrets.token_urlsafe(32) if body.get("rotate") else None
        fingerprint = held.get("fingerprint")
        require(token or fingerprint, "key_required")
        entry = {**held, "mode": mode}
        if token:
            entry = {"mode": mode, "fingerprint": checksum(token), "issued_at": wire(now)}
            if fingerprint and overlap:
                until = wire(now + timedelta(minutes=overlap))
                entry["previous"] = {"fingerprint": fingerprint, "until": until}
    # Plans belong to exactly one key; whatever key no longer counts takes its plans along.
    alive = {f"{name}:{checksum(f)}" for f in live_fingerprints(entry, now)}
    for key, probe in list(probes.items()):
        if owner_of(probe["actor"]) == name and probe["actor"] not in alive:
            del probes[key]
    policy[name] = entry
    return {
        "name": name,
        "mode": mode,
        "token": token,
        "overlap_until": entry.get("previous", {}).get("until"),
    }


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
    reason = str(body.get("reason", ""))[:256]
    if action == "accept":
        key = body["pending_id"]
        card = by_id(state, "pending", key)
        require(
            actor == HUMAN and body["display_revision"] == card["display_revision"],
            "pending_conflict",
        )
        origin = card["plan"]["actor"]
        require(not locked(state, origin), "origin_locked")
        require(not card.get("failure"), "pending_failed")
        if card["plan"]["effects"] != plan["effects"]:
            tables["extension_pending"][key] = renewed(card, plan)
            await runtime._commit(state)
            return {
                **card_row(state, key, tables["extension_pending"][key]),
                "previous_effects": card["plan"]["effects"],
            }
        reason = reason or card.get("reason", "")
        del tables["extension_pending"][key]
    else:
        origin = actor
        if "plan_id" in body:
            current = by_id(state, "probe", body["plan_id"])
            require(current == plan and current["actor"] == actor, "plan_conflict")
            del tables["extension_probe"][body["plan_id"]]
    effects = plan["effects"]
    actual = impact(runtime, state, config, new, effects["selected"])
    require(all(v == effects[k] for k, v in actual.items()), "activation_effects_conflict")
    if ai:
        require(mode == "switch", "access_denied")
        room = budget(state, now)
        guarded = effects["protected_change"] or target_marked(state, plan["target"])
        if room["next_at"] or guarded or plan["verdict"] != "green":
            require(len(tables["extension_pending"]) < CARDS, "pending_limit")
            pending = str(uuid4())
            card = {**new_card(plan, body, now), "retry_at": room["next_at"]}
            tables["extension_pending"][pending] = card
            await runtime._commit(state)
            return {
                "pending_id": pending,
                "display_revision": 1,
                "verdict": plan["verdict"],
                "retry_at": room["next_at"],
            }
    target = plan["target"]
    versions = tables["extension_version"]
    if plan.get("remove"):
        pass
    elif plan.get("kind") == "tool":
        for text in (plan["source"], *plan.get("tools", {}).values()):
            store_tool(versions, text)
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
    present = {c.contract_id: c for c in config.contracts}
    for owner in plan.get("remove", []):
        old = tables["extension_binding"].get(owner)
        inverse.append({"contract_id": owner, "before": old, "name": present[owner].display_name})
        tables["extension_binding"].pop(owner, None)
        tables["extension_dependency"].pop(owner, None)
    for item in plan["bindings"]:
        owner = item["contract_id"]
        old = tables["extension_binding"].get(owner)
        if old is None and owner in present:
            # A moved configuration brought this contract along without a switch here.
            old = configured_target(config, owner)
        step: Data = {"contract_id": owner, "before": old}
        if used := plan.get("previous_tools", {}).get(owner):
            step["tool"] = used
        inverse.append(step)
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
        "reason": reason,
        "inverse": inverse,
        "effects": effects,
        **({"removed": plan["remove"]} if plan.get("remove") else {}),
        **({"undoes": plan["undoes"]} if plan.get("undoes") else {}),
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
