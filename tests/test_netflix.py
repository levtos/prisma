"""Synthetic Apple TV and Title Resolver observations (v0.4.4)."""

import json
from pathlib import Path

import pytest

from core_contracts.adapters.ha import BridgeAdapter
from core_contracts.apple_tv_package import augment
from core_contracts.extensions.catalog.interface_upgrade import upgrade_package
from core_contracts.extensions.catalog.managed_catalog import head
from core_contracts.portable import read_package
from core_contracts.validation import validate_document
from dev.build_apple_tv_templates import build, catalog, settings
from tests.conftest import activate
from tests.test_b22_p7 import items
from tests.test_beta3_authoring import envelope
from tests.test_beta_media import configuration
from tests.test_portable import export

CASES = json.loads(
    (Path(__file__).parent / "fixtures/prisma-netflix-cases.json").read_text(encoding="utf-8")
)
PLAYER = "media_player.synthetic_apple"
RESOLVER = "media_player.synthetic_resolver"
TITLE = "media.appletv.title_class"


async def setup(runtime, config):
    doc = configuration(config, "media.appletv_class")
    doc["dependencies"].append(
        {"dependency_id": "dep.synthetic_ha", "kind": "ha", "monitor": "internal"}
    )
    await activate(runtime, doc)
    package = upgrade_package(await export(runtime))
    updated = augment(
        package, build(netflix=True), catalog(), PLAYER, settings(), netflix=(RESOLVER, 30.0)
    )
    read_package(updated)
    validate_document(updated["config"], runtime.types)
    await activate(runtime, updated["config"])
    return updated["config"]


async def send(
    runtime, entity=PLAYER, kind="live_change", state="playing", case="new_episode", **extra
):
    runtime.clock.advance(0.01)
    stamp = runtime.clock.now_utc().isoformat()
    attrs = (
        {"app_id": "netflix", "app_name": "Netflix"}
        if entity == PLAYER
        else {
            "reference_entity": PLAYER,
            "reference_state": "playing",
            "observed_at": stamp,
            "last_successful_poll": stamp,
            "netflix_session_started_at": "2026-01-01T12:00:00+00:00",
            "netflix_session_generation": 1,
            **CASES[case]["attributes"],
        }
    )
    attrs.update(extra)
    adapter = BridgeAdapter(runtime, None, "ws://unused", "synthetic")
    adapter.sequence = runtime.state.generation + 1
    for binding in runtime.config.bindings:
        if binding.adapter.ha_entity_id == entity:
            event = adapter.observation(
                binding,
                {
                    "state": state,
                    "attributes": attrs,
                    "last_changed": stamp,
                    "last_reported": stamp,
                    "last_updated": stamp,
                },
                kind,
                {"time_fired": stamp},
                runtime.config,
            )
            await runtime.submit("observation", event)
    return stamp


def output(runtime):
    return runtime.snapshot()["contracts"][TITLE]["fields"]["value"]


@pytest.mark.parametrize("case", CASES)
async def test_resolver_cases(runtime, config, case):
    await setup(runtime, config)
    await send(runtime)
    await send(runtime, RESOLVER, case=case)
    rows = runtime.state.tables["catalog_sighting"].values()
    expected = CASES[case]["proposed"]
    assert {row["key"] for row in rows} == {
        v for v in (expected["master_key"], expected["candidate_key"]) if v
    }
    # No playback is counted: a recorded title keeps the minimum of one (#365 point 9).
    assert expected["seen_count_delta"] == 0
    assert all(row["seen_count"] == minimum(row) for row in rows)
    assert not any(
        v.get("pending")
        for k, v in runtime.state.tables["service_state"].items()
        if k.startswith("catalog_playback:")
    )
    if expected["candidate_key"]:
        assert output(runtime)["configuration"]["hints"][0]["code"] == "catalog_assignment_missing"


def minimum(row):
    """An automatic main title counts its parts; every recorded title was seen once."""
    return 0 if row.get("hierarchy_master") else 1


async def test_catalog_between_preview_and_commit(runtime, config):
    doc = await setup(runtime, config)
    await send(runtime)
    draft = await runtime.submit("draft_create", {"config": doc})
    command = await envelope(runtime, draft)
    await send(runtime, RESOLVER)
    assert len(items(runtime)) == 1
    result = await runtime.submit("activate", command)
    assert result["context_effects"] == []
    assert items(runtime)[0]["seen_count"] == 1
    package = await export(runtime)
    read_package(package)
    assert any(b["adapter"].get("ha_entity_id") == RESOLVER for b in package["config"]["bindings"])


