"""Design §7: 23 tool categories and contract blueprints, each with the proofs N1 to N7.

N1 used in a blueprint and in a contract built from a template. N2 explains version, inputs,
path, result and refusal. N3 every mask field comes with label and help. N4 find, read, create,
change, check, switch and roll back through CLI and MCP. N5 examples run first and a wrong one
blocks. N6 versions live side by side and unselected contracts keep theirs. N7 bundles move to
an empty and to a colliding store.
"""

import asyncio
import json
import os
import socket
from itertools import count
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

import pytest

from core_contracts import library
from core_contracts.api import API
from core_contracts.blueprint_changes import HUMAN, execute
from core_contracts.clock import FakeClock
from core_contracts.extension_cli import request, rpc
from core_contracts.extension_tools import digest
from core_contracts.freshness_templates import upgrade_document
from core_contracts.persistence import MemoryStore
from core_contracts.rules.blueprint import compile_blueprint
from core_contracts.rules.document import parse_blueprint
from core_contracts.rules.toolbox import CATEGORIES, category, load_tool
from core_contracts.runtime import Runtime
from core_contracts.security import Tokens
from core_contracts.testing.contract_types import type_registry
from tests.conftest import activate
from tests.test_runtime import obs

ROOT = Path(__file__).parent / "fixtures/extensions"
SHIPPED = library.tools()
ROOM = next(s for s in library.recipes() if parse_blueprint(s)["id"] == "room_comfort")
SEQUENCE = count(2)

# Step categories: what arrives at the sources and what the contract then answers.
STEPS = {
    "accumulator": ({"event_id": 1}, 1),
    "aggregate": ({"left": True, "right": False}, False),
    "calculation": ({"temperature": 20, "humidity": 60}, 12),
    "calendar": ({"day": "2026-04-05"}, 2),
    "composite": ({"press": "single"}, True),
    "data_list": ({"word": "paper"}, "blau"),
    "formula": ({"outside": 5}, 10),
    "lookup": ({"outside": 15}, 28),
    "manual_input": (
        {"press_id": 1, "pressed_at": "2026-01-01T11:00:00Z", "switched": True},
        True,
    ),
    "pattern": (
        {"event_name": "press", "event_at": "2026-01-01T12:00:00Z", "event_id": 1},
        False,
    ),
    "plausibility": ({"reading": 20}, 20),
    "selection": ({"manual": False, "sensor": True}, False),
    "state_machine": ({"open": True}, "open"),
    "timer": ({"on": True}, False),
    "transform": ({"minutes": 2}, 120),
    "window": ({"reading": 20}, None),
}
# Attached categories hang on the shipped room blueprint; a move needs two versions.
ATTACHED = (
    "device_profile",
    "migration",
    "output_profile",
    "problem",
    "setup_check",
    "template",
    "view",
)
KINDS = sorted([*STEPS, *ATTACHED]) + ["contract_blueprint"]
# The probe design §7 names per category: shipped tool and the example that shows it.
PROBES = {
    "accumulator": ("daily_counter@1", "repeated"),
    "aggregate": ("all_closed@1", "decisive_no"),
    "calculation": ("dew_point@1", "mild"),
    "calendar": ("occasions@1", "together"),
    "composite": ("press_switch@1", "second"),
    "data_list": ("code_names@1", "unlisted"),
    "device_profile": ("climate_sensor_set@1", "ambiguous"),
    "formula": ("heating_demand@1", "cold"),
    "lookup": ("heating_curve@1", "upper_edge"),
    "manual_input": ("party_day@1", "expired"),
    "migration": ("hours_to_minutes@1", "back"),
    "output_profile": ("comfort_choice@1", "unknown_word"),
    "pattern": ("double_press@1", "second"),
    "plausibility": ("jump_check@1", "jump"),
    "problem": ("missing_report@1", "reported"),
    "selection": ("priority_choice@1", "priority_no"),
    "setup_check": ("comfort_check@1", "unbound"),
    "state_machine": ("open_door@1", "closes_at_deadline"),
    "template": ("comfort_setup@1", "second_room"),
    "timer": ("min_duration@1", "interrupted"),
    "transform": ("minutes_to_seconds@1", "two"),
    "view": ("open_problems@1", "hit"),
    "window": ("mean_window@1", "gap"),
}
PORTS = {
    "integer": ("number", "numeric"),
    "number": ("number", "numeric"),
    "boolean": ("bool", "boolean"),
    "text": ("text", "text"),
    "instant": ("timestamp", "state"),
    "event": ("text", "text"),
    "object": ("object", "attribute"),
    "list": ("list", "attribute"),
}


