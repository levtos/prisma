from datetime import UTC, datetime, timedelta
from types import SimpleNamespace as NS

import pytest

from core_contracts.ha_context import Attribution, HAContext
from core_contracts.quality import FieldValue, ReasonCode, unknown
from core_contracts.resource_facts import darkness, group, resource, targets

from .test_beta_wake import valid

NOW = datetime(2027, 3, 5, tzinfo=UTC)


def test_k8():
    c = NS(
        contract_id="lamp.a",
        inputs=[NS(name="power", ref="source.a"), NS(name="brightness", ref="source.b")],
    )
    registry = NS(
        bindings=[NS(source_id=i.ref, adapter=NS(ha_entity_id="synthetic")) for i in c.inputs]
    )
    event = NS(
        reference="one",
        observation_kind="live_change",
        ha_change_epoch="epoch",
        source_id="source.a",
        ha_time_fired=NOW,
        received_at=NOW,
        ha_context=HAContext(user_id="synthetic"),
        attribution=None,
    )
    ctx = NS(
        registry=registry,
        state=NS(active_revision=10),
        contract=c,
        node={},
        event=event,
        origin="input",
    )
    power = FieldValue(
        status="valid",
        quality="healthy",
        value=True,
        evidence=("one",),
        measured_at=NOW,
        attribution=Attribution(kind="known_user", basis="interactive"),
    )
    ev = NS(context=ctx, definition=NS(type_id="resource.light"), inputs={"power": power}, now=NOW)
    assert resource(ev)["origin"].status != "valid"
    ctx.event = None
    ev.now += timedelta(seconds=5)
    first = resource(ev)
    assert "entity_id" not in first
    assert first["origin"].value == "manual" and first["observed_at"].value == NOW.isoformat()
    assert first["observation_id"] == resource(ev)["observation_id"]
    event.attribution = Attribution(
        kind="known_automatic", basis="registered_context", producer_id="test"
    )
    event.reference = "two"
    ev.inputs["power"] = power.model_copy(update={"evidence": ("two",)})
    ctx.event = event
    second = resource(ev)
    assert second["producer_id"].value == "test" and second["origin"].value == "automatic"
    assert second["observation_id"] != first["observation_id"]
    ctx.origin = "restore"
    assert "origin" not in resource(ev)
    registry.bindings[1].adapter.ha_entity_id = "other"
    with pytest.raises(ValueError):
        targets(c, registry)
    registry.bindings[0].adapter.ha_entity_id = "other"
    ctx.state.active_revision += 1
    ev.inputs = {}
    new = resource(ev)
    assert new["binding_revision"].value == "11" and "origin" not in new and "value" not in new


def test_partial():
    ev = NS(
        now=NOW, context=None, inputs={"a": valid({"power": True}), "b": valid({"power": False})}
    )
    assert group(ev)["value"].value == "partial"
    ev.inputs["b"] = unknown(ReasonCode.INPUT_UNKNOWN, "b", NOW)
    assert "value" not in group(ev)
    assert group(ev)["reachability"].quality == "degraded"


def test_lux():
    meter = {
        "calibration": [
            {"lamps": ["a"], "points": [{"level": 100, "lux": 50}, {"level": 200, "lux": 150}]}
        ]
    }
    ev = NS(
        now=NOW,
        context=NS(node={}, origin="tick"),
        parameters={"measurement": {"room": "living", "primary": meter}},
        inputs={"primary": valid(20), "lamp_1": valid({"power": False})},
    )
    assert darkness(ev)["value"].value is True
    ev.inputs.update(
        primary=valid(120), lamp_1=valid({"power": True, "resource": "a", "brightness": 150})
    )
    assert darkness(ev)["value"].value is True
    ev.inputs["primary"] = valid(220)
    darkness(ev)
    ev.now += timedelta(seconds=299)
    assert darkness(ev)["value"].value is True
    ev.now += timedelta(seconds=1)
    assert darkness(ev)["value"].value is False
    ev.inputs.update(
        outdoor=valid(200), lamp_1=valid({"power": True, "resource": "a", "brightness": 230})
    )
    result = darkness(ev)
    assert result["value"].quality == "degraded" and result["value"].value is True
    assert "calibration" in result["reason"].value
    del ev.inputs["outdoor"]
    assert "value" not in darkness(ev)
