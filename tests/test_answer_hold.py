"""A chosen time keeps a yes through short pauses of its signal (#345)."""

import copy
import json
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from core_contracts.registry import RegistryConfig, fingerprints
from core_contracts.replacement_check import released
from core_contracts.testing.contract_types import type_registry
from core_contracts.validation import RegistryValidationError, validate_document

from .conftest import activate
from .test_since_restart import field as answer
from .test_since_restart import report, restarted

KEY = "machine.running"
TEMPLATES = json.loads(Path("examples/sleep-templates-v1.json").read_text(encoding="utf-8"))
FACTS = json.loads(Path("examples/fact-templates-b22.json").read_text(encoding="utf-8"))


@pytest.fixture
def config(config):
    """A yes, and beside it a contract that answers with a number."""
    definitions = [
        row for row in [*TEMPLATES, *FACTS] if row["type_id"] in {"device.power", "device.battery"}
    ]
    level = {
        "type": "number",
        "required": True,
        "physical_state": False,
        "unit": next(d for d in definitions if d["type_id"] == "device.battery")["inputs"][0][
            "schema"
        ].get("unit"),
    }
    config["sources"].append(
        {
            **config["sources"][0],
            "source_id": "source.level",
            "source_type": "numeric",
            "physical_source_key": "physical.level",
            "value_schema": {key: value for key, value in level.items() if value is not None},
        }
    )
    config["bindings"].append(
        {
            "binding_id": "binding.level",
            "source_id": "source.level",
            "adapter": {"kind": "ha_state", "ha_entity_id": "sensor.example_2"},
            "transform": {"kind": "type_cast", "target": "number"},
        }
    )
    contract = config["contracts"][0]
    return {
        **config,
        "config_schema_version": 3,
        "fingerprint_version": 3,
        "definitions": definitions,
        "contracts": [
            {
                **contract,
                "contract_id": key,
                "type_id": kind,
                "inputs": [{"name": name, "ref": ref}],
            }
            for key, kind, name, ref in (
                (KEY, "device.power", "power", "source.a"),
                ("phone.battery", "device.battery", "level", "source.level"),
            )
        ],
    }


def field(runtime):
    return answer(runtime, KEY)


def since(runtime):
    return field(runtime)["since_at"]


def holding(config, seconds=180, key=KEY):
    document = copy.deepcopy(config)
    next(row for row in document["contracts"] if row["contract_id"] == key)["hold_s"] = seconds
    return document


async def pass_time(runtime, seconds):
    runtime.clock.advance(seconds)
    if runtime.next_evaluation and runtime.next_evaluation <= runtime.clock.now_utc():
        await runtime.submit("tick", None)


async def test_a_pause_shorter_than_the_time_changes_nothing(runtime, config):
    await activate(runtime, holding(config))
    await report(runtime, True, 1)
    begun = since(runtime)
    for seq in range(2, 8, 2):
        await pass_time(runtime, 30)
        await report(runtime, False, seq)
        assert field(runtime)["value"] is True and field(runtime)["status"] == "valid"
        await pass_time(runtime, 60)
        await report(runtime, True, seq + 1)
        assert field(runtime)["value"] is True
    assert since(runtime) == begun


async def test_it_ends_by_itself_when_the_time_is_over(runtime, config):
    await activate(runtime, holding(config))
    await report(runtime, True, 1)
    await report(runtime, False, 2)
    ends = runtime.clock.now_utc() + timedelta(seconds=180)
    assert runtime.next_evaluation == ends
    await pass_time(runtime, 100)
    # Another report without a signal does not start the time again.
    await report(runtime, False, 3)
    assert field(runtime)["value"] is True and runtime.next_evaluation == ends
    await pass_time(runtime, 80)
    assert field(runtime)["value"] is False
    assert datetime.fromisoformat(since(runtime)) == ends


async def test_a_no_that_was_never_a_yes_stays_a_no(runtime, config):
    await activate(runtime, holding(config))
    await report(runtime, False, 1)
    assert field(runtime)["value"] is False


async def test_a_restart_neither_forgets_nor_extends_the_time(runtime, config):
    await activate(runtime, holding(config))
    await report(runtime, True, 1)
    begun = since(runtime)
    await report(runtime, False, 2)
    runtime.clock.advance(100)
    runtime = await restarted(runtime)
    assert field(runtime)["status"] == "unknown"
    await report(runtime, False, 1)
    assert field(runtime)["value"] is True and since(runtime) == begun
    await pass_time(runtime, 80)
    assert field(runtime)["value"] is False


def test_without_the_setting_nothing_changes(config):
    types = type_registry()
    plain = RegistryConfig.model_validate(config)
    assert all("hold_s" not in row.model_dump(mode="json") for row in plain.contracts)
    held = RegistryConfig.model_validate(holding(config))
    assert fingerprints(plain, types)[KEY] != fingerprints(held, types)[KEY]
    empty = RegistryConfig.model_validate(holding(config, None))
    assert empty.model_dump(mode="json") == plain.model_dump(mode="json")


@pytest.mark.parametrize("seconds", [0, -5, 86401, 1.5, True])
def test_only_a_sensible_time_is_accepted(config, seconds):
    with pytest.raises(ValueError):
        RegistryConfig.model_validate(holding(config, seconds))


def test_only_a_yes_or_no_can_be_held(config):
    types = type_registry()
    assert validate_document(holding(config), types).contracts[0].hold_s == 180
    with pytest.raises(RegistryValidationError) as caught:
        validate_document(holding(config, 60, "phone.battery"), types)
    assert [(issue.code, issue.path) for issue in caught.value.issues] == [
        ("hold_yes_no_required", "/contracts/1/hold_s")
    ]


def test_a_held_yes_counts_as_the_no_of_its_rule_in_the_comparison(config):
    held = RegistryConfig.model_validate(holding(config)).contracts[0]
    plain = RegistryConfig.model_validate(config).contracts[0]
    yes, no = ({"value": {"value": value, "status": "valid"}} for value in (True, False))
    assert released(yes, no, held) == no
    # Without the setting a stored yes that the rule does not give stays a finding.
    assert released(yes, no, plain) == yes
    assert released(no, yes, held) == no and released(yes, yes, held) == yes
