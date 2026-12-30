"""Own filters belong to the household (#346): one list, the same on every device."""

from __future__ import annotations

import pytest

from .conftest import activate
from .test_workbench_api import api_client

PATH = "/api/v1/household/lists/contract_filters"


def saved(key: str, name: str, **fields: str) -> dict[str, object]:
    return {"id": key, "name": name, "filter": fields or {"category": "sleep_wake"}}


async def test_own_filters_are_named_renamed_moved_and_deleted(
    runtime, config, aiohttp_client, tmp_path
):
    await activate(runtime, config)
    api, client, admin = await api_client(runtime, aiohttp_client, tmp_path)
    consumer = {"Authorization": "Bearer " + api.tokens.values["consumer"]}
    before = runtime.snapshot()

    async def put(version: int, *items: object):
        response = await client.put(
            PATH, headers=admin, json={"expected_version": version, "items": list(items)}
        )
        return response.status, await response.json()

    assert (await client.get(PATH, headers=consumer)).status == 403
    refused = await client.put(PATH, headers=consumer, json={"expected_version": 0, "items": []})
    assert refused.status == 403
    empty = await (await client.get(PATH, headers=admin)).json()
    assert empty == {"kind": "contract_filters", "version": 0, "items": []}

    first, second = saved("a", " Nachts "), saved("b", "Bad", room="ha:bath", q="licht")
    assert (await put(0, first, second))[0] == 200
    # The other device saw the empty list: it must not lose what this one wrote.
    status, answer = await put(0, saved("c", "Flur"))
    assert status == 409 and answer["error"] == "household_list_conflict"
    status, answer = await put(1, second, {**first, "name": "Nacht"})
    assert status == 200 and [row["name"] for row in answer["items"]] == ["Bad", "Nacht"]
    assert (await put(2, second))[0] == 200
    listed = await (await client.get(PATH, headers=admin)).json()
    assert listed["version"] == 3 and listed["items"] == [second]

    restored = await runtime.store.load()
    assert restored.tables["household_list"]["contract_filters"]["items"] == [second]
    assert runtime.snapshot() == before
    assert "household_list_saved" in str(await runtime.store.rows("diagnostic_event"))


@pytest.mark.parametrize(
    "items",
    [
        [saved("a", "Nachts"), saved("a", "Bad")],
        [saved("a", "Nachts"), saved("b", "nachts")],
        [saved("a", "  ")],
        [saved("a", "x" * 41)],
        [{"id": "a", "name": "Nachts", "filter": {}}],
        [{"id": "a", "name": "Nachts", "filter": {"other": "x"}}],
        [saved(str(index), str(index)) for index in range(31)],
    ],
)
async def test_a_list_that_cannot_be_shown_is_refused(
    runtime, config, aiohttp_client, tmp_path, items
):
    await activate(runtime, config)
    _, client, admin = await api_client(runtime, aiohttp_client, tmp_path)
    response = await client.put(PATH, headers=admin, json={"expected_version": 0, "items": items})
    assert 400 <= response.status < 500
    assert runtime.state.tables["household_list"] == {}
    unknown = await client.get("/api/v1/household/lists/other", headers=admin)
    assert 400 <= unknown.status < 500


SHADES = dict.fromkeys(
    ("background", "surface", "text", "accent", "good", "warn", "bad"), "#4f46e5"
)


async def test_tool_folders_keep_links_separate_from_files(
    runtime, config, aiohttp_client, tmp_path
):
    await activate(runtime, config)
    _, client, admin = await api_client(runtime, aiohttp_client, tmp_path)
    path = "/api/v1/household/lists/tool_folders"
    previous = runtime.snapshot()
    versions = dict(runtime.state.tables["extension_version"])
    folder = {"id": "test-folder", "name": "Küstenwetter", "files": ["tool:plain_day", "day_phase"]}

    async def put(version, items):
        return await client.put(
            path, headers=admin, json={"expected_version": version, "items": items}
        )

    assert (await put(0, [folder])).status == 200
    assert (await put(0, [])).status == 409
    assert (await put(1, [{**folder, "files": ["tool:plain_day", "tool:plain_day"]}])).status == 400
    assert (await put(1, [{**folder, "files": ["tool:plain_day@1"]}])).status == 400
    restored = await runtime.store.load()
    assert restored.tables["household_list"]["tool_folders"]["items"] == [folder]
    assert dict(restored.tables["extension_version"]) == versions
    assert runtime.snapshot() == previous


def world(key: str, name: str, **shades: str) -> dict[str, object]:
    return {"id": key, "name": name, "light": {**SHADES, **shades}, "dark": SHADES}


async def test_own_colour_worlds_stand_beside_the_filters(
    runtime, config, aiohttp_client, tmp_path
):
    await activate(runtime, config)
    _, client, admin = await api_client(runtime, aiohttp_client, tmp_path)
    colours = "/api/v1/household/lists/colour_worlds"

    async def put(version: int, *items: object) -> int:
        body = {"expected_version": version, "items": list(items)}
        return (await client.put(colours, headers=admin, json=body)).status

    assert (
        await put(0, world("a", "Wald"), world("b", "Meer", accent="#0055AA", primary="#6366dd"))
        == 200
    )
    assert await put(0, world("a", "Wald")) == 409
    for wrong in (
        [world("a", "Wald", text="red")],
        [world("a", "Wald", text="#12345")],
        [world("a", "Wald", other="#123456")],
        [world("a", "Wald"), world("b", "WALD")],
        [saved("a", "Nachts")],
    ):
        assert await put(1, *wrong) == 400
    stored = runtime.state.tables["household_list"]
    assert list(stored) == ["colour_worlds"]
    first, second = stored["colour_worlds"]["items"]
    assert first["light"]["primary"] == first["light"]["accent"]
    assert second["light"]["primary"] == "#6366dd"
    assert [row["name"] for row in stored["colour_worlds"]["items"]] == ["Wald", "Meer"]
    refused = await client.put(
        PATH, headers=admin, json={"expected_version": 0, "items": [world("a", "Wald")]}
    )
    assert refused.status == 400


async def test_pins_keep_their_order_and_outlast_a_restart(
    runtime, config, aiohttp_client, tmp_path
):
    await activate(runtime, config)
    _, client, admin = await api_client(runtime, aiohttp_client, tmp_path)
    path = "/api/v1/household/lists/overview_pins"
    before = runtime.snapshot()

    async def put(version: int, *contracts: str):
        item = {"id": "all", "name": "all", "contracts": list(contracts)}
        response = await client.put(
            path, headers=admin, json={"expected_version": version, "items": [item]}
        )
        return response.status

    assert await put(0, "room.second", "room.first") == 200
    assert await put(1, "room.first", "room.second") == 200
    assert await put(2, "room.first", "room.first") == 400
    stored = (await runtime.store.load()).tables["household_list"]["overview_pins"]
    assert stored["items"][0]["contracts"] == ["room.first", "room.second"]
    assert runtime.snapshot() == before
