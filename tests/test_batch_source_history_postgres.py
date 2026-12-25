"""A joint save reads old source versions the way a single save does (#341)."""

import copy
from uuid import uuid4

import pytest

from core_contracts.persistence import PostgresStore
from core_contracts.work_journal import WorkJournal

from .test_postgres import MIGRATIONS
from .test_postgres import database as database
from .test_registry_sources_postgres import opened, preview, save, started, wide

pytestmark = pytest.mark.postgres
BATCH = "/api/v1/registry/batch/"


async def test_joint_save_accepts_a_source_that_only_exists_as_its_own_row(
    database, config, aiohttp_client, tmp_path
):
    store, runtime, client, admin = await started(
        database, wide(config, 2), aiohttp_client, tmp_path
    )

    async def joint(document):
        return await client.post(
            BATCH + "preview",
            json={
                "config": document,
                "expected_active_revision": runtime.state.active_revision,
            },
            headers=admin,
        )

    try:
        payload = (await opened(client, admin, "source", "source.s000"))["payload"]
        extra = {**payload, "source_id": "source.extra", "physical_source_key": "physical.extra"}
        answer = await preview(client, admin, "source", "source.extra", extra)
        assert answer.status == 200, await answer.text()
        done = await save(client, admin, "source", "source.extra", await answer.json())
        assert done.status == 200
        stored = await store.source_history("source.extra")
        assert [row.keys() & {"freshness", "freshness_selection"} for row in stored] == [
            {"freshness_selection"}
        ]

        active = await client.get("/api/v1/registry/active", headers=admin)
        document = (await active.json())["config"]
        named = copy.deepcopy(document)
        for source in named["sources"]:
            source["display_name"] = "Beispiel " + source["source_id"]
        checked = await joint(named)
        assert checked.status == 200, await checked.text()
        saved = await client.post(
            BATCH + "save",
            json={
                "preview_id": (await checked.json())["preview_id"],
                "request_id": str(uuid4()),
            },
            headers=admin,
        )
        assert saved.status == 200, await saved.text()
        names = {source.source_id: source.display_name for source in runtime.config.sources}
        assert names["source.extra"] == "Beispiel source.extra"

        # A real violation is still refused and says which source it is about.
        active = await client.get("/api/v1/registry/active", headers=admin)
        changed = (await active.json())["config"]
        row = next(row for row in changed["sources"] if row["source_id"] == "source.extra")
        row["source_type"] = "numeric"
        row["value_schema"] = {
            "type": "number",
            "unit": "W",
            "required": True,
            "physical_state": False,
        }
        refused = await joint(changed)
        assert refused.status == 400
        issues = [
            issue
            for issue in (await refused.json())["issues"]
            if issue["code"] == "immutable_source_type"
        ]
        assert {issue["object_id"] for issue in issues} == {"source.extra"}
        assert {issue["parameters"]["source_name"] for issue in issues} == {"Beispiel source.extra"}
    finally:
        await runtime.stop()
        await store.close()


async def test_a_save_whose_process_ended_early_can_run_again_under_its_number(database):
    store = PostgresStore(database, MIGRATIONS, tls=False)
    await store.open()
    try:
        journal = WorkJournal(store._writer())
        route, owner = "registry/batch/save", "ingress:admin"
        metadata = {"method": "POST", "path": route, "long": True}

        async def body():
            yield b"{}"

        async def admit(key):
            return await journal.admit(key, owner, route, metadata, body())

        async def fails(key, **outcome):
            await admit(key)
            assert (await journal.claim(short_only=False))["id"] == key
            await journal.complete(key, "failed", **outcome)

        broken, refused, crashed = uuid4(), uuid4(), uuid4()
        await fails(broken, error="work_worker_failed", failure_reason="exit_1")
        await fails(crashed, error="internal_error", result_status=500)
        await fails(refused, error="active_revision_conflict", result_status=409)

        for key in (broken, crashed):
            again = await admit(key)
            assert (again["phase"], again["error"], again["status"]) == ("waiting", None, None)
            assert "failure_reason" not in again
            assert [part async for part in journal.artifact(key, "request")] == [b"{}"]
            assert (await journal.claim(short_only=False))["id"] == key
            await journal.complete(key, "finished", result_status=200)
        # An answer that was really given stays the answer, and nothing runs twice.
        assert (await admit(refused))["status"] == 409
        assert (await admit(broken))["phase"] == "finished"
        assert await journal.claim(short_only=False) is None
    finally:
        await store.close()
