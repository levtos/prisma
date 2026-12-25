"""An invented household for the walk over all pages (#346): a hundred contracts, a week of life.

Real engine, real API, in memory. Rooms, names and values are made up. A clock that starts
a week ago lets the household live through its seven days before the first page opens.
"""

import json
import math
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import uuid4

from core_contracts import library
from core_contracts.blueprint_changes import HUMAN, execute
from core_contracts.clock import SystemClock
from core_contracts.evidence import Observation
from core_contracts.extension_tools import resolve
from core_contracts.rules.blueprint import parse_blueprint
from core_contracts.runtime import Runtime
from core_contracts.testing.authoring import activate_draft

type Data = dict[str, Any]
ROOT = Path(__file__).resolve().parents[1]
ROOMS = ("Wohnzimmer", "Küche", "Schlafzimmer", "Badezimmer", "Flur", "Arbeitszimmer",
         "Gästezimmer", "Keller", "Dachboden", "Wintergarten", "Werkstatt", "Waschküche")  # fmt: skip
SLUGS = ("living", "kitchen", "bedroom", "bath", "hall", "office", "guests", "cellar", "attic",
         "garden", "workshop", "laundry")  # fmt: skip
# What hangs in every room: type, unit, German name.
SENSORS = {
    "temperature": ("number", "°C", "Temperatur"),
    "humidity": ("number", "%", "Luftfeuchte"),
    "lux": ("number", "lx", "Helligkeit"),
    "window_a": ("bool", None, "Fenster links"),
    "window_b": ("bool", None, "Fenster rechts"),
    "lamp": ("bool", None, "Lampe"),
}
# Shipped rules for every room and the sensors they read.
RULES: dict[str, dict[str, str]] = {
    "room_comfort": {"temperature": "temperature", "humidity": "humidity"},
    "climate_dew_point": {"temperature": "temperature", "relative_humidity": "humidity"},
    "climate_absolute_humidity": {"temperature": "temperature", "relative_humidity": "humidity"},
    "brightness": {"lux": "lux"},
    "room_is_dark": {"primary": "lux", "lamp": "lamp"},
    "windows_closed": {"window_a": "window_a", "window_b": "window_b"},
    "majority_vote": {"first": "window_a", "second": "window_b", "third": "lamp"},
}
CATEGORIES = {"room_comfort": "climate", "climate_dew_point": "climate",
              "climate_absolute_humidity": "climate"}  # fmt: skip
WEEK = timedelta(days=7)
CHANGES = 11_000  # of one contract within the week, as measured in a real house (#338)


class LivedClock(SystemClock):
    """The real clock, moved back by ``behind`` until the household has caught up."""

    behind = WEEK

    def now_utc(self) -> datetime:
        return datetime.now(UTC) - self.behind  # noqa: TID251


def source(name: str, kind: str, unit: str | None, label: str) -> tuple[Data, Data]:
    schema: Data = {"type": kind, "required": True, "physical_state": False}
    if unit:
        schema["unit"] = unit
    return (
        {
            "source_id": f"source.{name}",
            "display_name": label,
            "source_type": {"number": "numeric", "bool": "boolean", "text": "text"}[kind],
            "source_origin": "local",
            "dependency_id": "dep.house",
            "physical_source_key": f"physical.{name}",
            "freshness": {"mode": "event_stateful", "future_tolerance_s": 1},
            "value_schema": schema,
        },
        {
            "binding_id": f"binding.{name}",
            "source_id": f"source.{name}",
            "adapter": {"kind": "ha_state", "ha_entity_id": f"sensor.example_{name}"},
            "transform": {"kind": "type_cast", "target": kind},
        },
    )


def registry() -> Data:
    """The sources of the house and the shipped presence rules of an invented person."""
    package = json.loads(
        (ROOT / "tests/fixtures/presence-package-v1.json").read_text(encoding="utf-8")
    )["config"]
    pairs = [
        source(f"{slug}_{key}", kind, unit, f"{room} · {label}")
        for slug, room in zip(SLUGS, ROOMS, strict=True)
        for key, (kind, unit, label) in SENSORS.items()
    ]
    package["sources"] += [row for row, _ in pairs]
    package["bindings"] += [row for _, row in pairs]
    package["dependencies"].append(
        {"dependency_id": "dep.house", "kind": "ha", "monitor": "internal"}
    )
    for row in package["sources"]:
        row["display_name"] = row.get("display_name") or f"Kontakt {row['source_id'][-6:]}"
    names = iter(("Balkontür", "Haustür", "Kellerfenster", "Garagentor", "Fenster unten",
                  "Alle Fenster", "Alle Öffnungen", "Verbindung zum Haus"))  # fmt: skip
    for row in package["contracts"]:
        row["display_name"] = row.get("display_name") or next(names)
    return package


