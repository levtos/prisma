"""Music from the iPhone on one HomePod, without counting it twice (#365, point 23)."""

import copy
from datetime import UTC, datetime
from uuid import uuid4

import pytest

from core_contracts.clock import FakeClock
from core_contracts.contract_types import type_registry
from core_contracts.evidence import Observation
from core_contracts.manual_source import ManualEvidence
from core_contracts.model import canonical, checksum
from core_contracts.persistence import MemoryStore
from core_contracts.registry import fingerprints
from core_contracts.runtime import Runtime

from .conftest import activate
from .test_beta_media import configuration, observe
from .test_catalog_playback import advance, counts

DIRECT = ("d_title", "d_artist", "via")
NAMES = {"d_title": "title", "d_artist": "artist", "via": "via_music_assistant"}


@pytest.fixture
async def runtime():
    """The types of the application, not only the test ones."""
    running = Runtime(
        MemoryStore(),
        FakeClock(datetime(2026, 1, 1, 12, tzinfo=UTC)),
        type_registry(include_test_types=True),
    )
    await running.start()
    yield running
    await running.stop()


def household(config):
    """The group of Music Assistant and one HomePod that is also watched by itself."""
    doc = configuration(config, "media.homepods_class")
    for name in DIRECT:
        like = "source.applicable" if name == "via" else "source.title"
        source = copy.deepcopy(next(s for s in doc["sources"] if s["source_id"] == like))
        source.update(source_id="source." + name, physical_source_key="synthetic." + name)
        doc["sources"].append(source)
        binding = copy.deepcopy(doc["bindings"][0])
        binding.update(binding_id="binding." + name, source_id="source." + name)
        doc["bindings"].append(binding)
    doc["contracts"].append(
        dict(
            contract_id="fixture.kitchen",
            type_id="media.homepod_direct",
            type_version=1,
            enabled=True,
            parameters={},
            inputs=[dict(name=NAMES[n], ref="source." + n) for n in DIRECT],
        )
    )
    return doc


async def player(runtime, title, artist="Synthetic Artist"):
    """What the HomePod itself reports: title and artist of one state, with its app."""
    frame = {
        "source": checksum("media_player.synthetic_kitchen"),
        "title": title,
        "artist": artist,
        "state": "playing",
        "position": None,
        "position_at": "",
        "duration": None,
        "app_id": "synthetic.sound",
        "app_name": "Klangbox",
        "event": checksum([title, artist, str(runtime.clock.now_utc())]),
    }
    for name, value in (("d_artist", artist), ("d_title", title)):
        runtime.clock.advance(0.01)
        now = runtime.clock.now_utc()
        await runtime.submit(
            "observation",
            Observation(
                source_id="source." + name,
                binding_id="binding." + name,
                adapter="manual",
                manual=ManualEvidence(
                    request_id=str(uuid4()),
                    source_fingerprint=fingerprints(runtime.config, runtime.types)[
                        "source." + name
                    ],
                    recorded_at=now,
                    valid_from=now,
                    actor={"kind": "synthetic"},
                ),
                value_raw=value,
                observation_kind="live_change",
                catalog_frame=frame,
                ha_time_fired=now,
                received_at=now,
                epoch_id=runtime.state.epoch_id,
                ingest_seq=runtime.state.generation + 1,
                reference_version=2,
                registry_revision=runtime.state.active_revision,
            ),
        )


def song(title):
    return canonical(["Synthetic Artist", title])


def row(runtime, title):
    rows = runtime.state.tables["catalog_sighting"].values()
    return next(item for item in rows if item["key"] == song(title))


async def group(runtime, title):
    await observe(runtime, "artist", "Synthetic Artist")
    await observe(runtime, "title", title)
    await advance(runtime, 12)


async def test_one_song_two_ways_is_one_playback(runtime, config):
    await activate(runtime, household(config))
    await observe(runtime, "applicable", True)
    await observe(runtime, "via", True)

    # Music Assistant plays: the HomePod reports the same title, which does not count.
    await group(runtime, "Harbour")
    await player(runtime, "Harbour")
    await advance(runtime, 3)
    assert counts(runtime) == {song("Harbour"): 1}
    assert not row(runtime, "Harbour").get("direct")

    # The same song moves to the iPhone: still one playback, now with the player's app.
    await observe(runtime, "via", False)
    await player(runtime, "Harbour")
    await advance(runtime, 3)
    assert counts(runtime) == {song("Harbour"): 1}
    assert row(runtime, "Harbour")["catalog_metadata"]["app_name"] == "Klangbox"

    # Two rooms, two songs.
    await player(runtime, "Lantern")
    await advance(runtime, 3)
    await group(runtime, "Meadow")
    assert counts(runtime) == {song("Harbour"): 1, song("Lantern"): 1, song("Meadow"): 1}

    # Much later the song is played again: that is a new playback.
    runtime.clock.advance(20 * 60)
    await player(runtime, "Harbour")
    await advance(runtime, 12)  # only the title changed: the split-report wait
    assert counts(runtime)[song("Harbour")] == 2


async def test_news_without_an_artist_and_an_unknown_path_record_nothing(runtime, config):
    await activate(runtime, household(config))
    await observe(runtime, "via", False)
    await player(runtime, "Synthetic notice", artist="")
    await advance(runtime, 3)
    assert counts(runtime) == {}