def host(kind):
    if kind in STEPS:
        return (ROOT / kind / "host.yaml").read_text(encoding="utf-8")
    if kind == "migration":
        return (ROOT / kind / "host_v2.yaml").read_text(encoding="utf-8")
    return ROOM


def remembers(kind):
    return compile_blueprint(host(kind), tuple(sorted(SHIPPED.items()))).remembers()


def tool_of(kind):
    if kind == "contract_blueprint":
        return None
    ref, _ = PROBES[kind]
    return SHIPPED[ref]


def bumped(source, version):
    """The same file as another version; identical ids with other content must collide."""
    changed = source.replace("\nversion: 1\n", f"\nversion: {version}\n", 1)
    assert changed != source
    return changed


def variant_text(source):
    changed = source.replace("description: ", "description: ", 1)
    head = parse_blueprint(source)
    return changed.replace(head["text"]["help"], head["text"]["help"] + " Anders.", 1)


def commit(plan):
    return {
        "request_id": str(uuid4()),
        "plan_id": plan["plan_id"],
        "plan_digest": plan["plan_digest"],
    }


async def switch(runtime, body, action="activate"):
    plan = await execute(runtime, "preview", body, HUMAN)
    await execute(runtime, action, commit(plan), HUMAN)
    return plan


def add_source(config, source, port_type, unit=None, sensor_kind=None):
    schema_type, source_type = PORTS[port_type]
    schema = {"type": schema_type, "required": True, "physical_state": False}
    if unit:
        schema["unit"] = unit
    entry = {
        **config["sources"][0],
        "source_id": source,
        "source_type": source_type,
        "physical_source_key": source.replace("source.", "physical."),
        "value_schema": schema,
    }
    if sensor_kind:
        entry.update(sensor_kind=sensor_kind, sensor_kind_origin="declared")
    config["sources"].append(entry)
    name = source.removeprefix("source.")
    binding = {
        "binding_id": "binding." + name,
        "source_id": source,
        "adapter": {"kind": "ha_state", "ha_entity_id": "sensor.synthetic_" + name},
    }
    if source_type == "attribute":
        binding["adapter"].update(kind="ha_attribute", ha_attribute="data")
    if schema_type in ("number", "bool"):
        binding["transform"] = {"kind": "type_cast", "target": schema_type}
    config["bindings"].append(binding)
    config.update(config_schema_version=3, fingerprint_version=3)


def ports_of(source):
    return parse_blueprint(source)["inputs"]


def wire_sources(config, source, prefix=""):
    """One invented source per blueprint input; returns role -> source id."""
    roles = {}
    for name, port in ports_of(source).items():
        ref = f"source.{prefix}{name}"
        kind = name if name in ("temperature", "humidity") and not prefix else None
        add_source(config, ref, port["type"], port.get("unit"), kind)
        roles[name] = ref
    if any("sensor_kind" in entry for entry in config["sources"]):
        # Declared sensor kinds need the newest registry schema.
        upgraded = upgrade_document(config, version=5)
        config.clear()
        config.update(upgraded)
    return roles


async def observe(runtime, roles, values):
    for name, value in values.items():
        event = obs(runtime, value).model_copy(
            update={
                "binding_id": "binding." + roles[name].removeprefix("source."),
                "source_id": roles[name],
                "ingest_seq": next(SEQUENCE),
            }
        )
        await runtime.submit("observation", event)


