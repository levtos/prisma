"""Draft activation and import write exactly the changed objects on row storage (#208)."""

import copy

import pytest

from core_contracts.clock import FakeClock
from core_contracts.extensions.catalog.managed_catalog import head
from core_contracts.persistence import PostgresStore
from core_contracts.registry import storage_document
from core_contracts.runtime import Runtime
from core_contracts.testing.contract_types import type_registry

from .conftest import activate, activate_draft
from .test_core import NOW
from .test_managed_catalog import change, configured, request
from .test_object_publication_postgres import seed_legacy
from .test_portable import export, plan, stage
from .test_postgres import MIGRATIONS
from .test_postgres import database as database

pytestmark = pytest.mark.postgres


async def changes(store):
    rows = await store.writer.fetch(
        "SELECT kind, count(*) AS n FROM cc_object_change GROUP BY kind"
    )
    return {row["kind"]: row["n"] for row in rows}


def delta(after, before):
    return {k: after.get(k, 0) - before.get(k, 0) for k in after.keys() | before.keys()} | {}


async def opened(database, config):
    clock = FakeClock(NOW)
    await seed_legacy(database, configured(config), clock)
    store = PostgresStore(database, MIGRATIONS, tls=False, object_storage=True)
    await store.open()
    runtime = Runtime(store, clock, type_registry())
    await runtime.start()
    rows = [change(f"Synthetic {index}") for index in range(5)]
    await runtime.submit("catalog_write", {"request": request(runtime, rows)})
    return store, runtime


async def test_draft_activation_writes_only_changed_objects_and_survives_restart(database, config):
    store, runtime = await opened(database, config)
    try:
        before = await changes(store)
        document = copy.deepcopy(storage_document(runtime.config))
        second = {**copy.deepcopy(document["contracts"][0]), "contract_id": "fixture.second"}
        document["contracts"].append(second)
        document["sources"][0]["display_name"] = "Synthetic renamed source"
        await activate(runtime, document)
        assert {k: v for k, v in delta(await changes(store), before).items() if v} == {
            "contract": 1,
            "source": 1,
        }
        assert [c.contract_id for c in runtime.config.contracts] == [
            "fixture.echo",
            "fixture.second",
        ]
        active = storage_document(runtime.config)
        await runtime.stop()
        runtime = Runtime(store, runtime.clock, type_registry())
        await runtime.start()
        assert storage_document(runtime.config) == active
        assert runtime.state.tables["contract_state_current"]["fixture.second"]
        with pytest.raises(ValueError, match="registry_rollback_unavailable"):
            await runtime.submit(
                "rollback",
                {"revision": 1, "expected_active_revision": runtime.state.active_revision},
            )
    finally:
        await runtime.stop()
        await store.close()


async def test_import_restores_only_the_changed_catalog_entry(database, config):
    store, runtime = await opened(database, config)
    try:
        package = await export(runtime)
        catalog = runtime.config.catalogs[0]
        revision = head(runtime.state, catalog)["revision"]
        edited = request(runtime, [change("Synthetic 2", classification="other")], revision)
        assert (await runtime.submit("catalog_write", {"request": edited}))["changed"] == 1
        before = await changes(store)
        preview = await plan(runtime, package)
        # The edited entry differs from the file; the import takes the file's version.
        resolutions = {key: "file" for key in preview["unresolved"]}
        assert len(resolutions) == 1
        preview = await plan(runtime, package, resolutions=resolutions)
        assert preview["unresolved"] == []
        draft = await stage(runtime, package, preview, resolutions=resolutions)
        await activate_draft(runtime, draft)
        assert {k: v for k, v in delta(await changes(store), before).items() if v} == {
            "catalog_entry": 1
        }
        entries = head(runtime.state, runtime.config.catalogs[0])["entries"]
        assert {row["classification"] for row in entries.values()} == {"example"}
        await runtime.stop()
        runtime = Runtime(store, runtime.clock, type_registry())
        await runtime.start()
        entries = head(runtime.state, runtime.config.catalogs[0])["entries"]
        assert {row["classification"] for row in entries.values()} == {"example"}
    finally:
        await runtime.stop()
        await store.close()
