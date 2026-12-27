"""The target query of one lamp across partial saves, on a real database (#330)."""

import json
from pathlib import Path
from uuid import uuid4

import pytest

from core_contracts.freshness_templates import upgrade_document

from .test_postgres import database as database
from .test_registry_objects_postgres import started

pytestmark = pytest.mark.postgres
EXAMPLES = Path(__file__).parents[1] / "examples"
ACTIVE = "/api/v1/registry/active"


def lamps(config):
    definitions = json.loads((EXAMPLES / "lighting-templates-v1.json").read_bytes())
    light = next(row for row in definitions if row["type_id"] == "resource.light")
    source = config["sources"][0]
    binding = config["bindings"][0]
    config["config_schema_version"] = 3
    config["fingerprint_version"] = 3
    config["definitions"] = [light]
    for name in ("one", "two"):
        config["sources"].append(
            {
                **source,
                "source_id": "source." + name,
                "physical_source_key": "physical." + name,
                "value_schema": light["inputs"][0]["schema"],
            }
        )
        config["bindings"].append(
            {
                **binding,
                "binding_id": "binding." + name,
                "source_id": "source." + name,
                "adapter": {"kind": "ha_state", "ha_entity_id": "light.synthetic_" + name},
            }
        )
        config["contracts"].append(
            {
                "contract_id": "fixture." + name,
                "display_name": "Test lamp " + name,
                "type_id": "resource.light",
                "type_version": 1,
                "enabled": True,
                "parameters": {},
                "inputs": [{"name": "power", "ref": "source." + name}],
            }
        )
    return upgrade_document(config)


def published(runtime, key):
    return runtime.snapshot()["contracts"][key]["fields"]["binding_revision"]["value"]


async def target(client, admin, key, revision):
    return await client.get(
        ACTIVE, params={"resource": key, "binding_revision": revision}, headers=admin
    )


async def saved(client, admin, key, change, kind="contract"):
    path = f"/api/v1/registry/objects/{kind}/{key}"
    row = await (await client.get(path, headers=admin)).json()
    body = {"row_version": row["row_version"], "payload": change(row["payload"]), "delete": False}
    response = await client.post(path + "/preview", json=body, headers=admin)
    assert response.status == 200, await response.text()
    command = {"preview_id": (await response.json())["preview_id"], "request_id": str(uuid4())}
    response = await client.post(path + "/save", json=command, headers=admin)
    assert response.status == 200, await response.text()


async def test_partial_save_keeps_the_target_of_untouched_lamps(
    database, config, aiohttp_client, tmp_path
):
    store, runtime, api, client, admin = await started(
        database, lamps(config), aiohttp_client, tmp_path
    )
    try:
        before = {key: published(runtime, key) for key in ("fixture.one", "fixture.two")}
        start = runtime.state.active_revision
        # Only lamp two changes its wiring; lamp one is not evaluated again.
        await saved(
            client,
            admin,
            "fixture.two",
            lambda payload: {**payload, "inputs": [{"name": "power", "ref": "source.one"}]},
        )
        assert runtime.state.active_revision > start
        assert published(runtime, "fixture.one") == before["fixture.one"]
        assert published(runtime, "fixture.two") != before["fixture.two"]

        response = await target(client, admin, "fixture.one", before["fixture.one"])
        assert response.status == 200, "an untouched lamp stays resolvable"
        assert await response.json() == {
            "resource": "fixture.one",
            "display_name": "Test lamp one",
            "binding_revision": before["fixture.one"],
            "entity_id": "light.synthetic_one",
        }
        # The changed lamp refuses the old revision and answers for the new one.
        assert (await target(client, admin, "fixture.two", before["fixture.two"])).status == 409
        response = await target(client, admin, "fixture.two", published(runtime, "fixture.two"))
        assert (await response.json())["entity_id"] == "light.synthetic_one"
        # A revision this lamp never published stays refused.
        assert (await target(client, admin, "fixture.one", str(uuid4()))).status == 409
        # The current revision keeps working as it did in 1.3.0.
        active = str(runtime.state.active_revision)
        assert (await target(client, admin, "fixture.one", active)).status == 200
        assert (
            await client.get(ACTIVE, params={"resource": "fixture.one"}, headers=admin)
        ).status == 409

        # A new physical target behind the same lamp ends its old revision too.
        old = published(runtime, "fixture.one")
        await saved(
            client,
            admin,
            "binding.one",
            lambda payload: {
                **payload,
                "adapter": {"kind": "ha_state", "ha_entity_id": "light.synthetic_other"},
            },
            kind="binding",
        )
        # Lamp two reads source.one by now, so both lamps moved.
        assert published(runtime, "fixture.one") != old
        assert (await target(client, admin, "fixture.one", old)).status == 409
        response = await target(client, admin, "fixture.one", published(runtime, "fixture.one"))
        replacement = await response.json()
        assert replacement["entity_id"] == "light.synthetic_other"
        assert replacement["resource"] == "fixture.one"
        assert replacement["display_name"] == "Test lamp one"
    finally:
        await client.close()
        await runtime.stop()
        await store.close()
