"""A title with a date was seen at least once (#365, point 9)."""

import logging

import pytest

from .test_catalog_rows_postgres import ident, sight, stocked
from .test_postgres import database as database

pytestmark = pytest.mark.postgres


async def test_dated_titles_without_a_sighting_are_raised_once(
    database, config, aiohttp_client, tmp_path, caplog
):
    from core_contracts.extensions.catalog.catalog_cleanup import raise_dated_counts

    store, runtime, api, client, admin, key = await stocked(
        database, config, aiohttp_client, tmp_path, count=0
    )

    def counts():
        return {
            row["key"]: row["seen_count"]
            for row in runtime.state.tables["catalog_sighting"].values()
        }

    try:
        await sight(runtime, key, "Reset", seen_count=0)
        await sight(runtime, key, "Seen", seen_count=4)
        await sight(runtime, key, "Main", seen_count=0, hierarchy_master=True)
        with caplog.at_level(logging.INFO):
            await raise_dated_counts(runtime)
            await raise_dated_counts(runtime)
        assert counts() == {"Reset": 1, "Seen": 4, "Main": 0}
        logged = [row for row in caplog.records if row.msg == "catalog_seen_counts_raised"]
        assert [row.rows for row in logged] == [1]
        row = await store.writer.fetchval(
            "SELECT payload->>'seen_count' FROM catalog_sighting WHERE payload->>'identity'=$1",
            ident("Reset"),
        )
        assert row == "1"
    finally:
        await runtime.stop()
        await store.close()