def template_for(target, names, version=1):
    def rooms(prefix):
        return {name: f"{prefix}_{name}" for name in names}

    def made(prefix):
        return {"status": "valid", "binding": {"inputs": rooms(prefix), "settings": {}}}

    head = parse_blueprint(target) if isinstance(target, str) else target
    return json.dumps(
        {
            "kind": "tool",
            "category": "template",
            "id": "setup_" + head["id"],
            "interface": 1,
            "version": version,
            "origin": "local",
            "text": {
                "name": "Weiteren Vertrag anlegen",
                "description": "Belegt die Quellen eines Bauplans vor.",
                "help": "Ordne jede Rolle einer Quelle zu.",
                "diagnosis": "Vorbereitet: {binding}.",
                "unavailable": "Eine Pflichtquelle fehlt.",
            },
            "inputs": {"roles": {"type": "object", "label": "Zuordnung", "help": "Je Rolle."}},
            "settings": {},
            "outputs": {"binding": {"type": "object", "label": "Aufbau", "help": "So geht es."}},
            "requires": {"tool": 1},
            "cost": "small",
            "spec": {
                "blueprint": f"{head['id']}@{head['version']}",
                "settings": {},
                "roles": {n: {"label": "Quelle", "help": "Wähle die Quelle."} for n in names},
            },
            "tests": {
                "cases": [
                    {"case": "first", "input": {"roles": rooms("a")}, "expect": made("a")},
                    {"case": "second", "input": {"roles": rooms("b")}, "expect": made("b")},
                    {
                        "case": "incomplete",
                        "input": {"roles": {}},
                        "expect": {"status": "unresolved", "reason": "missing_role:" + names[0]},
                    },
                ]
            },
        }
    )


async def install(runtime, config, kind, contracts=("demo.first",)):
    """Activate invented sources, then build each contract through a template."""
    source = host(kind)
    roles = wire_sources(config, source)
    await activate(runtime, config)
    template = template_for(source, list(roles))
    await switch(runtime, {"source": template})
    head = parse_blueprint(template)
    bindings = [
        {"contract_id": name, "template": f"{head['id']}@1", "roles": roles} for name in contracts
    ]
    plan = await switch(runtime, {"source": source, "bindings": bindings})
    return roles, plan


def answer(runtime, contract="demo.first", field=None):
    fields = runtime.snapshot()["contracts"][contract]["fields"]
    name = field or ("result" if "result" in fields else "feeling")
    return fields[name]["value"]


def contract(runtime, name):
    return next(c for c in runtime.config.contracts if c.contract_id == name)


ROOM_VALUES = {"temperature": 20, "humidity": 60}


@pytest.mark.parametrize("kind", KINDS)
async def test_n1_blueprint_and_template(runtime, config, kind):
    if kind == "migration":
        await n1_migration(runtime, config)
        return
    roles, plan = await install(runtime, config, kind)
    assert contract(runtime, "demo.first").type_id.startswith("blueprint.")
    if kind in STEPS:
        values, expected = STEPS[kind]
        await observe(runtime, roles, values)
        assert answer(runtime) == expected
        await STATEFUL.get(kind, nothing)(runtime, roles)
        return
    if kind == "problem":
        await observe(runtime, roles, {"temperature": 20})
    elif kind == "view":
        await observe(runtime, roles, {"temperature": 20})
        runtime.clock.advance(86401)
        await runtime.submit("tick")
    else:
        await observe(runtime, roles, ROOM_VALUES)
        assert answer(runtime) == "angenehm"
    await ATTACHED_PROOF.get(kind, nothing_attached)(runtime, roles, plan)


async def nothing(runtime, roles):
    return None


async def nothing_attached(runtime, roles, plan):
    return None


async def keeps_count(runtime, roles):
    await observe(runtime, roles, {"event_id": 2})
    assert answer(runtime) == 2


async def keeps_duration(runtime, roles):
    runtime.clock.advance(3600)
    await runtime.submit("tick")
    assert answer(runtime) is True


async def keeps_samples(runtime, roles):
    runtime.clock.advance(300)
    await observe(runtime, roles, {"reading": 22})
    assert answer(runtime) == 20


async def keeps_presses(runtime, roles):
    runtime.clock.advance(0.5)
    await observe(runtime, roles, {"event_at": "2026-01-01T12:00:00.500000Z", "event_id": 2})
    assert answer(runtime) is True


async def counts_every_press(runtime, roles):
    for expected in (False, True):
        runtime.clock.advance(1)
        await observe(runtime, roles, {"press": "single"})
        assert answer(runtime) is expected


STATEFUL = {
    "composite": counts_every_press,
    "accumulator": keeps_count,
    "timer": keeps_duration,
    "window": keeps_samples,
    "pattern": keeps_presses,
}


