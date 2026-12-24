"""A source decides whether a state that Home Assistant only assumes may count (#326)."""

import copy
import json
from pathlib import Path

import pytest

from core_contracts.adapters.ha import BridgeAdapter
from core_contracts.evidence import Observation
from core_contracts.extensions.catalog.catalog_cleanup import transitions
from core_contracts.freshness_templates import upgrade_document
from core_contracts.registry import (
    RegistryConfig,
    context_compatibility,
    diff,
    observation_fingerprints,
    storage_document,
)
from core_contracts.runtime import Runtime
from core_contracts.testing.contract_types import type_registry
from tests.conftest import activate
from tests.test_beta_media import CATALOGS, source
from tests.test_catalog_playback import counts

ROOT = Path(__file__).parents[1] / "examples"
TV = "media_player.synthetic_tv"
CHAIN = {
    "tv.power": ("device.media_power", 1, {"state": "source.state"}, {}),
    "tv.source": (
        "media.tv_source",
        1,
        {"tv": "tv.power.value", "source": "source.input"},
        {"source_grace_s": 5},
    ),
    "tv.device": ("media.tv_device", 1, {"tv": "tv.power.value", "source": "tv.source.value"}, {}),
    "tv.usage": (
        "media.tv_usage",
        2,
        {"applicable": "tv.power.value", "source": "tv.source.value"},
        {},
    ),
    "tv.lead": (
        "media.lead_device",
        1,
        {"tv": "tv.power.value", "device": "tv.device.value", "playing": "source.playing"},
        {},
    ),
}


def household(config, *, accept):
    definitions = {
        (row["type_id"], row["type_version"]): row
        for name in ("media-templates-v1", "media-templates-v2")
        for row in json.loads((ROOT / f"{name}.json").read_text(encoding="utf-8"))
    }
    doc = copy.deepcopy(config)
    text = {"type": "text", "required": True, "physical_state": False}
    truth = {"type": "bool", "required": True, "physical_state": False}
    doc.update(
        config_schema_version=3,
        fingerprint_version=3,
        dependencies=[dict(dependency_id="dep.ha", kind="ha", monitor="internal")],
        definitions=[definitions[kind, version] for kind, version, _, _ in CHAIN.values()],
        catalogs=CATALOGS,
        sources=[source("state", text), source("input", text), source("playing", truth)],
        bindings=[
            dict(
                binding_id="binding.state",
                source_id="source.state",
                adapter=dict(kind="ha_state", ha_entity_id=TV),
            ),
            dict(
                binding_id="binding.input",
                source_id="source.input",
                adapter=dict(kind="ha_attribute", ha_entity_id=TV, ha_attribute="source"),
            ),
            dict(
                binding_id="binding.playing",
                source_id="source.playing",
                adapter=dict(kind="ha_state", ha_entity_id="binary_sensor.synthetic_playing"),
                transform=dict(kind="type_cast", target="bool"),
            ),
        ],
        contracts=[
            dict(
                contract_id=key,
                type_id=kind,
                type_version=version,
                enabled=True,
                parameters=parameters,
                inputs=[dict(name=name, ref=ref) for name, ref in inputs.items()],
            )
            for key, (kind, version, inputs, parameters) in CHAIN.items()
        ],
    )
    for row in doc["sources"]:
        del row["origin"]
        row["dependency_id"] = "dep.ha"
        if accept and row["source_id"] != "source.playing":
            row["accept_assumed_state"] = True
    return upgrade_document(doc)


async def report(runtime, state, *, kind="live_change", **attributes):
    """What the TV integration sends: ``assumed_state`` while on, nothing of it on idle."""
    runtime.clock.advance(0.5)
    stamp = runtime.clock.now_utc().isoformat()
    adapter = BridgeAdapter(runtime, None, "ws://unused", "synthetic")
    adapter.sequence = runtime.state.generation + 1
    row = {
        "state": state,
        "attributes": attributes,
        "last_changed": stamp,
        "last_reported": stamp,
        "last_updated": stamp,
    }
    for binding in runtime.config.bindings:
        if binding.adapter.ha_entity_id == TV:
            await runtime.submit(
                "observation",
                adapter.observation(binding, row, kind, {"time_fired": stamp}, runtime.config),
            )