async def assign(runtime, row):
    from uuid import uuid4

    cat = next(cat for cat in runtime.config.catalogs if cat.catalog_id == "media.appletv_titles")
    await runtime.submit(
        "catalog_care_write",
        {
            "request": {
                "catalog_id": cat.catalog_id,
                "definition_version": cat.version,
                "expected_active_revision": runtime.state.active_revision,
                "expected_content_revision": head(runtime.state, cat)["revision"],
                "request_id": str(uuid4()),
                "reason": "Synthetic care",
                "identities": [row["identity"]],
                "action": "classify",
                "classification": "private",
            }
        },
    )


@pytest.mark.parametrize("series", [True, False])
async def test_partial_class_and_deadline(runtime, config, series):
    await setup(runtime, config)
    await send(runtime)
    fields = (
        {}
        if series
        else dict(
            netflix_series_id=None,
            media_content_type="movie",
            media_episode=None,
            media_season=None,
            media_series_title=None,
        )
    )
    await send(runtime, RESOLVER, **fields)
    rows = runtime.state.tables["catalog_sighting"].values()
    row = next(row for row in rows if bool(row.get("hierarchy_master")) == series)
    await assign(runtime, row)
    observed = await send(
        runtime,
        RESOLVER,
        media_content_id="81234568" if series else "81234567",
        media_title="Synthetic correction",
        **fields,
    )
    result = output(runtime)
    assert (result["status"], result["quality"], result["value"]) == (
        "valid",
        "degraded",
        "private",
    )
    assert "partial_evidence" in [reason["code"] for reason in result["reasons"]]
    assert len(items(runtime)) == (2 if series else 1)
    assert all(r["seen_count"] == minimum(r) for r in items(runtime))
    if not series:
        assert items(runtime)[0]["catalog_metadata"]["media_content_type"] == "movie"
    runtime.clock.advance(29.99)
    await runtime.submit("tick")
    assert output(runtime)["value"] == "private"
    await send(
        runtime,
        RESOLVER,
        observed_at=observed,
        media_content_id="81234568" if series else "81234567",
        **fields,
    )
    assert output(runtime)["status"] == "unknown"
    runtime.clock.advance(1)
    await runtime.submit("tick")
    assert output(runtime)["status"] == "unknown"


@pytest.mark.parametrize(
    "changes",
    [
        {"reference_entity": "media_player.other"},
        {"reference_state": "paused"},
        {"playback_state": "paused"},
        {"session_phase": "ad"},
        {"kind": "snapshot"},
        {"restored": True},
        {"assumed_state": True},
        {"poll_error": True},
        {"current_title_quality": "stale"},
        {"state": "unavailable"},
        {"netflix_session_generation": None},
        {"observed_at": "2026-01-02T00:00:00Z"},
        {"media_content_id": "0"},
        {"title_identity": "unknown"},
        {"last_successful_poll": None},
        {"session_phase": "outside"},
        {"candidate_decision": "attribution_pending"},
    ],
)
async def test_no_lookup(runtime, config, changes):
    await setup(runtime, config)
    await send(runtime)
    await send(runtime, RESOLVER, **changes)
    assert not items(runtime)
    assert not runtime.state.tables["node_state"][TITLE].get("catalog_lookups")
    assert output(runtime)["status"] == "unknown"


async def test_missing_parent_duplicate_app_switch_and_late_report(runtime, config):
    await setup(runtime, config)
    await send(runtime)
    stamp = await send(runtime, RESOLVER, netflix_series_id=None, media_episode=None)
    row = items(runtime)[0]
    assert not row.get("master_key") and "media_content_type" not in row["catalog_metadata"]
    await send(runtime, RESOLVER, netflix_series_id=None, media_episode=None, observed_at=stamp)
    assert items(runtime) == [row]
    await send(runtime, app_id="synthetic.other", app_name="Other", media_title="Synthetic item")
    await send(runtime, RESOLVER, media_content_id="8888")
    runtime.clock.advance(4)
    await runtime.submit("tick")
    assert sorted(r["seen_count"] for r in items(runtime)) == [1, 1]
    await send(runtime)
    await send(runtime, RESOLVER, observed_at=stamp, media_content_id="9999")
    assert len(items(runtime)) == 2