async def proves_problem(runtime, roles, plan):
    trace = (await execute(runtime, "explain", {"target": "demo.first"}, HUMAN))["trace"]
    (finding,) = trace["result"]["findings"]
    assert finding["input"] == "humidity" and finding["since"]


async def proves_view(runtime, roles, plan):
    shown = await execute(runtime, "view", {"target": "demo.first"}, HUMAN)
    assert {row["field"] for row in shown["views"][0]["hits"]} == {"dew_point", "feeling"}


async def proves_profile(runtime, roles, plan):
    assert plan["effects"]["profiles"][0]["options"] == ["angenehm", "schwül", "trocken"]
    assert plan["effects"]["ranges"]["feeling"]["options"] == ["angenehm", "schwül", "trocken"]


async def proves_setup(runtime, roles, plan):
    (report,) = plan["effects"]["setup"]
    assert report["failed"] == ["humidity", "temperature"]


async def proves_suggestion(runtime, roles, plan):
    found = await execute(runtime, "suggest", {"target": "room_comfort@1"}, HUMAN)
    assert found["suggestions"][0]["assignment"] == roles


async def proves_second_assignment(runtime, roles, plan):
    assert contract(runtime, "demo.first").inputs
    again = await execute(
        runtime,
        "preview",
        {
            "source": ROOM,
            "bindings": [
                {
                    "contract_id": "demo.second",
                    "template": "setup_room_comfort@1",
                    "roles": roles,
                }
            ],
        },
        HUMAN,
    )
    await execute(runtime, "activate", commit(again), HUMAN)
    assert contract(runtime, "demo.second").type_id == "blueprint.room_comfort"
    assert answer(runtime, "demo.first") == "angenehm"


ATTACHED_PROOF = {
    "problem": proves_problem,
    "view": proves_view,
    "output_profile": proves_profile,
    "setup_check": proves_setup,
    "device_profile": proves_suggestion,
    "template": proves_second_assignment,
}


async def n1_migration(runtime, config):
    old = (ROOT / "migration/host.yaml").read_text(encoding="utf-8")
    roles = wire_sources(config, old)
    await activate(runtime, config)
    binding = {"contract_id": "demo.first", "inputs": roles, "settings": {"wait_hours": 2}}
    await switch(runtime, {"source": old, "bindings": [binding]})
    await observe(runtime, roles, {"on": True})
    assert answer(runtime) == 7200
    await switch(runtime, {"source": host("migration")})
    assert contract(runtime, "demo.first").parameters == {"wait_minutes": 120}
    await observe(runtime, roles, {"on": True})
    assert answer(runtime) == 7200
    await switch(runtime, {"target": "host_migration@1"}, "rollback")
    assert contract(runtime, "demo.first").parameters == {"wait_hours": 2}


@pytest.mark.parametrize("kind", KINDS)
async def test_n2_explains(runtime, config, kind):
    roles, _ = await install(runtime, config, kind)
    silent = (await execute(runtime, "explain", {"target": "demo.first"}, HUMAN))["trace"]
    assert not silent or silent["result"]["status"] != "valid"
    values = STEPS[kind][0] if kind in STEPS else ROOM_VALUES
    if kind == "migration":
        values = {"on": True}
    await observe(runtime, roles, values)
    explained = await execute(runtime, "explain", {"target": "demo.first"}, HUMAN)
    head = parse_blueprint(host(kind))
    assert explained["binding"]["target"] == f"{head['id']}@{head['version']}"
    assert explained["binding"]["inputs"] == roles
    trace = explained["trace"]
    assert set(trace["inputs"]) <= set(roles) and trace["inputs"]
    if kind == "window":
        assert trace["result"]["reason"] == "low_coverage"
    else:
        assert trace["result"]["status"] == "valid"
    if kind in STEPS:
        step = trace["result"]["trace"]["result"]
        assert step["tool"] == PROBES[kind][0] and step["path"]