def answers(runtime):
    contracts = runtime.snapshot()["contracts"]
    return {
        key: (field["status"], field["value"])
        for key in CHAIN
        for field in [contracts[key]["fields"]["value"]]
    }


ON = dict(assumed_state=True, source="Synthetic input")
CHAIN_ON = {
    "tv.power": ("valid", True),
    "tv.source": ("valid", "Synthetic input"),
    "tv.device": ("valid", "sonstige"),
    "tv.usage": ("valid", "other"),
    "tv.lead": ("valid", "keines"),
}


async def test_the_default_keeps_refusing_as_in_1_3_0(runtime, config):
    await activate(runtime, household(config, accept=False))
    await report(runtime, "on", **ON)
    assert {status for status, _ in answers(runtime).values()} <= {"unknown", "unresolved"}
    reason = runtime.snapshot()["contracts"]["tv.power"]["fields"]["value"]["reasons"][0]
    assert reason["code"] == "input_unknown"
    await report(runtime, "idle", source="Synthetic input")
    assert answers(runtime)["tv.power"] == ("valid", True)


async def test_the_tv_chain_answers_while_the_tv_is_on(runtime, config):
    await activate(runtime, household(config, accept=True))
    for state, attributes, power in (
        ("on", ON, True),
        ("idle", {"source": "Synthetic input"}, True),
        ("on", ON, True),
        ("off", {}, False),
    ):
        await report(runtime, state, **attributes)
        assert answers(runtime)["tv.power"] == ("valid", power)
        if power:
            assert answers(runtime) == CHAIN_ON
    assert answers(runtime)["tv.device"] == ("valid", "none")


async def test_an_admitted_assumption_stays_visible_as_evidence(runtime, config):
    await activate(runtime, household(config, accept=True))
    await report(runtime, "on", **ON)
    field = runtime.snapshot()["contracts"]["tv.power"]["fields"]["value"]
    stored = await runtime.store.evidence(field["evidence"][0])
    document = stored.get("observation", stored)
    assert document["assumed_state"] is True and document["assumed_accepted"] is True
    rows = {row["source_id"]: row for row in runtime.current_sources(runtime.state)}
    assert rows["source.state"]["assumed"] == "accepted"


async def test_switching_the_setting_uses_the_stored_report_in_both_directions(runtime, config):
    await activate(runtime, household(config, accept=False))
    await report(runtime, "on", **ON)
    rows = {row["source_id"]: row for row in runtime.current_sources(runtime.state)}
    assert rows["source.state"]["assumed"] == rows["source.input"]["assumed"] == "refused"
    await activate(runtime, household(config, accept=True))
    assert answers(runtime)["tv.power"] == ("valid", True)
    await activate(runtime, household(config, accept=False))
    assert answers(runtime)["tv.power"][0] == "unknown"


async def test_a_restored_assumption_waits_for_a_new_report(runtime, config):
    await activate(runtime, household(config, accept=True))
    await report(runtime, "on", **ON)
    await runtime.stop()
    restarted = Runtime(runtime.store, runtime.clock, runtime.types)
    await restarted.start()
    try:
        field = restarted.snapshot()["contracts"]["tv.power"]["fields"]["value"]
        assert field["status"] == "unknown"
        assert field["reasons"][0]["code"] == "input_restored"
        assert not any("assumed" in row for row in restarted.current_sources(restarted.state))
        await report(restarted, "on", restored=True, **ON)
        assert answers(restarted)["tv.power"][0] == "unknown"
        await report(restarted, "on", kind="snapshot", **ON)
        assert answers(restarted)["tv.power"] == ("valid", True)
    finally:
        await restarted.stop()


