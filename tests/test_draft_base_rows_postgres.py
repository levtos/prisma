"""Drafts carry their base on row storage (#241, part of #208)."""

import copy

import pytest

from core_contracts.authoring import base_delta, draft_base, rebuild_base, view
from core_contracts.clock import FakeClock
from core_contracts.model import checksum
from core_contracts.persistence import PostgresStore
from core_contracts.registry import storage_document
from core_contracts.runtime import Runtime
from core_contracts.testing.contract_types import type_registry

from .conftest import activate
from .test_core import NOW
from .test_declarative import definition
from .test_managed_catalog import configured
from .test_object_activation_postgres import restarted
from .test_object_publication_postgres import seed_legacy
from .test_portable import export, plan, stage
from .test_postgres import MIGRATIONS
from .test_postgres import database as database


@pytest.mark.parametrize(
    "edit",
    [
        lambda d: d["contracts"].append({**d["contracts"][0], "contract_id": "fixture.more"}),
        lambda d: d["contracts"].reverse(),
        lambda d: d["sources"][0].update(display_name="Synthetic renamed"),
        lambda d: d.pop("catalogs"),
        lambda d: d.update(history_retention=None),
        lambda d: d["contracts"].append({"display_name": "incomplete"}),
    ],
)
def test_the_base_is_rebuilt_exactly_from_the_draft_and_its_differences(config, edit):
    base = configured(config)
    base["contracts"].append({**base["contracts"][0], "contract_id": "fixture.second"})
    document = copy.deepcopy(base)
    edit(document)
    delta = base_delta(base, document)
    assert checksum(rebuild_base(document, delta)) == checksum(base)
    # Only objects that differ are stored, never the whole configuration.
    assert "fixture.echo" not in str(delta["collections"].get("contracts", {}).get("items", {}))


@pytest.mark.parametrize(("old", "new"), [(2.0, 2), (True, 1)])
def test_exact_numbers_and_types_in_collections_objects_and_document_values(old, new):
    maps = [
        {"catalog_id": "fixture.map", "version": version, "kind": "map", "entries": {"value": old}}
        for version in (1, 2)
    ]
    base = {"catalogs": maps, "history_retention": {"days": old}}
    document = copy.deepcopy(base)
    document["catalogs"][1]["entries"]["value"] = new
    document["history_retention"]["days"] = new
    delta = base_delta(base, document)
    assert list(delta["collections"]["catalogs"]["items"].values()) == [maps[1]]
    assert checksum(rebuild_base(document, delta)) == checksum(base)


def test_missing_and_null_are_distinct_at_each_document_level():
    base = {"catalogs": None, "history_retention": None}
    document = {"contracts": None, "notifications": None}
    assert rebuild_base(document, base_delta(base, document)) == base


async def test_invalid_browser_draft_carries_exact_base_and_api_hides_delta(
    runtime, config, aiohttp_client, tmp_path
):
    from .test_workbench_api import api_client

    initial = configured(config)
    initial["catalogs"].append(
        {"catalog_id": "fixture.map", "version": 1, "kind": "map", "entries": {"value": 2.0}}
    )
    await activate(runtime, initial)
    base = storage_document(runtime.config)
    document = copy.deepcopy(base)
    document["catalogs"][-1]["entries"]["value"] = 2
    document["contracts"].append({"display_name": "Synthetic incomplete contract"})
    _, client, headers = await api_client(runtime, aiohttp_client, tmp_path)
    route = "/api/v1/registry/drafts"
    response = await client.post(
        route,
        json={"config": document, "expected_active_revision": runtime.state.active_revision},
        headers=headers,
    )
    assert response.status == 200
    draft = await response.json()
    assert "base_delta" not in draft
    stored = runtime.state.tables["registry_draft"][draft["draft_id"]]
    assert type(stored["config"]["catalogs"][-1]["entries"]["value"]) is int
    assert checksum(draft_base(stored)) == checksum(base)
    assert "base_delta" not in view(runtime.state, stored)

    # Simulate a draft created before it could carry its current base.
    candidate = runtime.state.model_copy(deep=True)
    candidate.tables["registry_draft"][draft["draft_id"]].pop("base_delta")
    await runtime._commit(candidate)
    response = await client.put(
        f"{route}/{draft['draft_id']}",
        json={"config": document, "draft_version": draft["draft_version"]},
        headers=headers,
    )
    assert response.status == 200
    assert "base_delta" not in await response.json()
    stored = runtime.state.tables["registry_draft"][draft["draft_id"]]
    assert checksum(draft_base(stored)) == checksum(base)