@pytest.mark.parametrize("kind", KINDS)
async def test_n3_mask_from_schema(runtime, config, kind):
    await activate(runtime, config)
    for source in filter(None, (tool_of(kind), host(kind))):
        plan = await execute(runtime, "preview", {"source": source, "bindings": []}, HUMAN)
        ports = [
            port
            for part in ("inputs", "outputs", "settings")
            for port in plan["form"].get(part, {}).values()
        ]
        assert ports and all(port["label"] and port["help"] for port in ports)
        broken = source.replace("help: ", "note: ") if "help: " in source else None
        broken = broken or source.replace('"help": ', '"note": ')
        with pytest.raises(ValueError):
            await execute(runtime, "preview", {"source": broken, "bindings": []}, HUMAN)


@pytest.mark.parametrize("transport", ["cli", "mcp"])
@pytest.mark.parametrize("kind", KINDS)
async def test_n4_cli_and_mcp(
    runtime, config, aiohttp_client, tmp_path, monkeypatch, kind, transport
):
    # The CLI only speaks plain HTTP to "localhost"; Windows would try IPv6 first.
    resolve = socket.getaddrinfo
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda host, *a, **k: resolve("127.0.0.1" if host == "localhost" else host, *a, **k),
    )
    roles, _ = await install(runtime, config, kind)
    client = await aiohttp_client(API(runtime, Tokens(tmp_path), "synthetic").application())
    issued = await execute(
        runtime, "access", {"name": transport, "mode": "switch", "rotate": True}, HUMAN
    )
    key = issued["token"]

    async def send(action, body):
        if transport == "cli":
            return await asyncio.to_thread(request, action, body, key)
        reply = await asyncio.to_thread(
            rpc,
            {
                "id": 1,
                "method": "tools/call",
                "params": {"name": "extension_" + action, "arguments": body},
            },
            key,
        )
        assert not reply["result"].get("isError"), reply
        return json.loads(reply["result"]["content"][0]["text"])

    async def change(plan, action):
        """A key switches itself; where something cannot be judged, your click decides."""
        done = await send(action, commit(plan))
        if "pending_id" in done:
            assert plan["verdict"] == "incomplete" or plan["effects"]["protected_change"]
            done = await execute(runtime, "accept", {**done, "request_id": str(uuid4())}, HUMAN)
        assert done["revision"]

    original = tool_of(kind) or host(kind)
    head = parse_blueprint(original)
    prefix = "tool:" if head["kind"] == "tool" else ""
    target = f"{prefix}{head['id']}@{head['version']}"
    with patch.dict(os.environ, PRISMA_URL="http://localhost:" + str(client.server.port)):
        found = await send("list", {})
        listed = [t["target"] for t in found["library"]["tools"] + found["library"]["recipes"]]
        stored = [f"{v['id']}@{v['version']}" for v in found["versions"]]
        assert target in listed or target.removeprefix("tool:") in stored
        assert (await send("show", {"target": target}))["source"] == original
        newer = bumped(original, head["version"] + 1)
        draft = await send("create", {"source": original})
        edited = await send("edit", {**draft, "source": newer})
        # A step that remembers cannot be proven from history, and says so.
        expected = "incomplete" if remembers(kind) else "green"
        assert (await send("check", edited))["verdict"] == expected
        await change(await send("preview", edited), "activate")
        await change(await send("preview", {"target": target}), "rollback")
    assert (
        contract(runtime, "demo.first").type_id == "blueprint." + parse_blueprint(host(kind))["id"]
    )


@pytest.mark.parametrize("kind", KINDS)
async def test_n5_examples_guard_the_switch(runtime, config, kind):
    await activate(runtime, config)
    source = tool_of(kind)
    if source:
        ref, probe = PROBES[kind]
        tool = load_tool(source)
        assert category(tool) == kind and probe in tool.tested
    else:
        source = host(kind)
    head = parse_blueprint(source)
    wrong = dict(head, tests=json.loads(json.dumps(head["tests"])))
    first = wrong["tests"]["cases"][0]["expect"]
    first["status"] = "unresolved" if first["status"] != "unresolved" else "unknown"
    wrong["version"] = 9
    revision = runtime.state.active_revision
    with pytest.raises(ValueError, match="example_mismatch"):
        await execute(runtime, "preview", {"source": json.dumps(wrong)}, HUMAN)
    assert runtime.state.active_revision == revision