async def test_an_unreachable_or_unmapped_report_stays_unusable(runtime, config):
    await activate(runtime, household(config, accept=True))
    for state in ("unavailable", "unknown", "synthetic_unmapped"):
        await report(runtime, state, **ON)
        assert answers(runtime)["tv.power"][0] == "unknown"


def test_the_default_leaves_no_trace_in_documents_and_fingerprints(config):
    runtime_types = type_registry()
    off = RegistryConfig.model_validate(household(config, accept=False))
    on = RegistryConfig.model_validate(household(config, accept=True))
    assert "accept_assumed_state" not in json.dumps(storage_document(off))
    explicit = storage_document(off)
    for row in explicit["sources"]:
        row["accept_assumed_state"] = False
    explicit = RegistryConfig.model_validate(explicit)
    assert context_compatibility(off, runtime_types) == context_compatibility(
        explicit, runtime_types
    )
    # The stored report is the same evidence; only its assessment changes.
    assert observation_fingerprints(off) == observation_fingerprints(on)
    changed = diff(off, on, runtime_types)
    assert "source.state" in json.dumps(changed)


def test_an_entry_by_hand_cannot_be_assumed(config):
    document = household(config, accept=False)
    document["sources"][0].update(origin="manual", accept_assumed_state=True)
    with pytest.raises(ValueError, match="assumed_state_requires_device"):
        RegistryConfig.model_validate(document)


@pytest.mark.parametrize("accept", [False, True])
async def test_title_catalog_counts_a_playback_only_with_the_setting(runtime, config, accept):
    from tests.test_beta_media import configuration, observe

    document = configuration(config, "media.homepods_class")
    document["dependencies"].append(dict(dependency_id="dep.ha", kind="ha", monitor="internal"))
    for row in document["sources"]:
        if row["source_id"] in {"source.artist", "source.title"}:
            del row["origin"]
            row["dependency_id"] = "dep.ha"
            if accept:
                row["accept_assumed_state"] = True
    for row in document["bindings"]:
        name = row["source_id"].partition(".")[2]
        if name in {"artist", "title"}:
            row["adapter"] = dict(
                kind="ha_attribute", ha_entity_id=TV, ha_attribute="media_" + name
            )
    await activate(runtime, document)
    await observe(runtime, "applicable", True)
    await report(
        runtime,
        "playing",
        assumed_state=True,
        media_artist="Synthetic Artist",
        media_title="Synthetic Title",
    )
    runtime.clock.advance(3)
    await runtime.submit("catalog_tick")
    assert list(counts(runtime).values()) == ([1] if accept else [])


@pytest.mark.parametrize("accepted", [False, True])
def test_transition_proof_uses_only_admitted_assumptions(config, accepted):
    document = household(config, accept=accepted)
    for name in ("artist", "title"):
        row = copy.deepcopy(document["bindings"][1])
        row.update(binding_id="binding." + name)
        row["adapter"]["ha_attribute"] = "media_" + name
        document["bindings"].append(row)
    parsed = RegistryConfig.model_validate(document)
    history = []
    for second, artist, title in ((0, "A", "Old"), (1, "A", "New"), (3, "B", "New")):
        for name, value in (("artist", artist), ("title", title)):
            stamp = f"2026-01-01T12:00:0{second}+00:00"
            history.append(
                Observation(
                    source_id="source.input",
                    binding_id="binding." + name,
                    adapter="ha_attribute",
                    value_raw=value,
                    ha_time_fired=stamp,
                    received_at=stamp,
                    observation_kind="live_change",
                    assumed_state=True,
                    assumed_accepted=accepted,
                    epoch_id="epoch",
                    ingest_seq=second,
                ).storage_document()
            )
    proven, _ = transitions(history, parsed)
    assert proven == ({'["A","New"]'} if accepted else set())