class Household:
    def __init__(self, runtime: Runtime, clock: LivedClock) -> None:
        self.runtime, self.clock, self.seq = runtime, clock, 0

    async def report(self, name: str, value: Any) -> None:
        now, self.seq = self.clock.now_utc(), self.seq + 1
        await self.runtime.submit(
            "observation",
            Observation(
                source_id=f"source.{name}",
                binding_id=f"binding.{name}",
                adapter="ha_state",
                value_raw=value,
                observation_kind="live_change",
                ha_time_fired=now,
                received_at=now,
                epoch_id=self.runtime.state.epoch_id,
                ingest_seq=self.seq,
                registry_revision=self.runtime.state.active_revision,
                reference_version=2,
            ),
        )

    async def switch(self, body: Data) -> None:
        plan = await execute(self.runtime, "preview", body, HUMAN)
        done = {k: plan[k] for k in ("plan_id", "plan_digest")}
        await execute(self.runtime, "activate", {**done, "request_id": str(uuid4())}, HUMAN)

    async def contracts(self) -> None:
        sources = {parse_blueprint(s)["id"]: s for s in library.recipes()}
        for rule, inputs in RULES.items():
            bindings = [
                {
                    "contract_id": f"room.{slug}.{rule}",
                    "name": f"{room} · {parse_blueprint(sources[rule])['text']['name']}",
                    "inputs": {k: f"source.{slug}_{v}" for k, v in inputs.items()},
                }
                for slug, room in zip(SLUGS, ROOMS, strict=True)
            ]
            tools = resolve(self.runtime.state, sources[rule], {})
            await self.switch({"source": sources[rule], "tools": dict(tools), "bindings": bindings})

    async def own_rules(self) -> None:
        """A rule of your own with an older version still in use, and one tool you never used."""
        own = (ROOT / "src/core_contracts/library/start/blueprint.yaml").read_text(encoding="utf-8")
        first = own.replace("id: my_rule", "id: warm_room").replace("Neue Regel", "Zu warm")
        ref = {"measured": "source.kitchen_temperature"}
        for name, file in (("old", first), ("new", first.replace("version: 1", "version: 2", 1))):
            await self.switch(
                {
                    "source": file,
                    "bindings": [
                        {
                            "contract_id": f"own.warm.{name}",
                            "name": f"Küche zu warm ({'alt' if name == 'old' else 'neu'})",
                            "inputs": ref,
                            "settings": {"limit": 22 if name == "old" else 24},
                        }
                    ],
                }
            )
        for file in ("5-tools/shovel.yaml", "5-tools/pickaxe.yaml"):
            await self.switch({"source": (ROOT / "docs/playground" / file).read_text("utf-8")})

    async def rooms(self) -> None:
        for slug, room in zip(SLUGS, ROOMS, strict=True):
            for rule in RULES:
                await self.runtime.submit(
                    "editorial_put",
                    {
                        "request": {
                            "object": {"kind": "contract", "id": f"room.{slug}.{rule}"},
                            "expected_editorial_version": 0,
                            "category": CATEGORIES.get(rule, "light_cover"),
                            "room": {"mode": "manual", "name": room, "icon": "mdi:home"},
                        },
                        "_actor": {"kind": "token", "role": "admin"},
                    },
                )

    async def first_values(self) -> None:
        for index, slug in enumerate(SLUGS):
            if slug == "attic":  # a room whose devices have never reported
                continue
            values = (19.5 + index / 4, 40 + index, 5.0 * index, index % 3 == 0, False, index > 8)
            for key, value in zip(SENSORS, values, strict=True):
                await self.report(f"{slug}_{key}", value)

    async def week(self, changes: int) -> None:
        """The office thermometer never rests, everything else changes a few times a day."""
        step = WEEK / changes
        for turn in range(changes):
            self.clock.behind = WEEK - step * (turn + 1)
            await self.report("office_temperature", round(20 + 3 * math.sin(turn / 40), 2))
            if turn % (changes // 28 or 1) == 0:
                slug = SLUGS[turn // (changes // 28 or 1) % len(SLUGS)]
                if slug != "attic":
                    await self.report(f"{slug}_window_a", turn % 2 == 0)
                    await self.report(f"{slug}_lux", float(turn % 90))
        self.clock.behind = timedelta()


async def seed(runtime: Runtime, clock: LivedClock, changes: int = CHANGES) -> None:
    draft = await runtime.submit("draft_create", {"config": registry()})
    await activate_draft(runtime, draft, expected_active_revision=0)
    runtime.first_snapshot = True
    await runtime.submit("bridge_state", ("connected", "connected"))
    house = Household(runtime, clock)
    await house.first_values()
    await house.contracts()
    await house.own_rules()
    await house.rooms()
    await house.week(changes)
