"""All blueprint clients share this planner and the existing serial authoring lane."""

import asyncio
import hashlib
import secrets
from datetime import datetime, timedelta
from typing import Any
from uuid import uuid4

from . import slots
from .authoring import finish_activation
from .blueprint_runtime import definition
from .evidence import Observation
from .history import HistoryQuery
from .model import canonical, checksum
from .persistence import State
from .reconfiguration import context_effects
from .registry import Contract, RegistryConfig, storage_document
from .rules.blueprint import Data, Program, checked, compile_blueprint, instant, wire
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
}


def require(ok: Any, reason: str) -> None:
    if not ok:
        raise ValueError(reason)


def digest(source: str) -> str:
    data = source.encode()
    return hashlib.sha256(len(data).to_bytes(4, "big") + data + b"[]").hexdigest()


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


def source_for(state: State, body: Data, actor: str) -> str:
    if "source" in body:
        source = body["source"]
    elif "draft_id" in body:
        draft = by_id(state, "draft", body["draft_id"])
        require(draft["actor"] == actor and draft["edit_no"] == body["edit_no"], "draft_conflict")
        source = draft["source"]
    else:
        source = by_id(state, "version", body["target"])["source"]
    if not isinstance(source, str) or len(source.encode()) > 1048576:
        raise ValueError("file_size")
    return source


def candidate(
    config: RegistryConfig, source: str, bindings: list[Data], runtime: Runtime
) -> RegistryConfig:
    program = compile_blueprint(source)
    model = definition(program)
    document = storage_document(config)
    definitions = document.setdefault("definitions", [])
    existing = next(
        (
            d
            for d in config.definitions
            if (d.type_id, d.type_version) == (model.type_id, model.type_version)
        ),
        None,
    )
    if existing is None:
        definitions.append(model.model_dump(mode="json", by_alias=True))
    else:
        require(existing == model, "version_conflict")
    if config.config_schema_version < 3:
        document.update(config_schema_version=3, fingerprint_version=3)
    contracts = {c["contract_id"]: c for c in document["contracts"]}
    seen: set[str] = set()
    for entry in bindings:
        key = entry["contract_id"]
        require(
            key not in seen
            and (key not in contracts or contracts[key]["type_id"] == model.type_id),
            "contract_conflict",
        )
        seen.add(key)
        refs = entry["inputs"]
        settings = entry.get("settings", {})
        require(isinstance(refs, dict) and set(refs) == set(program.spec.inputs), "missing_binding")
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
    document["contracts"] = list(contracts.values())
    return validate_document(document, runtime.types)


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
    readers = state.tables["extension_policy"].get("readers", {})
    protected = state.tables["extension_policy"].get("protected", {}).get("ids", [])
    return {
        "selected": sorted(ids),
        "affected": sorted(affected),
        "previous": from_versions,
        "places": sorted(places, key=canonical),
        "readers": {k: readers[k] for k in affected if k in readers},
        "protected": sorted(affected.intersection(protected)),
        "ha": [
            c.contract_id for c in new.contracts if c.contract_id in affected and c.ha_projection
        ],
    }


def promise(spec: Any) -> Data:
    return {k: p.model_dump(exclude={"label", "help"}) for k, p in spec.outputs.items()}


