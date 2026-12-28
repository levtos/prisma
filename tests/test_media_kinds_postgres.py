"""New media kinds and what may sit under a main title (#365, points 2, 6, 10, 15, 16)."""

import pytest

from .test_catalog_rows_postgres import CATALOG, change, ident, preview, save, sight, stocked
from .test_postgres import database as database

pytestmark = pytest.mark.postgres
URL = "/api/v1/catalogs/care"
PAGE = {**CATALOG, "grouped": "false", "signal_type": "title", "library": "true", "limit": "100"}


def title(key, app="synthetic.film", kind=None, **extra):
    metadata = {"app_id": app, **extra.pop("metadata", {})}
    override = {"media_kind_override": kind} if kind else {}
    return change(key, classification=None, catalog_metadata=metadata, **override, **extra)


async def test_the_list_and_the_single_view_name_the_same_kind(
    database, config, aiohttp_client, tmp_path
):
    store, runtime, api, client, admin, key = await stocked(
        database, config, aiohttp_client, tmp_path, count=0
    )
    expected = {
        "Live": ("live_tv", title("Live", metadata={"live_tv": True})),
        "Tube": ("youtube_video", title("Tube", app="com.google.ios.youtube")),
        "Part": ("series", title("Part", metadata={"media_season": 0, "media_episode": 2})),
        "Show": ("series", title("Show", metadata={"media_series_title": "Synthetic show"})),
        # A kind that is already there stays; only what was unknown gains one.
        "Named": (
            "movie",
            title("Named", metadata={"live_tv": True, "media_kind": "movie"}),
        ),
        "Chosen": ("adult", title("Chosen", app="com.google.ios.youtube", kind="adult")),
        "Extra": ("bonus", title("Extra", kind="bonus")),
    }
    try:
        written = await preview(client, admin, [row for _, row in expected.values()])
        assert written.status == 200, await written.text()
        assert (await save(client, admin, await written.json())).status == 200
        page = await (await client.get(URL, params=PAGE, headers=admin)).json()
        listed = {row["identity"]: row["media_kind"] for row in page["items"]}
        for name, (kind, _) in expected.items():
            single = await client.get(
                "/api/v1/catalogs/entry",
                params={**CATALOG, "identity": ident(name)},
                headers=admin,
            )
            assert (listed[ident(name)], (await single.json())["media_kind"]) == (kind, kind), name
        live = await client.get(URL, params={**PAGE, "media_kind": "live_tv"}, headers=admin)
        assert [row["key"] for row in (await live.json())["items"]] == ["Live"]
    finally:
        await runtime.stop()
        await store.close()


async def test_a_clip_or_trailer_sits_under_its_song_or_film(
    database, config, aiohttp_client, tmp_path
):
    store, runtime, api, client, admin, key = await stocked(
        database, config, aiohttp_client, tmp_path, count=0
    )
    film = title("Film", kind="movie")
    trailer = title("Trailer", app="synthetic.video", kind="trailer")
    song = title("Song", app="synthetic.music", kind="music")
    clip = title("Clip", app="synthetic.video", kind="music_video")

    async def write(rows, expected=200):
        response = await preview(client, admin, rows)
        assert response.status == expected, await response.text()
        if expected == 200:
            done = await save(client, admin, await response.json())
            assert done.status == 200, await done.text()
        else:
            assert (await response.json())["error"] == "catalog_master_scope_mismatch"

    async def read(name):
        response = await client.get(
            "/api/v1/catalogs/entry", params={**CATALOG, "identity": ident(name)}, headers=admin
        )
        return await response.json()

    try:
        await write([film, trailer, song, clip])
        before = await read("Trailer")
        # A song is no part of a film, and a trailer is none of a song.
        await write([{**song, "master_key": "Film"}], 409)
        await write([{**trailer, "master_key": "Song"}], 409)
        await write([{**trailer, "master_key": "Film"}, {**clip, "master_key": "Song"}])
        assert (await read("Trailer"))["media_kind"] == "trailer"

        for name, count, master in (
            ("Film", 2, None),
            ("Trailer", 5, "Film"),
            ("Song", 1, None),
            ("Clip", 3, "Song"),
        ):
            extra = {"master_key": master} if master else {}
            await sight(runtime, key, name, seen_count=count, **extra)
        page = await (
            await client.get(URL, params={**PAGE, "grouped": "true"}, headers=admin)
        ).json()
        families = {row["key"]: row["family_seen_count"] for row in page["items"]}
        # The trailer is no sighting of the film, the music video is one of the song.
        assert (families["Film"], families["Song"]) == (2, 4)

        # Naming a kind leaves the effect as it was.
        await write([{**film, "media_kind_override": "adult"}])
        assert (await read("Trailer"))["effective_classification"] == before[
            "effective_classification"
        ]
    finally:
        await runtime.stop()
        await store.close()
