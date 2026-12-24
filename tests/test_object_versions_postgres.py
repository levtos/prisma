"""Older versions are found by key, with the answers the whole documents gave (#318)."""

import copy
import json

import pytest

from core_contracts import object_versions
from core_contracts.model import canonical
from core_contracts.object_versions import collect_versions, versions_complete
from core_contracts.persistence import PostgresStore

from .test_object_storage_postgres import b37_schema as b37_schema
from .test_postgres import MIGRATIONS
from .test_postgres import database as database
from .test_registry_sources_postgres import opened, preview, save, started, wide

pytestmark = pytest.mark.postgres


def documents(config):
    """Three whole configurations: every kind changes once, one source is gone at the end."""
    profile = {"id": "synthetic.profile", "version": 1, "limit": 1}
    template = {"type_id": "synthetic.type", "type_version": 1, "text": "alt"}
    catalog = {"catalog_id": "synthetic.map", "version": 1, "kind": "map", "entries": {"a": None}}
    source = {**config["sources"][0], "sensor_profile": profile}
    first = {
        **config,
        "sources": [source, {**copy.deepcopy(source), "source_id": "source.gone"}],
        "definitions": [template],
        "catalogs": [catalog],
    }
    second = copy.deepcopy(first)
    second["sources"][0]["display_name"] = "Neu"
    second["sources"][0]["sensor_profile"]["limit"] = 2
    second["definitions"][0]["text"] = "neu"
    second["catalogs"][0]["entries"] = {"a": None, "b": None}
    # A document from before these collections existed.
    third = {**copy.deepcopy(second), "sources": second["sources"][:1]}
    del third["definitions"], third["catalogs"]
    return [first, second, third]


async def answers(store):
    return {
        "source": await store.source_history("source.a"),
        "gone": await store.source_history("source.gone", include_revision=True),
        "unknown": await store.source_history("source.unknown"),
        "profile": await store.sensor_profile("synthetic.profile", 1),
        "no_profile": await store.sensor_profile("synthetic.profile", 2),
        "definition": await store.definition("synthetic.type", 1),
        "no_definition": await store.definition("synthetic.type", 2),
        "catalog": await store.catalog("synthetic.map", 1),
        "no_catalog": await store.catalog("synthetic.other", 1),
    }


async def test_versions_answer_like_the_whole_documents(database, b37_schema, config, monkeypatch):
    old = PostgresStore(database, b37_schema, tls=False)
    await old.open()
    stock = documents(config)
    await old.writer.executemany(
        "INSERT INTO registry_revision (key,payload) VALUES ($1,$2)",
        [
            (str(number), canonical({"revision": number, "config": document}))
            for number, document in enumerate(stock, 9)
        ],
    )
    expected = await answers(old)
    await old.close()
    assert [row.get("display_name") for row in expected["source"]] == [
        stock[0]["sources"][0].get("display_name"),
        "Neu",
    ]
    assert expected["gone"] and expected["unknown"] == [] and expected["no_catalog"] is None
    assert expected["definition"]["text"] == "neu" and expected["profile"]["limit"] == 2

    monkeypatch.setattr(object_versions, "SMALL_BYTES", -1)
    store = PostgresStore(database, MIGRATIONS, tls=False, object_storage=True)
    await store.open()
    try:
        assert await versions_complete(store.writer) is False
        assert await answers(store) == expected

        class Interrupted(Exception):
            pass

        async def interrupt():
            assert await answers(store) == expected  # half collected
            raise Interrupted

        for _ in stock:
            with pytest.raises(Interrupted):
                await collect_versions(store.writer, interrupt)
        await collect_versions(store.writer, interrupt)
        assert await versions_complete(store.writer) is True
        # From here on the old documents are no longer read, and still there.
        monkeypatch.setattr(store, "_versions_ready", False)
        assert await answers(store) == expected
        assert await store.writer.fetchval("SELECT count(*) FROM registry_revision") == 3
        kept = {
            row["kind"]: row["n"]
            for row in await store.writer.fetch(
                "SELECT kind,count(*) AS n FROM cc_object_version GROUP BY kind"
            )
        }
        assert kept == {"source": 3, "sensor_profile": 2, "definition": 2, "catalog": 2}
    finally:
        await store.close()


async def test_a_removed_source_keeps_its_type_on_row_storage(
    database, config, aiohttp_client, tmp_path
):
    store, runtime, client, admin = await started(
        database, wide(config, 2), aiohttp_client, tmp_path
    )
    try:
        payload = (await opened(client, admin, "source", "source.s000"))["payload"]
        extra = {**payload, "source_id": "source.extra", "physical_source_key": "physical.extra"}

        async def stored(document, **options):
            answer = await preview(client, admin, "source", "source.extra", document, **options)
            assert answer.status == 200, await answer.text()
            done = await save(client, admin, "source", "source.extra", await answer.json())
            assert done.status == 200

        await stored(extra)
        version = (await opened(client, admin, "source", "source.extra"))["row_version"]
        await stored(None, row_version=version, delete=True)
        # The journal ends after its retention; what a source once was does not.
        await store.writer.execute("DELETE FROM cc_object_change")
        assert [row["source_id"] for row in await store.source_history("source.extra")] == [
            "source.extra"
        ]
        changed = {
            **extra,
            "source_type": "numeric",
            "value_schema": {
                "type": "number",
                "unit": "W",
                "required": True,
                "physical_state": False,
            },
        }
        refused = await preview(client, admin, "source", "source.extra", changed)
        assert refused.status == 400, await refused.text()
        assert "immutable_source_type" in json.dumps(await refused.json())
        await stored(extra)
        assert len(await store.source_history("source.extra")) == 1
    finally:
        await runtime.stop()
        await store.close()
