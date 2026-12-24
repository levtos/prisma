"""room.dark also names what each meter read before a lamp is taken off (#330)."""

import json
from datetime import timedelta
from pathlib import Path

from core_contracts.declarative import check_definition
from core_contracts.declarative_models import DeclarativeDefinition
from core_contracts.resource_facts import darkness

from .test_beta_wake import valid
from .test_resource_facts import NOW

EXAMPLES = Path(__file__).parents[1] / "examples"
RAW = {"raw_primary", "raw_secondary", "raw_outdoor"}


def room(*rows):
    return next(row for row in rows if row["type_id"] == "room.dark")


def shipped(version):
    return room(*json.loads((EXAMPLES / f"lighting-templates-v{version}.json").read_bytes()))


def event(inputs, node=None, origin="input", **measurement):
    from types import SimpleNamespace as NS

    return NS(
        now=NOW,
        context=NS(node={} if node is None else node, origin=origin),
        parameters={"measurement": {"room": "living", **measurement}},
        inputs=inputs,
    )


def lit(name, brightness=200):
    return valid({"power": True, "resource": name, "brightness": brightness})


def test_version_two_only_adds_fields():
    old, new = shipped(1), shipped(2)
    check_definition(DeclarativeDefinition.model_validate(new))
    assert new["type_version"] == 2
    assert {name for name in new["outputs"] if name not in old["outputs"]} == RAW
    for part in ("inputs", "parameter_schema", "language_version", "display_name"):
        assert new[part] == old[part], part
    for name in old["outputs"]:
        assert new["outputs"][name] == old["outputs"][name]
        assert new["schema"]["fields"][name] == old["schema"]["fields"][name]


def test_lamp_without_curve_keeps_both_readings():
    result = darkness(
        event({"primary": valid(120), "secondary": valid(75), "lamp_1": lit("unmeasured")})
    )
    # The meters are unusable for the decision, which is exactly when a lamp is measured.
    assert "lux" not in result and "value" not in result
    assert result["reason"].value == "primary_calibration,secondary_calibration,outdoor_missing"
    assert result["raw_primary"].value == 120 and result["raw_secondary"].value == 75
    assert result["raw_outdoor"].status == "not_applicable"


def test_reading_keeps_its_own_time_and_quality():
    measured = valid(120).model_copy(
        update={"measured_at": NOW - timedelta(seconds=40), "quality": "degraded"}
    )
    result = darkness(event({"primary": measured, "lamp_1": lit("unmeasured")}))
    assert result["raw_primary"].measured_at == NOW - timedelta(seconds=40)
    assert result["raw_primary"].quality == "degraded"


def test_reading_stays_raw_while_the_decision_uses_the_corrected_value():
    meter = {"calibration": [{"lamps": ["a"], "points": [{"level": 200, "lux": 100}]}]}
    result = darkness(event({"primary": valid(120), "lamp_1": lit("a")}, primary=meter))
    assert result["lux"].value == 20 and result["raw_primary"].value == 120


def test_missing_meter_has_no_reading():
    result = darkness(event({"secondary": valid(30), "outdoor": valid(900)}))
    assert result["raw_secondary"].value == 30 and result["raw_outdoor"].value == 900
    assert result["raw_primary"].status == "not_applicable"
    # A connected meter with a useless reading stays unknown, not a number.
    broken = darkness(event({"primary": valid(-1)}))
    assert "raw_primary" not in broken and "value" not in broken


async def test_published_room_keeps_its_availability_and_has_no_new_problem(runtime, config):
    from core_contracts.freshness_templates import upgrade_document

    from .conftest import activate
    from .test_beta_media import observe

    definition = shipped(2)
    config["config_schema_version"] = 3
    config["fingerprint_version"] = 3
    config["definitions"] = [definition]
    config["sources"][0].update(
        source_type="numeric", value_schema=definition["inputs"][0]["schema"]
    )
    config["bindings"][0].update(
        adapter={"kind": "ha_state", "ha_entity_id": "sensor.synthetic_lux"},
        transform={"kind": "type_cast", "target": "number"},
    )
    config["contracts"] = [
        {
            "contract_id": "fixture.room",
            "type_id": "room.dark",
            "type_version": 2,
            "enabled": True,
            "parameters": {"measurement": {"room": "hall"}},
            "inputs": [{"name": "primary", "ref": "source.a"}],
        }
    ]
    await activate(runtime, upgrade_document(config))
    await observe(runtime, "a", 42)
    envelope = runtime.snapshot()["contracts"]["fixture.room"]
    fields = envelope["fields"]
    assert fields["raw_primary"]["value"] == 42 and fields["raw_primary"]["measured_at"]
    assert fields["raw_secondary"]["status"] == "not_applicable"
    assert envelope["available"] is True


def test_reading_after_a_restart():
    node = {}
    darkness(event({"primary": valid(20)}, node))
    result = darkness(event({"primary": valid(25)}, node, origin="restore"))
    assert result["raw_primary"].value == 25 and result["value"].value is True


def test_bathroom_reads_its_meter_too():
    result = darkness(event({"primary": valid(64)}, room="bath"))
    assert result["value"].value is True and result["raw_primary"].value == 64
