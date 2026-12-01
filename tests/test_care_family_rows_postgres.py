"""Promote and group read families over the master index on row storage (#208)."""

import json
from pathlib import Path

import pytest

from core_contracts.clock import FakeClock
from core_contracts.extensions.catalog.catalog_care import all_rows
from core_contracts.persistence import PostgresStore
from core_contracts.runtime import Runtime
from core_contracts.testing.contract_types import type_registry

from .conftest import activate
from .test_beta_media_import import document
from .test_catalog_care import care
from .test_core import NOW
from .test_postgres import database as database
from .test_title_sync import apply, inspect, mapping, observed

pytestmark = pytest.mark.postgres
MIGRATIONS = Path(__file__).resolve().parents[1] / "migrations"


async def rows_runtime(database, config, titles):
    legacy = PostgresStore(database, MIGRATIONS, tls=False)
    await legacy.open()
    runtime = Runtime(legacy, FakeClock(NOW), type_registry())
    try:
        await runtime.start()
        await activate(runtime, document(config))
        assert (await apply(runtime, await inspect(runtime, titles, mapping())))["complete"]
    finally:
        await runtime.stop()
        await legacy.close()
    store = PostgresStore(database, MIGRATIONS, tls=False, object_storage=True)
    await store.open()
    runtime = Runtime(store, FakeClock(NOW), type_registry())
    await runtime.start()
    return store, runtime


async def written(store):
    return await store.writer.fetchval(
        "SELECT count(*) FROM cc_object_change WHERE kind='catalog_entry'"
    )


async def test_promote_and_group_take_families_from_the_master_index(database, config):
    names = ["Original", "Remix", "Edit", "Other A", "Other B"]
    names += [f"Bystander {index:02}" for index in range(30)]
    store, runtime = await rows_runtime(
        database, config, [observed(f"Synthetic {name}") for name in names]
    )
    try:
        catalog = runtime.config.catalogs[0]
        rows = {
            json.loads(row["key"])[1]: row["identity"]
            for row in all_rows(runtime.state, catalog).values()
        }
        family = [rows[f"Synthetic {name}"] for name in ("Original", "Remix", "Edit")]
        from core_contracts.extensions.catalog import catalog_care

        scopes = []
        unbounded = catalog_care.all_rows

        def bounded(state, catalog, *, identities=None):
            scopes.append(identities)
            return unbounded(state, catalog, identities=identities)

        catalog_care.all_rows = bounded
        try:
            await runtime.submit(
                "catalog_care_write",
                {
                    "request": care(
                        runtime, family, "group", master=family[0], classification="boost"
                    )
                },
            )
            before = await written(store)
            scopes.clear()
            result = await runtime.submit(
                "catalog_care_write", {"request": care(runtime, [family[1]], "promote")}
            )
        finally:
            catalog_care.all_rows = unbounded
        # The family and its title aliases (one per synthetic title) move together.
        assert result["changed"] == 6
        # Exactly these rows are written.
        assert await written(store) - before == 6
        # Every family lookup stays within the index scope, never the whole catalog.
        assert scopes and all(scope is not None and len(scope) < 10 for scope in scopes)
        current = all_rows(runtime.state, catalog)
        assert current[family[1]]["master_identity"] is None
        assert all(current[key]["master_identity"] == family[1] for key in (family[0], family[2]))
        assert all(current[key]["effective_classification"] == "boost" for key in family)

        # Grouping another family under the promoted master merges both families.
        other = [rows["Synthetic Other A"], rows["Synthetic Other B"]]
        await runtime.submit(
            "catalog_care_write",
            {
                "request": care(
                    runtime,
                    other,
                    "group",
                    master=other[0],
                    classification="stumm",
                    confirm_class_change=True,
                )
            },
        )
        before = await written(store)
        merged = care(
            runtime,
            [family[1], other[0]],
            "group",
            master=family[1],
            confirm_class_change=True,
        )
        await runtime.submit("catalog_care_write", {"request": merged})
        current = all_rows(runtime.state, catalog)
        assert all(current[key]["master_identity"] == family[1] for key in other)
        # The other family's master and its variant move; the bystanders stay untouched.
        assert await written(store) - before <= 6

        # A variant known only from playback joins over the sighting master index.
        from core_contracts.extensions.catalog.managed_catalog import head_key, identity

        master = current[family[1]]
        found = identity(
            master["scope"], master["media_type"], master["signal_type"], "Synthetic Live"
        )
        state = runtime.state.catalog_clone()
        state.tables["catalog_sighting"][f"{head_key(catalog)}:{found}"] = {
            "catalog": head_key(catalog),
            "identity": found,
            "key": "Synthetic Live",
            "scope": master["scope"],
            "media_type": master["media_type"],
            "signal_type": master["signal_type"],
            "source": "synthetic",
            "master_key": master["key"],
            "master_identity": family[1],
            "first_seen": NOW.isoformat(),
            "last_seen": NOW.isoformat(),
            "seen_count": 1,
        }
        await runtime._commit(state)
        promoted = care(runtime, [found], "promote")
        await runtime.submit("catalog_care_write", {"request": promoted})
        current = all_rows(runtime.state, catalog)
        assert current[found]["master_identity"] is None
        assert all(current[key]["master_identity"] == found for key in (*family, *other))
    finally:
        await runtime.stop()
        await store.close()