@pytest.mark.parametrize("kind", KINDS)
async def test_n6_versions_side_by_side(runtime, config, kind):
    both = ("demo.first", "demo.second")
    roles, _ = await install(runtime, config, kind, both)
    values = STEPS[kind][0] if kind in STEPS else ROOM_VALUES
    if kind == "migration":
        values = {"on": True}
    await observe(runtime, roles, values)
    base = tool_of(kind) if kind != "template" else template_for(host(kind), list(roles))
    base = base or host(kind)
    head = parse_blueprint(base)
    chosen = {"contract_id": "demo.first", "inputs": roles, "settings": {}}
    before = contract(runtime, "demo.second")

    def version_of_first():
        item = contract(runtime, "demo.first")
        definition = next(
            d
            for d in runtime.config.definitions
            if (d.type_id, d.type_version) == (item.type_id, item.type_version)
        )
        if head["kind"] == "contract_blueprint":
            return item.type_version
        used = [
            ref for ref in json.loads(definition.blueprint)["lock"] if ref.startswith(head["id"])
        ]
        return int(used[0].split("@")[1])

    sources = {1: base}
    if head["kind"] == "tool":
        # Templates carry no newline header: they are generated, not edited.
        sources |= {
            v: template_for(host(kind), list(roles), v) if kind == "template" else bumped(base, v)
            for v in (2, 3)
        }
    else:
        sources |= {v: bumped(base, v) for v in (2, 3)}
    for version in (3, 1, 2):
        body = {"source": sources[version], "bindings": [chosen]}
        if kind == "template":
            # A template only pre-fills new contracts; no running contract depends on it.
            plan = await switch(runtime, {"source": sources[version]})
            assert plan["effects"]["selected"] == []
            continue
        plan = await switch(runtime, body, "rollback" if version == 1 else "activate")
        assert plan["effects"]["selected"] == ["demo.first"]
        assert version_of_first() == version
    assert contract(runtime, "demo.second") == before
    stored = (await execute(runtime, "list", {}, HUMAN))["versions"]
    assert {row["version"] for row in stored if row["id"] == head["id"]} >= {2, 3}


@pytest.mark.parametrize("kind", KINDS)
async def test_n7_moves_between_stores(runtime, config, kind):
    await activate(runtime, config)
    source = tool_of(kind) or host(kind)
    head = parse_blueprint(source)
    mine = bumped(source, 2)
    prefix = "tool:" if head["kind"] == "tool" else ""
    target = f"{prefix}{head['id']}@2"
    await switch(runtime, {"source": mine, "bindings": []})
    bundle = await execute(runtime, "export", {"target": target}, HUMAN)

    async def other_store():
        other = Runtime(MemoryStore(), FakeClock(runtime.clock.now_utc()), type_registry())
        await other.start()
        await activate(other, json.loads(json.dumps(config)))
        return other

    empty, taken = await other_store(), await other_store()
    try:
        draft = await execute(empty, "import", {"bundle": bundle}, HUMAN)
        await switch(empty, {**draft, "bindings": []})
        assert await execute(empty, "export", {"target": target}, HUMAN) == bundle
        again = await execute(empty, "import", {"bundle": bundle}, HUMAN)
        await switch(empty, {**again, "bindings": []})
        assert await execute(empty, "export", {"target": target}, HUMAN) == bundle
        await switch(taken, {"source": variant_text(mine), "bindings": []})
        with pytest.raises(ValueError, match="version_conflict"):
            await execute(taken, "import", {"bundle": bundle}, HUMAN)
        forged = json.loads(json.dumps(bundle))
        forged["entries"][0]["source"] += "\n"
        with pytest.raises(ValueError, match="digest_mismatch"):
            await execute(empty, "import", {"bundle": forged}, HUMAN)
        assert digest(mine) != digest(source)
    finally:
        await empty.stop()
        await taken.stop()


def test_matrix_is_complete():
    cells = set()
    for name, function in globals().items():
        if name.startswith("test_n") and callable(function):
            proof = name.split("_")[1]
            for mark in function.pytestmark:
                if mark.args[0] == "kind":
                    cells |= {(kind, proof) for kind in mark.args[1]}
    expected = {
        (kind, f"n{n}") for kind in [*CATEGORIES, "contract_blueprint"] for n in range(1, 8)
    }
    assert len(expected) == 168 and cells == expected
    assert set(PROBES) == set(CATEGORIES) == {*STEPS, *ATTACHED}