@pytest.mark.postgres
async def test_a_template_draft_continues_after_several_saves_without_manual_comparison(
    database, config
):
    clock = FakeClock(NOW)
    await seed_legacy(database, configured(config), clock)
    store = PostgresStore(database, MIGRATIONS, tls=False, object_storage=True)
    await store.open()
    runtime = Runtime(store, clock, type_registry())
    await runtime.start()
    try:
        # Use a base that exists exclusively as rows, with no legacy document to fall back to.
        await activate(runtime, storage_document(runtime.config))
        base = storage_document(runtime.config)
        document = copy.deepcopy(base)
        document["definitions"] = [{**definition(), "type_id": "test.unused"}]
        draft = await runtime.submit("draft_create", {"config": document})
        assert checksum(draft_base(draft)) == checksum(base)
        assert await store.get("registry_revision", str(draft["base_revision"])) is None
        # The active configuration moves on several times, the change log grows.
        for name in ("Synthetic first", "Synthetic second", "Synthetic third"):
            current = copy.deepcopy(storage_document(runtime.config))
            current["sources"][0]["display_name"] = name
            await activate(runtime, current)
        updated = await runtime.submit(
            "draft_update",
            {
                "draft_id": draft["draft_id"],
                "draft_version": draft["draft_version"],
                "config": document,
                "preservation_save": True,
            },
        )
        runtime = await restarted(store, runtime)
        stored = runtime.state.tables["registry_draft"][draft["draft_id"]]
        assert stored["base_revision"] < runtime.state.active_revision
        assert stored["draft_version"] == updated["draft_version"]
        assert checksum(draft_base(stored)) == checksum(base)
        # The draft's own base proves its checksum; no manual comparison is needed.
        session = await runtime.submit(
            "continuation_start",
            {"draft_id": draft["draft_id"], "draft_version": stored["draft_version"]},
        )
        assert not session["manual"]
        assert checksum(session["base"]) == stored["base_checksum"]
        assert not session.get("conflicts")
        finish = {
            "session_id": session["session_id"],
            "session_version": session["session_version"],
            "request_id": session["request_id"],
        }
        finished = await runtime.submit("continuation_finish", finish)
        assert "base_delta" not in finished
        assert (
            "base_delta"
            not in runtime.state.tables["draft_continuation"][session["session_id"]]["result"]
        )
        assert await runtime.submit("continuation_finish", finish) == finished
        target = runtime.state.tables["registry_draft"][finished["draft_id"]]
        assert [d["type_id"] for d in target["config"]["definitions"]] == ["test.unused"]
        assert target["config"]["sources"][0]["display_name"] == "Synthetic third"
        assert checksum(draft_base(target)) == checksum(storage_document(runtime.config))
    finally:
        await runtime.stop()
        await store.close()


@pytest.mark.postgres
async def test_portable_stage_carries_row_base_across_restart(database, config):
    from .test_object_activation_postgres import opened

    store, runtime = await opened(database, config)
    try:
        await activate(runtime, storage_document(runtime.config))
        base = storage_document(runtime.config)
        package = await export(runtime)
        draft = await stage(runtime, package, await plan(runtime, package))
        assert await store.get("registry_revision", str(draft["base_revision"])) is None
        runtime = await restarted(store, runtime)
        stored = runtime.state.tables["registry_draft"][draft["draft_id"]]
        assert stored["portable"]["status"] == "prepared"
        assert checksum(draft_base(stored)) == checksum(base)
    finally:
        await runtime.stop()
        await store.close()
