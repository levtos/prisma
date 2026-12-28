"""The media library stays on its page while titles are saved (#365, points 14, 18 and 1)."""

import pytest

from .test_catalog_rows_postgres import CATALOG, change, ident, preview, save, stocked
from .test_postgres import database as database

pytestmark = pytest.mark.postgres
URL = "/api/v1/catalogs/care"
PAGE = {**CATALOG, "grouped": "true", "signal_type": "title", "library": "true", "sort": "title"}


async def test_a_page_survives_saving_and_shrinks_to_the_last_one(
    database, config, aiohttp_client, tmp_path
):
    store, runtime, api, client, admin, key = await stocked(
        database, config, aiohttp_client, tmp_path, count=60
    )

    async def page(expected=200, **params):
        response = await client.get(URL, params={**PAGE, "limit": "25", **params}, headers=admin)
        assert response.status == expected, await response.text()
        return await response.json()

    async def write(changes):
        response = await preview(client, admin, changes)
        assert response.status == 200, await response.text()
        done = await save(client, admin, await response.json())
        assert done.status == 200, await done.text()

    try:
        first = await page(view="open")
        total = first["total"]
        assert (first["offset"], first["previous_cursor"]) == (0, None)
        second = await page(view="open", after=first["next_cursor"])
        third = await page(view="open", after=second["next_cursor"])
        assert (third["offset"], third["next_cursor"]) == (50, None)
        assert (await page(view="open", after=third["previous_cursor"]))["offset"] == 25

        # Saving a title moves the configuration on; the open page stays usable.
        revision = runtime.state.active_revision
        edited = third["items"][0]["key"]
        await write([change(edited, classification="other")])
        assert runtime.state.active_revision > revision
        again = await page(view="open", after=second["next_cursor"])
        assert (again["offset"], again["total"]) == (50, total)
        assert [row["identity"] for row in again["items"]] == [
            row["identity"] for row in third["items"]
        ]

        # Titles leaving the filter pull the next ones forward, then the last page shows.
        await write(
            [
                change(row["key"], classification="other", reviewed_at="2026-01-01T12:00:00Z")
                for row in third["items"]
            ]
        )
        shrunk = await page(view="open", after=second["next_cursor"])
        assert (shrunk["total"], shrunk["offset"]) == (total - len(third["items"]), 25)
        assert len(shrunk["items"]) == 25 and shrunk["next_cursor"] is None

        # A cursor still belongs to its own filters.
        refused = await page(400, view="all", after=second["next_cursor"])
        assert refused["error"] == "catalog_page_invalid"

        large = await page(limit="250")
        assert len(large["items"]) == large["total"] and large["next_cursor"] is None
        assert (await page(400, limit="251"))["error"] == "catalog_page_invalid"
    finally:
        await runtime.stop()
        await store.close()


async def test_a_selection_is_read_in_one_request(database, config, aiohttp_client, tmp_path):
    store, runtime, api, client, admin, key = await stocked(
        database, config, aiohttp_client, tmp_path, count=4
    )
    try:
        identities = [ident("Synthetic 00001"), ident("Synthetic Variant")]
        response = await client.post(
            "/api/v1/catalogs/rows/read",
            json={**CATALOG, "identities": identities},
            headers=admin,
        )
        assert response.status == 200, await response.text()
        items = (await response.json())["items"]
        assert [item["identity"] for item in items] == identities
        assert [item["row_version"] for item in items] == [1, 1]
        assert items[0]["entry"]["key"] == "Synthetic 00001"
        single = await client.get(
            "/api/v1/catalogs/entry",
            params={**CATALOG, "identity": identities[1]},
            headers=admin,
        )
        assert items[1]["entry"] == (await single.json())["entry"]
        too_many = await client.post(
            "/api/v1/catalogs/rows/read",
            json={**CATALOG, "identities": identities * 251},
            headers=admin,
        )
        assert too_many.status == 400
    finally:
        await runtime.stop()
        await store.close()
