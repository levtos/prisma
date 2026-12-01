"""Drafts carry their base on row storage (#241, part of #208)."""

import copy

import pytest

from core_contracts.authoring import base_delta, draft_base, rebuild_base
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
from .test_object_publication_postgres import seed_legacy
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
    assert rebuild_base(document, delta) == base
    # Only objects that differ are stored, never the whole configuration.
    assert "fixture.echo" not in str(delta["collections"].get("contracts", {}).get("items", {}))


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
        document = copy.deepcopy(storage_document(runtime.config))
        document["definitions"] = [{**definition(), "type_id": "test.unused"}]
        draft = await runtime.submit("draft_create", {"config": document})
        assert draft_base(draft) == storage_document(runtime.config)
        # The active configuration moves on several times, the change log grows.
        for name in ("Synthetic first", "Synthetic second", "Synthetic third"):
            current = copy.deepcopy(storage_document(runtime.config))
            current["sources"][0]["display_name"] = name
            await activate(runtime, current)
        stored = runtime.state.tables["registry_draft"][draft["draft_id"]]
        assert stored["base_revision"] < runtime.state.active_revision
        # The draft's own base proves its checksum; no manual comparison is needed.
        session = await runtime.submit(
            "continuation_start", {"draft_id": draft["draft_id"], "draft_version": 1}
        )
        assert not session["manual"]
        assert checksum(session["base"]) == stored["base_checksum"]
        assert not session.get("conflicts")
        finished = await runtime.submit(
            "continuation_finish",
            {
                "session_id": session["session_id"],
                "session_version": session["session_version"],
                "request_id": session["request_id"],
            },
        )
        target = runtime.state.tables["registry_draft"][finished["draft_id"]]
        assert [d["type_id"] for d in target["config"]["definitions"]] == ["test.unused"]
        assert target["config"]["sources"][0]["display_name"] == "Synthetic third"
        assert draft_base(target) == storage_document(runtime.config)
    finally:
        await runtime.stop()
        await store.close()
