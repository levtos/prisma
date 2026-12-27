"""Invented media for the PostgreSQL Workbench walk."""

import json
from datetime import timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any

from core_contracts.extensions.catalog.managed_catalog import definition, head_key, identity

if TYPE_CHECKING:
    from workbench_household import LivedClock

    from core_contracts.adapters.ha import BridgeAdapter
    from core_contracts.runtime import Runtime

ROOT = Path(__file__).resolve().parents[1]
CATALOG = "media.appletv_titles"
APPLET = "appletv"
WIDTHS = (360, 1280, 1920)
TOTAL = 5000
SERIES = "Über den Wolkenrand"
FILM = "Das Kupferufer"
SONGS = ("Fenster aus Goldstaub", "Fenster aus Goldstaub (Remix)",
         "Fenster aus Goldstaub (Live)", "Fenster aus Goldstaub (Nachtmix)")  # fmt: skip


def add_catalog(package: dict[str, Any]) -> None:
    shipped = json.loads(
        (ROOT / "examples/apple-tv-templates-b22.json").read_text(encoding="utf-8")
    )
    catalog = shipped["catalog"]
    catalog["class_assignments"] = [
        {"class_key": "volume_offset"},
        {"class_key": "light_look"},
        {"class_key": "content"},
    ]
    package.setdefault("catalogs", []).append(catalog)
    package.setdefault("catalog_classes", []).extend(
        [
            {
                "class_key": "volume_offset",
                "display_name": "Lautstärke",
                "kind": "integer",
                "default": 0,
                "minimum": -30,
                "maximum": 30,
                "unit": "Punkte",
            },
            {
                "class_key": "light_look",
                "display_name": "Lichtwahl",
                "kind": "enum",
                "default": "standard",
                "values": {
                    "standard": {"display_name": "Standard", "description": "Gewöhnliches Licht"},
                    "soft": {"display_name": "Sanft", "description": "Gedämpftes Licht"},
                },
            },
            {
                "class_key": "content",
                "display_name": "Inhalt",
                "kind": "enum",
                "default": "normal",
                "values": catalog["classification_schema"]["legend"],
            },
        ]
    )
    base = shipped["definitions"][0]
    numeric = {"type": "number", "required": True, "physical_state": False, "unit": "Punkte"}
    lookup = base["outputs"]["value"]["cases"][-1]["then"]
    lookup.update(class_key="volume_offset", schema=numeric)
    base.update(
        type_id="media.walk_volume",
        display_name="Lautstärke Filmfunke",
        inputs=[base["inputs"][0]],
        outputs={"value": lookup},
        schema={"fields": {"value": numeric}, "available_projection": ["value"]},
    )
    package["definitions"].append(base)
    for width in WIDTHS:
        ref = f"walk_film_{width}"
        source_id = f"source.{ref}"
        package["sources"].append(
            {
                "source_id": source_id,
                "display_name": f"Filmfunke {width}",
                "source_type": "text",
                "source_origin": "local",
                "dependency_id": "dep.house",
                "physical_source_key": f"physical.{ref}",
                "freshness": {"mode": "event_stateful", "future_tolerance_s": 1},
                "value_schema": {"type": "text", "required": True, "physical_state": False},
            }
        )
        package["bindings"].append(
            {
                "binding_id": f"binding.{ref}",
                "source_id": source_id,
                "adapter": {
                    "kind": "ha_attribute",
                    "ha_entity_id": f"media_player.{ref}",
                    "ha_attribute": "media_title",
                    "catalog_profile": "apple_tv_title",
                    "title_catalog": {"stability_s": 1},
                },
                "transform": {"kind": "type_cast", "target": "text"},
            }
        )
        package["contracts"].append(
            {
                "contract_id": f"media.walk_volume_{width}",
                "display_name": f"Lautstärke Filmfunke {width}",
                "type_id": base["type_id"],
                "type_version": 1,
                "enabled": True,
                "inputs": [{"name": "title", "ref": source_id}],
                "parameters": {},
            }
        )


async def resolver_title(
    runtime: Runtime,
    clock: LivedClock,
    bridge: BridgeAdapter,
    width: int,
    title: str,
    **attributes: Any,
) -> None:
    """Feed the fields supplied by the Title Resolver through the live adapter and rule."""
    assert runtime.config
    now = clock.now_utc().isoformat()
    value = {
        "state": "playing",
        "attributes": {
            "app_id": f"example.film.{width}",
            "app_name": f"Filmfunke {width}",
            "media_title": title,
            **attributes,
        },
        "last_changed": now,
        "last_updated": now,
        "last_reported": now,
    }
    await bridge.event(
        {
            "kind": "changed",
            "time_fired": now,
            "entity_id": f"media_player.walk_film_{width}",
            "new_state": value,
        },
        runtime.config,
    )
    await runtime.queue.join()
    clock.behind -= timedelta(seconds=12)
    await runtime.submit("catalog_tick")


async def seed_media(runtime: Runtime, clock: LivedClock, bridge: BridgeAdapter) -> None:
    bridge.sequence = max(bridge.sequence, runtime.state.generation)
    for width in WIDTHS:
        await resolver_title(runtime, clock, bridge, width, FILM, media_kind="movie", tmdb_id=81)
        for name, season, episode in (
            ("Wind überm Steg", 1, 2),
            ("Unter den Inseln", 2, 1),
            ("An der Mole", 1, 10),
        ):
            await resolver_title(
                runtime,
                clock,
                bridge,
                width,
                name,
                media_kind="tvshow",
                tmdb_id=82,
                media_series_title=SERIES,
                media_content_type="episode",
                media_season=season,
                media_episode=episode,
            )
    state = runtime.state.catalog_clone()
    sightings = state.tables["catalog_sighting"]
    key = head_key(definition(runtime.config, CATALOG, 1))
    imported = [row for row in sightings.values() if row["catalog"] == key]
    if len(imported) != len(WIDTHS) * 5:
        raise RuntimeError(
            f"Expected three source series and their episodes and films, got {len(imported)} titles"
        )
    stamp = clock.now_utc().isoformat()

    def add(title: str, raw: str, app_id: str, app: str, kind: str, artist: str = "") -> None:
        ident = identity(APPLET, "video", "title", raw)
        sightings[f"{key}:{ident}"] = {
            "catalog": key,
            "identity": ident,
            "key": raw,
            "scope": APPLET,
            "media_type": "video",
            "signal_type": "title",
            "source": "synthetic-walk",
            "display_name": title,
            "display_metadata": {"title": title, **({"artist": artist} if artist else {})},
            "catalog_metadata": {"app_id": app_id, "app_name": app, "media_kind": kind},
            "first_seen": stamp,
            "last_seen": stamp,
            "seen_count": 1,
        }

    for width in WIDTHS:
        for index, name in enumerate(SONGS):
            add(
                name,
                f"synth-song-{width}-{index}",
                f"example.music.{width}",
                f"Tonfunke {width}",
                "music",
                "Takt aus Papier",
            )
    for index in range(TOTAL - len(imported) - len(WIDTHS) * len(SONGS)):
        add(
            f"Archivstück {index + 1:04}",
            f"synth-archive-{index}",
            "example.archive",
            "Archivfunke",
            "movie",
        )
    await runtime._commit(state)
    assert (
        sum(row["catalog"] == key for row in runtime.state.tables["catalog_sighting"].values())
        == TOTAL
    )