async def replay(
    runtime: Runtime, old: Contract, new: Contract, before: Program, after: Program, now: datetime
) -> Data:
    """Compare actual published evidence. A missing anchor is never a successful replay."""
    page = await runtime.store.history(
        "contract_state_history",
        HistoryQuery(
            contract_id=old.contract_id, since=now - timedelta(hours=24), until=now, limit=128
        ),
    )
    old_refs = {i.name: i.ref for i in old.inputs}
    new_refs = {i.name: i.ref for i in new.inputs}
    gaps = bool(page["next_cursor"]) or old_refs != new_refs
    rows = sorted(page["items"], key=lambda row: row["publication_seq"])
    if not rows:
        return {"complete": False, "compared": 0, "changed": 0, "samples": []}
    cache: dict[str, Observation] = {}
    samples: list[Data] = []
    compared = changed = 0
    for row in rows:
        at = instant(row["computed_at"])
        fields = row["fields"]
        if row["type"]["version"] != old.type_version or any(
            f["status"] != "valid" for f in fields.values()
        ):
            gaps = True
            continue
        evidence = {r for field in fields.values() for r in field["evidence"]}
        values: Data = {}
        for ref in evidence:
            if ref not in cache:
                if len(cache) >= 256:
                    gaps = True
                    break
                stored = await runtime.store.get("source_observation_history", ref)
                if not stored:
                    gaps = True
                    continue
                cache[ref] = Observation.model_validate(stored)
            observation = cache[ref]
            values[observation.source_id] = observation.value
        if not (set(old_refs.values()) | set(new_refs.values())) <= values.keys():
            gaps = True
            continue
        try:
            previous = before.evaluate(
                {k: values[v] for k, v in old_refs.items()}, old.parameters, at
            )
            proposed = after.evaluate(
                {k: values[v] for k, v in new_refs.items()}, new.parameters, at
            )
        except ValueError:
            gaps = True
            continue
        if previous["status"] != "valid" or any(
            previous.get(k) != f["value"] for k, f in fields.items()
        ):
            gaps = True
            continue
        compared += 1
        changed += int(previous != proposed)
        if len(samples) < 8:
            samples.append({"at": wire(at), "before": previous, "after": proposed})
    # Proof is scoped to the current assignment. Older intervals need their own context.
    binding = runtime.state.peek("extension_binding", old.contract_id)
    if (
        not binding
        or not binding.get("since")
        or instant(binding["since"]) < now - timedelta(hours=24)
        or instant(rows[0]["computed_at"]) > instant(binding["since"])
    ):
        gaps = True
    if not gaps:
        missing = await runtime.store.history(
            "history_gap",
            HistoryQuery(since=instant(binding["since"]) if binding else now, until=now, limit=1),
        )
        gaps = bool(missing["items"])
    return {
        "complete": compared > 0 and not gaps,
        "compared": compared,
        "changed": changed,
        "samples": samples,
    }


async def preview(runtime: Runtime, body: Data, actor: str) -> tuple[Data, RegistryConfig]:
    state = runtime.state
    config = runtime.config
    if config is None:
        raise ValueError("registry_required")
    source = source_for(state, body, actor)
    program = await asyncio.to_thread(compile_blueprint, source)
    b = program.spec
    key = f"{b.id}@{b.version}"
    old = state.peek("extension_version", key)
    require(not old or old["source"] == source, "version_conflict")
    users = [
        {
            "contract_id": c.contract_id,
            "inputs": {i.name: i.ref for i in c.inputs},
            "settings": c.parameters,
        }
        for c in config.contracts
        if c.type_id == "blueprint." + b.id
    ]
    bindings = body.get("bindings", users)
    require(
        isinstance(bindings, list)
        and len(bindings) <= 1024
        and all(isinstance(item, dict) for item in bindings),
        "invalid_bindings",
    )
    ids = [v["contract_id"] for v in bindings]
    require(all(isinstance(x, str) for x in ids), "invalid_target")
    proposed = await asyncio.to_thread(candidate, config, source, bindings, runtime)
    await runtime._definition_versions(proposed)
    if runtime.state.active_revision != state.active_revision:
        raise ValueError("revision_conflict")
    effects = impact(runtime, state, config, proposed, ids)
    now = runtime.clock.now_utc()
    comparison: Data = {}
    ranges = promise(b)
    missing = []
    protected = bool(effects["protected"])
    previous = {c.contract_id: c for c in config.contracts}
    for c in proposed.contracts:
        name = c.contract_id
        if name not in ids:
            continue
        values = runtime.inspect_inputs(c, proposed, state)
        observed = {k: v.value for k, v in values.items() if v.status == "valid" and v.usable(now)}
        before = None
        history: Data | None = None
        if name in previous:
            prev = previous[name]
            old_source = by_id(state, "version", f"{b.id}@{prev.type_version}")["source"]
            prior = await asyncio.to_thread(compile_blueprint, old_source)
            if promise(prior.spec) != ranges:
                protected = True
                require(
                    not any(
                        name != other and other in effects["affected"] and other not in ids
                        for other in effects["affected"]
                    ),
                    "incompatible_reader",
                )
            old_values = runtime.inspect_inputs(prev, config, state)
            before = prior.evaluate(
                {
                    k: v.value
                    for k, v in old_values.items()
                    if v.status == "valid" and v.usable(now)
                },
                prev.parameters,
                now,
            )
            history = await replay(runtime, prev, c, prior, program, now)
            if not history["complete"]:
                missing.append({"contract": name, "code": "history_context_missing"})
        comparison[name] = {
            "before": before,
            "history": history,
            "after": program.evaluate(observed, c.parameters, now),
        }
    for owner, reports in effects["readers"].items():
        for reader in reports:
            if not reader.get("ranges") or reader.get("contract_version") != effects[
                "previous"
            ].get(owner):
                missing.append({"contract": owner, "code": "reader_missing"})
            elif any(ranges.get(field) != expected for field, expected in reader["ranges"].items()):
                raise ValueError("incompatible_reader")
    effects.update(ranges=ranges, protected_change=protected, issues=missing)
    plan = {
        "plan_id": str(uuid4()),
        "actor": actor,
        "revision": state.active_revision,
        "target": key,
        "digest": digest(source),
        "source": source,
        "bindings": bindings,
        "effects": effects,
        "users": users,
        "verdict": "incomplete" if missing else "green",
        "comparison": comparison,
        "cases": program.tested,
        "form": b.model_dump(
            mode="json", by_alias=True, include={"text", "inputs", "outputs", "settings"}
        ),
        "expires_at": wire(now + timedelta(minutes=15)),
    }
    require(len(canonical(plan).encode()) <= 16 * 1024 * 1024, "plan_limit")
    plan["plan_digest"] = checksum(plan)
    return plan, proposed


