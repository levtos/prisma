"""Title and artist of one report count together (#344)."""

import aiohttp

from core_contracts.adapters.ha import BridgeAdapter

from .conftest import activate
from .test_beta_media import observe
from .test_catalog_playback import player_document, player_event


def songs(runtime):
    """Every published answer as the title and artist it was worked out from."""
    history = runtime.store.state.tables["source_observation_history"]
    result = []
    rows = runtime.store.state.tables["contract_state_history"].values()
    for row in sorted(rows, key=lambda item: item["publication_seq"]):
        values = {
            history[reference]["source_id"]: history[reference]["value_normalized"]
            for field in row["fields"].values()
            for reference in field["evidence"]
            if reference in history
        }
        pair = values.get("source.title"), values.get("source.artist")
        if all(pair) and (not result or result[-1] != pair):
            result.append(pair)
    return result


async def test_a_new_song_is_never_published_with_the_previous_artist(runtime, config):
    await activate(runtime, player_document(config))
    await observe(runtime, "applicable", True)
    expected = [(f"Synthetic Title {n}", f"Synthetic Artist {n}") for n in "ABC"]
    async with aiohttp.ClientSession() as session:
        adapter = BridgeAdapter(runtime, session, "ws://unused/websocket", "")
        for title, artist in expected:
            await player_event(runtime, adapter, artist, title)
            runtime.clock.advance(5)
    assert songs(runtime) == expected


async def test_a_new_title_of_the_same_artist_still_counts_at_once(runtime, config):
    await activate(runtime, player_document(config))
    await observe(runtime, "applicable", True)
    async with aiohttp.ClientSession() as session:
        adapter = BridgeAdapter(runtime, session, "ws://unused/websocket", "")
        for title in ("Synthetic Title A", "Synthetic Title B"):
            await player_event(runtime, adapter, "Synthetic Artist", title)
    current = runtime.state.tables["source_observation_current"]
    assert {row["source_id"]: row["value_normalized"] for row in current.values()}[
        "source.title"
    ] == "Synthetic Title B"
    assert songs(runtime)[-1] == ("Synthetic Title B", "Synthetic Artist")
