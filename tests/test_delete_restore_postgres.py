"""Deleting, restoring and texts that are no titles (#365, points 17, 19 and 20)."""

import pytest

from core_contracts.extensions.catalog.catalog_playback import recordable
from core_contracts.model import canonical
from core_contracts.rules.catalog_models import EntryChange

from .test_catalog_rows_postgres import CATALOG, ident, save, sight, stocked
from .test_media_columns_postgres import PAGE, URL
from .test_postgres import database as database


@pytest.mark.parametrize(
    "media,raw,kept",
    [
        ("music", canonical(["Synthetic Artist", "Synthetic Song"]), True),
        ("music", "Synthetic Artist - Synthetic Song", True),
        ("music", "Synthetic traffic notice", False),
        ("music", canonical(["", "Synthetic news"]), False),
        ("radio", "Synthetic news", False),
        ("music", canonical(["*** Synthetic", "traffic notice"]), False),
        ("music", canonical(["Synthetic news - traffic"]), False),
        ("video", "*** Synthetic notice", False),
        ("video", "Kein Stream aktiv", False),
        ("video", "AirPlay Receiver", False),
        ("video", "Synthetic Film", True),
    ],
)
def test_only_titles_are_recorded(media, raw, kept):
    assert recordable(media, "title", raw) is kept


def saved(entry):
    """The fields a client sends back, without the deletion marks."""
    fields = EntryChange.model_fields.keys() - {"deleted", "tombstone"}
    return {name: value for name, value in entry.items() if name in fields}


@pytest.mark.postgres
async def test_a_deleted_title_stays_away_and_can_be_brought_back(
    database, config, aiohttp_client, tmp_path
):
    store, runtime, api, client, admin, key = await stocked(
        database, config, aiohttp_client, tmp_path, count=0
    )

    async def post(path, body):
        answer = await client.post(f"/api/v1/catalogs/{path}", headers=admin, json=body)
        assert answer.status == 200, await answer.text()
        return await answer.json()

    async def listed():
        page = await client.get(URL, headers=admin, params={**PAGE, "limit": "100"})
        return {row["identity"] for row in (await page.json())["items"]}

    async def tidy(view):
        return await post("rows/tidy", {**CATALOG, "view": view})

    async def change(*names, deleted):
        rows = await post("rows/read", {**CATALOG, "identities": [ident(n) for n in names]})
        changes = [
            {
                **saved(item["entry"]),
                "tombstone": deleted,
                "deleted": deleted,
            }
            for item in rows["items"]
        ]
        plan = await post("rows/preview", {**CATALOG, "reason": "Mediathek", "changes": changes})
        assert (await save(client, admin, plan)).status == 200
        return plan

    try:
        await sight(runtime, key, "Series")
        await sight(runtime, key, "Part", master_key="Series", master_identity=ident("Series"))
        await sight(runtime, key, "Other")
        await sight(runtime, key, "Synthetic traffic notice", media_type="music")
        everything = await listed()
        assert {ident("Series"), ident("Part"), ident("Other")} <= everything

        # Deleting the main title takes its part with it, and the preview names both.
        plan = await change("Series", deleted=True)
        assert {ident("Series"), ident("Part")} <= plan["title_diffs"].keys()
        assert plan["title_diffs"][ident("Part")]["after"]["deleted"] is True
        assert await listed() == everything - {ident("Series"), ident("Part")}
        assert (await tidy("deleted"))["total"] == 2

        # Reported again: it stays away.
        await sight(runtime, key, "Part", after_removal=True)
        assert ident("Part") not in await listed()

        # Bringing the part back brings the main title with it.
        rows = await post("rows/read", {**CATALOG, "identities": [ident("Part")]})
        entry = saved(rows["items"][0]["entry"])
        plan = await post(
            "rows/preview",
            {**CATALOG, "reason": "Mediathek", "changes": [{**entry, "tombstone": False}]},
        )
        assert (await save(client, admin, plan)).status == 200
        assert {ident("Series"), ident("Part")} <= await listed()
        assert (await tidy("deleted"))["total"] == 0
    finally:
        await runtime.stop()
        await store.close()