def public(plan: Data) -> Data:
    return {k: v for k, v in plan.items() if k not in {"actor", "source", "bindings"}}


def read(runtime: Runtime, action: str, body: Data, actor: str) -> Data:
    state = runtime.state
    key = body.get("target", "")
    if action == "list":
        versions = [
            {k: row[k] for k in ("id", "version", "name", "digest")}
            for row in state.tables["extension_version"].values()
        ]
        return {
            "revision": state.active_revision,
            "versions": versions,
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
        binding = by_id(state, "binding", key)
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
    version = by_id(state, "version", key)
    if action == "export":
        return {
            "kind": "extension_bundle",
            "interface": 1,
            "entries": [{k: version[k] for k in ("source", "digest")}],
        }
    return version


async def execute(runtime: Runtime, action: str, body: Data, actor: str) -> Data:
    require(action in ACTIONS, "unknown_action")
    key_role(runtime.state, actor)
    if action == "uses":
        target = body.get("target")
        return {
            "contracts": await runtime.store.extension_owners(target)
            if isinstance(target, str)
            else []
        }
    if action in ("list", "receipt", "show", "explain", "export"):
        return read(runtime, action, body, actor)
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
            and len(bundle["entries"]) == 1,
            "unsupported_interface",
        )
        entry = bundle["entries"][0]
        require(entry["digest"] == digest(entry["source"]), "digest_mismatch")
        body = {"source": entry["source"]}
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
                runtime, {"source": old_plan["source"], "bindings": old_plan["bindings"]}, actor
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
            new_config = await asyncio.to_thread(
                candidate, config, plan["source"], plan["bindings"], runtime
            )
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
        tables["extension_draft"][key] = {
            "actor": actor,
            "edit_no": edit + 1,
            "source": source,
            "base_revision": state.active_revision,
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
    program = compile_blueprint(plan["source"])
    spec = program.spec
    versions = tables["extension_version"]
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
        }
    inverse = []
    for item in plan["bindings"]:
        owner = item["contract_id"]
        old = tables["extension_binding"].get(owner)
        inverse.append({"contract_id": owner, "before": old})
        tables["extension_binding"][owner] = {
            **item,
            "target": target,
            "generation": state.active_revision + 1,
            "since": wire(now),
        }
        tables["extension_dependency"][owner] = {
            "owner": owner,
            "target": target,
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
