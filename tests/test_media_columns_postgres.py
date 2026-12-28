"""Every column of the media library can be changed (#365, points 4, 5 and 8)."""

import pytest

from core_contracts.extensions.catalog.catalog_playback import over_airplay

from .test_catalog_rows_postgres import CATALOG, change, ident, preview, save, sight, stocked
from .test_postgres import database as database

URL = "/api/v1/catalogs/care"
PAGE = {**CATALOG, "grouped": "false", "signal_type": "title", "library": "true", "limit": "100"}


@pytest.mark.parametrize(
    "frame,expected",
    [
        (None, False),
        ({"app_id": "music_assistant"}, False),
        ({"app_id": "music_assistant", "source_name": "AirPlay Receiver"}, True),
        ({"app_id": "airplay_receiver--synthetic"}, True),
    ],
)
def test_the_airplay_receiver_is_recognised(frame, expected):
    assert over_airplay(frame) is expected


@pytest.mark.postgres
async def test_app_season_and_episode_are_shown_and_changeable(
    database, config, aiohttp_client, tmp_path
):
    store, runtime, api, client, admin, key = await stocked(
        database, config, aiohttp_client, tmp_path, count=0
    )

    async def write(rows):
        response = await preview(client, admin, rows)
        assert response.status == 200, await response.text()
        plan = await response.json()
        done = await save(client, admin, plan)
        assert done.status == 200, await done.text()
        return plan

    async def listed(**params):
        response = await client.get(URL, params={**PAGE, **params}, headers=admin)
        assert response.status == 200, await response.text()
        return await response.json()

    async def both(name):
        """The list and the single view have to say the same."""
        page = await listed()
        row = next(item for item in page["items"] if item["identity"] == ident(name))
        response = await client.get(
            "/api/v1/catalogs/entry", params={**CATALOG, "identity": ident(name)}, headers=admin
        )
        entry = (await response.json())["entry"]
        for field in ("shown_app_id", "shown_app_name"):
            assert row.get(field) == entry.get(field), field
        for field in ("app_id", "app_name", "media_season", "media_episode"):
            listed_value = (row.get("catalog_metadata") or {}).get(field)
            assert listed_value == (entry.get("catalog_metadata") or {}).get(field), field
        return row

    plain = change("Plain", classification=None)
    part = change(
        "Part",
        classification=None,
        catalog_metadata={"app_id": "synthetic.film", "app_name": "Filmfunke", "media_season": 1},
    )
    try:
        await write([plain, part])
        # Music without a reported app is music of Music Assistant, or of its AirPlay receiver.
        assert (await both("Plain"))["shown_app_name"] == "Music Assistant"
        await sight(runtime, key, "Plain", played_via="airplay")
        assert (await both("Plain"))["shown_app_name"] == "AirPlay"
        assert (await listed(app="airplay"))["total"] == 1

        chosen = {"app_id": "manual:tonfunke", "app_name": "Tonfunke"}
        plan = await write(
            [
                {**plain, "app_override": chosen},
                {**part, "season_override": 2, "episode_override": 7},
            ]
        )
        assert plan["title_diffs"][ident("Plain")]["before"]["app"] == "AirPlay"
        assert plan["title_diffs"][ident("Plain")]["after"]["app"] == "Tonfunke"
        assert plan["title_diffs"][ident("Part")]["after"]["episode"] == 7
        page = await listed(app="manual:tonfunke")
        assert [row["key"] for row in page["items"]] == ["Plain"]
        assert page["app_labels"]["manual:tonfunke"] == "Tonfunke"

        # A later report does not undo what a person corrected.
        await sight(
            runtime,
            key,
            "Part",
            catalog_metadata={"app_id": "synthetic.film", "app_name": "", "media_season": 1},
        )
        metadata = (await both("Part"))["catalog_metadata"]
        assert (metadata["media_season"], metadata["media_episode"]) == (2, 7)

        # A save that says nothing about them keeps them; naming null takes them back.
        await write([{**plain, "note": "Synthetic"}])
        assert (await both("Plain"))["shown_app_name"] == "Tonfunke"
        await write([{**plain, "app_override": None}, {**part, "season_override": None}])
        assert (await both("Plain"))["shown_app_name"] == "AirPlay"
        assert (await both("Part"))["catalog_metadata"]["media_season"] == 1
    finally:
        await runtime.stop()
        await store.close()
