"""An activation publishes and stores only the contracts it can change (#333)."""

import copy

import pytest

from core_contracts.clock import FakeClock
from core_contracts.registry import storage_document

from .conftest import activate_draft
from .load.household import (
    FOLLOWERS,
    START,
    answer,
    build,
    closed,
    database,
    factor_tool,
    opened,
    report_minutes,
    switch,
    value_blueprint,
)
from .test_target_query_postgres import lamps

pytestmark = pytest.mark.postgres
CONTRACTS = 24


async def edited(runtime, change) -> None:
    document = copy.deepcopy(storage_document(runtime.config))
    change(document)
    draft = await runtime.submit("draft_create", {"config": document})
    await activate_draft(runtime, draft)


def row(document, collection, name, key):
    return next(item for item in document[collection] if item[name] == key)


# Each step names the contracts it may change; everything else must stay as it is.
STEPS = {
    "a tool changes one contract and its followers": (
        lambda runtime: switch(runtime, {"source": factor_tool(2, 30)}),
        {"load.consumer", *(f"load.follow{i}" for i in range(1, FOLLOWERS + 1))},
    ),
    "a source changes its freshness": (
        lambda runtime: edited(
            runtime,
            lambda d: row(d, "sources", "source_id", "source.minutes")["freshness"].update(
                mode="periodic_ttl", interval_s=600
            ),
        ),
        None,
    ),
    "one contract is switched off": (
        lambda runtime: edited(
            runtime,
            lambda d: row(d, "contracts", "contract_id", "load.c1").update(enabled=False),
        ),
        {"load.c1"},
    ),
    "it comes back": (
        lambda runtime: edited(
            runtime,
            lambda d: row(d, "contracts", "contract_id", "load.c1").update(enabled=True),
        ),
        {"load.c1"},
    ),
    "one contract is deleted": (
        lambda runtime: edited(
            runtime,
            lambda d: d["contracts"].remove(row(d, "contracts", "contract_id", "load.c2")),
        ),
        {"load.c2"},
    ),
    "a template gets a new version for its users": (
        lambda runtime: switch(
            runtime,
            {
                "source": value_blueprint(2),
                "bindings": [{"contract_id": "load.c3", "inputs": {"minutes": "source.minutes"}}],
            },
        ),
        {"load.c3"},
    ),
}


def meaning(runtime) -> dict:
    """What a reader acts on; revision, sequence and times are the run's own."""
    return {
        key: {
            name: (field["status"], field["value"], field["quality"], field["reasons"])
            for name, field in contract["fields"].items()
        }
        | {"health": contract["contract_health"], "available": contract["available"]}
        for key, contract in runtime.snapshot()["contracts"].items()
    }


async def test_skipped_contracts_answer_as_if_all_had_been_evaluated():
    clocks = FakeClock(START), FakeClock(START)
    async with database() as one, database() as two:
        runs = []
        try:
            for dsn, clock in zip((one, two), clocks, strict=True):
                await build(dsn, clock, 6, CONTRACTS)
                runtime, store = await opened(dsn, clock)
                runs.append((runtime, store))
                clock.advance(1)
                await report_minutes(runtime, 2, 2)
            narrow, full = (runtime for runtime, _ in runs)
            store = runs[0][1]
            full.reuse_unaffected = False
            assert meaning(narrow) == meaning(full)
            sequence = 2
            for name, (step, changed) in STEPS.items():
                before = narrow.snapshot()["contracts"]
                stored = await store.writer.fetchval("SELECT count(*) FROM contract_state_history")
                for (runtime, _), clock in zip(runs, clocks, strict=True):
                    clock.advance(1)
                    await step(runtime)
                assert meaning(narrow) == meaning(full), name
                after = narrow.snapshot()["contracts"]
                moved = {k for k in before.keys() | after.keys() if before.get(k) != after.get(k)}
                if changed is not None:
                    assert moved == changed, name
                    now = await store.writer.fetchval("SELECT count(*) FROM contract_state_history")
                    assert now - stored <= len(changed), name
                # The next reading reaches every contract, also the ones left alone.
                sequence += 1
                for (runtime, _), clock in zip(runs, clocks, strict=True):
                    clock.advance(1)
                    await report_minutes(runtime, sequence, sequence)
                assert meaning(narrow) == meaning(full), name
            assert answer(narrow, "load.c5") == sequence
            # Nothing of it lives only in memory.
            expected = meaning(narrow)
            await closed(*runs.pop(0))
            runtime, store = await opened(one, clocks[0])
            runs.insert(0, (runtime, store))
            clocks[0].advance(1)
            await report_minutes(runtime, sequence, 1)
            assert meaning(runtime) == expected
        finally:
            for runtime, store in runs:
                await closed(runtime, store)


async def test_full_activation_keeps_the_revision_of_untouched_lamps(
    config, aiohttp_client, tmp_path
):
    from .test_registry_objects_postgres import started
    from .test_target_query_postgres import published, target

    async with database() as dsn:
        store, runtime, _, client, admin = await started(
            dsn, lamps(config), aiohttp_client, tmp_path
        )
        try:
            old = {key: published(runtime, key) for key in ("fixture.one", "fixture.two")}

            def rewire(document):
                row(document, "bindings", "binding_id", "binding.two")["adapter"][
                    "ha_entity_id"
                ] = "light.synthetic_other"

            await edited(runtime, rewire)
            assert published(runtime, "fixture.one") == old["fixture.one"]
            assert published(runtime, "fixture.two") != old["fixture.two"]
            one = runtime.snapshot()["contracts"]["fixture.one"]
            for revision in (
                old["fixture.one"],
                str(one["registry_revision"]),
                str(runtime.state.active_revision),
            ):
                response = await target(client, admin, "fixture.one", revision)
                assert (await response.json())["entity_id"] == "light.synthetic_one"
            assert (await target(client, admin, "fixture.two", old["fixture.two"])).status == 409
            new = await target(client, admin, "fixture.two", published(runtime, "fixture.two"))
            assert (await new.json())["entity_id"] == "light.synthetic_other"
        finally:
            await client.close()
            await runtime.stop()
            await store.close()
