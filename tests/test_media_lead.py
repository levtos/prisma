import json
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

from core_contracts.declarative import Evaluation, check_definition
from core_contracts.declarative_models import DeclarativeDefinition
from core_contracts.quality import ReasonCode, unknown

from .test_beta_wake import valid

NOW = datetime(2027, 1, 1, tzinfo=UTC)
ROOT = Path(__file__).parents[1]


def evaluate(node, **inputs):
    data = json.loads((ROOT / "examples/lead-templates-v3.json").read_text(encoding="utf-8"))[0]
    definition = DeclarativeDefinition.model_validate(data)
    check_definition(definition)
    ev = Evaluation(
        definition,
        {
            name: valid(value)
            if value is not None
            else unknown(ReasonCode.INPUT_UNKNOWN, name, NOW)
            for name, value in inputs.items()
        },
        NOW,
        NS(node=node),
        parameters={},
    )
    return {name: ev.evaluate(rule).value for name, rule in definition.outputs.items()}


def test_independent_player_when_tv_power_unknown():
    node = {}
    base = dict(tv_power=None, device=None, homepods="playing", appletv_title="synthetic-a")
    playing = evaluate(node, appletv="playing", **base)
    assert playing["value"] == "appletv"
    pause = evaluate(node, appletv="paused", **base)
    assert pause["paused"] and not playing["paused"]
    assert pause["title_key"] == playing["title_key"] and pause["title_key"]
    assert pause["session_id"] == playing["session_id"] and pause["session_id"]
    assert "synthetic-a" not in str(playing)
    assert playing["appletv_title_key"] == playing["title_key"]
    assert playing["homepods_session_id"] != playing["session_id"]
    assert evaluate({}, appletv="playing", **base)["title_key"] != playing["title_key"]
    other = evaluate(node, appletv="playing", **{**base, "appletv_title": "synthetic-b"})
    assert other["title_key"] != playing["title_key"]
    assert evaluate(node, appletv="off", **base)["value"] is None
    again = evaluate(node, appletv="playing", **base)
    assert again["session_id"] != playing["session_id"]
    assert again["title_key"] == playing["title_key"]


@pytest.mark.parametrize("source", ["appletv", "tv", "ps5", "nintendo", "pc", "homepods"])
def test_sources(source):
    inputs = {"tv_power": source not in ("pc", "homepods"), "device": source}
    node = {}
    assert evaluate(node, **inputs, **{source: "paused"})["paused"]
    for state in ("idle", "off"):
        result = evaluate(node, **inputs, **{source: state})
        assert result[source] == state and not result["paused"]
    menu = evaluate(node, **inputs, **{source: "menu"})
    assert menu["title_key"] and not menu["paused"]
    assert evaluate(node, **inputs, **{source: "menu"})["title_key"] == menu["title_key"]


def test_v2_requires_power_even_with_audio():
    data = json.loads((ROOT / "examples/interface-templates-b22.json").read_text(encoding="utf-8"))
    definition = DeclarativeDefinition.model_validate(
        next(t for t in data if t["type_id"] == "media.lead_device")
    )
    ev = Evaluation(
        definition,
        {
            "tv": unknown(ReasonCode.INPUT_UNKNOWN, "tv", NOW),
            "device": unknown(ReasonCode.INPUT_UNKNOWN, "device", NOW),
            "playing": valid(True),
        },
        NOW,
    )
    old = ev.evaluate(definition.outputs["value"])
    assert old.status == "unresolved" and old.value is None
