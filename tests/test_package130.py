"""Cross the package boundary with actual 1.3 definitions and the historical bundle."""

import json
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

from core_contracts import solar
from core_contracts.declarative import check_definition
from core_contracts.declarative_models import DeclarativeDefinition
from core_contracts.extensions.wake.phases import compute
from core_contracts.extensions.wake.settings import PhaseWakeSettings
from core_contracts.resource_facts import group

from .test_beta_wake import valid
from .test_solar import SITE

ROOT = Path(__file__).parents[1] / "examples"


async def test_import_package_without_replacing_installed_contract(runtime, config):
    from .conftest import activate
    from .test_beta_media import configuration, field, observe, source

    doc = configuration(config, "device.pc_state")
    await activate(runtime, doc)
    await observe(runtime, "host", True)
    old = field(runtime)
    for name in (
        "solar-templates-v2",
        "sleep-templates-v3",
        "simulation-templates-v2",
        "lighting-templates-v1",
        "activity-templates-v1",
        "lead-templates-v3",
    ):
        doc["definitions"].extend(json.loads((ROOT / f"{name}.json").read_bytes()))
    await activate(runtime, doc)
    assert field(runtime) == old
    lead = doc["definitions"][-1]
    inputs = []
    for item in lead["inputs"]:
        name = item["name"]
        new = source(name, item["schema"])
        del new["freshness"]
        new["freshness_selection"] = doc["sources"][0]["freshness_selection"]
        doc["sources"].append(new)
        doc["bindings"].append(
            dict(
                binding_id="binding." + name,
                source_id="source." + name,
                adapter=dict(kind="manual"),
            )
        )
        inputs.append(dict(name=name, ref="source." + name))
    doc["contracts"].append(
        dict(
            contract_id="fixture.lead",
            type_id=lead["type_id"],
            type_version=3,
            enabled=True,
            parameters={},
            inputs=inputs,
        )
    )
    await activate(runtime, doc)
    await observe(runtime, "appletv", "playing")
    await observe(runtime, "homepods", "playing")
    assert field(runtime, contract="fixture.lead")["value"] == "appletv"
    session = field(runtime, "session_id", "fixture.lead")["value"]
    await observe(runtime, "appletv", "paused")
    assert field(runtime, "paused", "fixture.lead")["value"]
    assert session and field(runtime, "appletv_session_id", "fixture.lead")["value"] == session
    assert field(runtime) == old


async def test_bound_light_and_group_on_the_bridge(runtime, config, aiohttp_client, tmp_path):
    from uuid import uuid4

    from core_contracts.api import API
    from core_contracts.security import Tokens

    from .conftest import activate
    from .test_beta_media import field
    from .test_manual_change import advance, change, connected, request

    adapter = await connected(runtime, config)
    config["config_schema_version"] = 3
    config["fingerprint_version"] = 3
    config["definitions"] = json.loads((ROOT / "lighting-templates-v1.json").read_bytes())
    config["sources"][0]["value_schema"] = config["definitions"][0]["inputs"][0]["schema"]
    for key, kind, name, ref in [
        ("fixture.lamp", "resource.light", "power", "source.a"),
        ("fixture.group", "light.group", "member_3", "fixture.lamp.snapshot"),
    ]:
        config["contracts"].append(
            dict(
                contract_id=key,
                type_id=kind,
                type_version=1,
                enabled=True,
                parameters={},
                inputs=[dict(name=name, ref=ref)],
            )
        )
    await activate(runtime, config)
    await change(adapter, "first", user="synthetic")
    assert field(runtime, contract="fixture.group")["value"] == "all"

    def lamp(name):
        return field(runtime, name, "fixture.lamp")["value"]

    assert lamp("origin") is None
    observation = lamp("observation_id")
    assert observation
    await adapter.incoming_registration(request(adapter, "first"))
    assert lamp("producer_id") == "fixture.one" and lamp("origin") == "automatic"
    assert lamp("observation_id") == observation
    await change(adapter, "second", user="synthetic", old="on", new="off")
    await advance(runtime, 6)
    assert lamp("origin") == "manual" and lamp("observation_id") != observation
    tokens = Tokens(tmp_path)
    api = API(runtime, tokens, str(uuid4()))
    client = await aiohttp_client(api.application())
    admin = {"Authorization": "Bearer " + tokens.values["admin"]}
    consumer = {"Authorization": "Bearer " + tokens.values["consumer"]}
    path = "/api/v1/registry/active?resource=fixture.lamp&binding_revision=" + lamp(
        "binding_revision"
    )
    assert (await client.get(path, headers=consumer)).status == 403
    target = await (await client.get(path, headers=admin)).json()
    assert target["entity_id"] == config["bindings"][0]["adapter"]["ha_entity_id"]
    config["bindings"][0]["adapter"]["ha_entity_id"] = "light.synthetic_replacement"
    await activate(runtime, config)
    assert lamp("value") is None and lamp("origin") is None
    assert (await client.get(path, headers=admin)).status == 409


def test_package():
    keys = set()
    for name in (
        "interface-templates-b22",
        "solar-templates-v2",
        "sleep-templates-v3",
        "simulation-templates-v2",
        "lighting-templates-v1",
        "activity-templates-v1",
        "lead-templates-v3",
    ):
        for data in json.loads((ROOT / f"{name}.json").read_bytes()):
            definition = DeclarativeDefinition.model_validate(data)
            check_definition(definition)
            key = (definition.type_id, definition.type_version)
            assert key not in keys
            keys.add(key)
    assert ("media.lead_device", 2) in keys and ("media.lead_device", 3) in keys
    assert "wake_floor" not in PhaseWakeSettings.model_json_schema()["properties"]


def test_sun_replaces_estimate_and_expires(monkeypatch):
    day = date(2028, 2, 29)
    now = datetime(2028, 2, 29, 1, tzinfo=UTC)
    monkeypatch.setattr(solar, "SITE", SITE)
    times = solar.series(day, SITE)
    ev = SimpleNamespace(now=now, parameters={}, context=SimpleNamespace(node={}), inputs={})
    first = compute(ev)
    assert "value" not in first
    limits = first["wake_limits"].value
    assert len(limits) == 31
    assert limits["2028-03-02"]["source"] == "astronomy"
    assert limits[day.isoformat()]["provisional"]
    for event in ("rising", "setting"):
        for index, suffix in enumerate(("yesterday", "today", "tomorrow")):
            stamp = getattr(times, event)[day + timedelta(days=index - 1)]
            ev.inputs[f"{event}_{suffix}"] = valid(stamp.isoformat()).model_copy(
                update={"valid_until": now + timedelta(minutes=1)}
            )
    fresh = compute(ev)
    assert fresh["value"].value == solar.live(now, times).detail
    assert fresh["wake_limits"].value[day.isoformat()]["source"] == "sun2"
    ev.now += timedelta(minutes=2)
    stale = compute(ev)
    assert "value" not in stale
    assert stale["wake_limits"].value == limits


def test_unbound_slots_are_not_missing_members():
    context = SimpleNamespace(
        contract=SimpleNamespace(inputs=[SimpleNamespace(name="member_3", ref="lamp.a.snapshot")])
    )
    ev = SimpleNamespace(
        now=datetime(2028, 1, 1, tzinfo=UTC),
        context=context,
        inputs={"member_1": valid({"power": False}), "member_3": valid({"power": True})},
    )
    assert group(ev)["members"].value == {"lamp.a": True}
    assert group(ev)["value"].value == "all"
