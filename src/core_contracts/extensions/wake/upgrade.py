"""Only upgrade an idle installed sleep flow, using normal version checks."""

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from core_contracts import slots
from core_contracts.extensions.wake.settings import WakeSettings


def document_for_upgrade(document: dict[str, Any]) -> dict[str, Any]:
    templates = json.loads(
        (Path(__file__).resolve().parents[4] / "examples/sleep-templates-v1.json").read_text(
            encoding="utf-8"
        )
    )
    replacements = {d["type_id"]: d for d in templates if d["type_version"] >= 2}
    contracts = document["contracts"]
    phase = next(
        (c["contract_id"] for c in contracts if c["type_id"] == "day.phase" and c["enabled"]), None
    )
    flow = next(c for c in contracts if c["type_id"] == "sleep.flow" and c["enabled"])
    raw = flow["parameters"]["wake_settings"]
    previous_pattern = next(
        (
            c["parameters"].get("vacation_pattern")
            for c in contracts
            if c["type_id"] == "day.context_at"
            and c["parameters"].get("vacation_pattern") not in (None, "*Urlaub*")
        ),
        None,
    )
    if previous_pattern and raw.get("vacation_pattern", "*Urlaub*") == "*Urlaub*":
        raw["vacation_pattern"] = previous_pattern
    previous: dict[str, Any] = next(
        (c["parameters"] for c in contracts if c["type_id"] == "daily.window"), {}
    )
    for key, name in (("work", "before_workday"), ("other", "before_free_day")):
        if previous.get(key + "_kind") == "time":
            raw.setdefault(name, previous[key + "_time"])
    flow["parameters"]["wake_settings"] = WakeSettings.model_validate(raw).model_dump(mode="json")
    for contract in contracts:
        kind = contract["type_id"]
        if (
            kind not in replacements
            or contract["type_version"] >= replacements[kind]["type_version"]
        ):
            continue
        template = replacements[kind]
        if not any(
            d["type_id"] == kind and d["type_version"] == template["type_version"]
            for d in document["definitions"]
        ):
            document["definitions"].append(template)
        contract["type_version"] = template["type_version"]
        if kind in {"day.context_at", "daily.window"}:
            contract["parameters"] = {}
        if (
            kind in {"daily.window", "sleep.flow"}
            and phase
            and not any(i["name"] == "phase" for i in contract["inputs"])
        ):
            contract["inputs"].append({"name": "phase", "ref": phase})
        if kind == "sleep.state_view":
            bound = {item["name"] for item in contract["inputs"]}
            for item in template["inputs"]:
                if item["name"] not in bound:
                    contract["inputs"].append(
                        {"name": item["name"], "ref": flow["contract_id"] + "." + item["name"]}
                    )
    return document


async def upgrade(runtime: Any, startup: bool) -> None:
    config = runtime.config
    old = (
        [
            c
            for c in config.contracts
            if c.type_id == "sleep.flow" and c.enabled and c.type_version == 1
        ]
        if config
        else []
    )
    if not old:
        runtime.sleep_upgrade = None
        return
    flow = old[0]
    state = runtime.state
    row = (
        state.tables["contract_state_current"]
        .get(flow.contract_id, {})
        .get("fields", {})
        .get("value", {})
    )
    now = runtime.clock.now_utc()
    manual = next((i.ref for i in flow.inputs if i.name == "manual_exception"), None)
    if (
        row.get("status") != "valid"
        or row.get("value") != "awake"
        or row.get("quality") != "healthy"
    ):
        runtime.sleep_upgrade = "waiting"
        return
    for obs in state.tables["source_observation_current"].values():
        if obs.get("source_id") == manual and obs.get("value_raw") is not None:
            end = (obs.get("manual") or {}).get("valid_until")
            if not end or datetime.fromisoformat(end) > now:
                runtime.sleep_upgrade = "waiting"
                return
    try:
        document = json.loads(config.model_dump_json(by_alias=True))
        candidate = await runtime._checked_config(document_for_upgrade(document))
        # The old machine is proven idle. Start a fresh v2 machine carrying
        # only that confirmed state, never an old timer or an unfinished episode.
        from core_contracts.registry import fingerprints, registry_types

        upgraded = next(c for c in candidate.contracts if c.contract_id == flow.contract_id)
        factory = (
            registry_types(candidate, runtime.types)
            .get(upgraded.type_id, upgraded.type_version)
            .machine_factory
        )
        if factory is None:
            raise ValueError("sleep_upgrade_machine")
        idle = factory(upgraded.parameters).initial(
            now, state.active_revision + 1, fingerprints(candidate, runtime.types)[flow.contract_id]
        )
        await slots.AUTHORING["finish_activation"](
            runtime,
            state.clone(),
            "sleep_upgrade",
            {"note": "Somnus 1.2.0"},
            now,
            config,
            candidate,
            runtime.latches,
            draft=None,
            machine_override={flow.contract_id: idle},
        )
    except ValueError, TypeError, KeyError, OSError:
        runtime.sleep_upgrade = "review"
        return
    runtime.sleep_upgrade = None
    runtime._broadcast(runtime.service_state())
