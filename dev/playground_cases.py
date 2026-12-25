"""The five acceptance cases of the playground (#346), played with files only.

Each case stores the files from ``docs/playground``, one after the other as the page
does, explains its answer, survives a restart, loses and regains a source and finds the
way back. ``house`` is the place it happens in: the finished image in
``playground_smoke.py``, the same code in one process in ``test_playground_cases.py``.
"""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Protocol
from uuid import uuid4

FILES = Path(__file__).resolve().parents[1] / "docs/playground"
Data = dict[str, Any]


class House(Protocol):
    """A running Prisma, asked as a person at the page, and an invented Home Assistant."""

    async def ask(self, path: str, body: Data | None = None) -> Data: ...
    async def report(self, entity: str, state: str, attributes: Data) -> None: ...
    async def appointments(self, entity: str, events: list[Data] | None) -> None: ...
    async def restart(self) -> None: ...
    async def wait(self, seconds: float) -> None: ...
    def now(self) -> datetime: ...


# Every source of the invented house: name, type, entity, attribute.
SOURCES = (
    ("latitude", "number", "zone.example", "latitude"),
    ("longitude", "number", "zone.example", "longitude"),
    ("button", "text", "event.example_button", "event_type"),
    ("bins", "object", "calendar.example", None),
    ("player", "text", "media_player.example", None),
    ("title", "text", "media_player.example", "media_title"),
    ("one", "number", "sensor.example_one", None),
    ("two", "number", "sensor.example_two", None),
    ("outside", "number", "sensor.example_outside", None),
)
UNITS = {"latitude": "°", "longitude": "°", "one": "°C", "two": "°C", "outside": "°C"}
KINDS = {"number": "numeric", "text": "text", "object": "state"}


def registry() -> Data:
    sources, bindings = [], []
    for name, kind, entity, attribute in SOURCES:
        schema: Data = {"type": kind, "required": name != "title", "physical_state": False}
        if name in UNITS:
            schema["unit"] = UNITS[name]
        freshness: Data = {"mode": "event_stateful", "future_tolerance_s": 60}
        adapter: Data = {"kind": "ha_state", "ha_entity_id": entity}
        if attribute:
            adapter |= {"kind": "ha_attribute", "ha_attribute": attribute}
        binding: Data = {"binding_id": f"binding.{name}", "source_id": f"source.{name}"}
        if kind == "object":
            freshness = {"mode": "periodic_ttl", "interval_s": 90, "future_tolerance_s": 0}
            adapter = {
                "kind": "ha_calendar",
                "ha_entity_id": entity,
                "window": {"timezone": "Europe/Berlin", "past_days": 1, "future_days": 7},
                "refresh_s": 60,
                "max_age_s": 90,
            }
        else:
            binding["transform"] = {"kind": "type_cast", "target": kind}
        sources.append(
            {
                "source_id": f"source.{name}",
                "display_name": f"Beispiel {name}",
                "source_type": KINDS[kind],
                "source_origin": "local",
                "dependency_id": "dep.example",
                "physical_source_key": f"physical.{name}",
                "freshness": freshness,
                "value_schema": schema,
            }
        )
        bindings.append({**binding, "adapter": adapter})
    return {
        "config_schema_version": 2,
        "dependencies": [{"dependency_id": "dep.example", "kind": "ha", "monitor": "internal"}],
        "sources": sources,
        "bindings": bindings,
        "contracts": [],
        "catalogs": [],
        "definitions": [],
    }


class Player:
    def __init__(self, house: House) -> None:
        self.house = house
        self.receipts: list[str] = []

    async def extensions(self, action: str, body: Data) -> Data:
        return await self.house.ask(f"management/extensions/v1/{action}", body)

    async def activate(self, file: str, binding: Data | None = None) -> None:
        """What the page does with a chosen file: look first, then make it true."""
        source = (FILES / file).read_text(encoding="utf-8")
        plan = await self.extensions(
            "preview", {"source": source, "bindings": [binding] if binding else []}
        )
        done = await self.extensions(
            "activate",
            {
                "request_id": str(uuid4()),
                "plan_id": plan["plan_id"],
                "plan_digest": plan["plan_digest"],
            },
        )
        if binding:  # A tool alone changes no contract, so there is nothing to undo.
            self.receipts.append(done["request_id"])

    async def contract(
        self, file: str, name: str, inputs: Data, settings: Data | None = None
    ) -> None:
        await self.activate(
            file,
            {"contract_id": name, "name": name, "inputs": inputs, "settings": settings or {}},
        )

    async def fields(self, name: str) -> Data:
        answer = (await self.extensions("explain", {"target": name}))["answer"]
        return {
            key: row["value"] if row["status"] == "valid" else None
            for key, row in ((answer or {}).get("fields") or {}).items()
        }

    async def until(self, name: str, what: str, ready: Any, seconds: int = 60) -> Data:
        """A bounded wait: real values, real Python and a real database take a moment."""
        found: Data = {}
        for _ in range(2 * seconds):
            found = await self.fields(name)
            if ready(found):
                return found
            await self.house.wait(0.5)
        why = (await self.extensions("explain", {"target": name}))["trace"]
        raise AssertionError(f"{name}: {what}\n{found}\n{json.dumps(why)[:3000]}")

    async def shows(self, name: str, **expected: Any) -> Data:
        return await self.until(
            name,
            f"expected {expected}",
            lambda row: all(row.get(k) == expected[k] for k in expected),
        )

    async def silent(self, name: str, seconds: int = 60) -> None:
        """Without its source a contract says so, with a reason, and guesses nothing."""
        await self.until(
            name,
            "expected no answer",
            lambda row: set(map(repr, row.values())) == {"None"},
            seconds,
        )
        trace = (await self.extensions("explain", {"target": name}))["trace"]
        assert trace["result"]["status"] == "unknown" and trace["result"]["reason"], trace

    async def explained(self, name: str, *tools: str) -> Data:
        """The explanation names every tool below the contract, with its version."""
        found = await self.extensions("explain", {"target": name})
        assert {row["target"] for row in found["versions"]} >= {f"tool:{t}" for t in tools}, found
        places = {row["tool"] for row in found["trace"]["result"].get("trace", {}).values()}
        assert places == set(tools), found["trace"]
        return found

    async def way_back(self, *names: str) -> None:
        """Every step is undone from the last to the first; no contract is left behind."""
        for receipt in reversed(self.receipts):
            plan = await self.extensions("preview", {"receipt": receipt})
            await self.extensions(
                "rollback",
                {
                    "request_id": str(uuid4()),
                    "plan_id": plan["plan_id"],
                    "plan_digest": plan["plan_digest"],
                },
            )
        listed = await self.extensions("list", {})
        assert not {row["contract_id"] for row in listed["contracts"]} & set(names), listed


async def home(house: House) -> None:
    await house.report("zone.example", "0", {"latitude": 50, "longitude": 10})


async def warm(house: House, outside: float) -> None:
    await house.report("sensor.example_one", "24", {})
    await house.report("sensor.example_two", "26", {})
    await house.report("sensor.example_outside", str(outside), {})


async def sun(house: House) -> None:
    """1 · an own sun, and an own day phase that follows it."""
    play = Player(house)
    await home(house)
    await play.activate("1-sun/my_sun.py")
    place = {"latitude": "source.latitude", "longitude": "source.longitude"}
    await play.contract("1-sun/sun_today.yaml", "example.sun", place)
    await play.activate("1-sun/my_parts.py")
    times = {"sunrise": "example.sun.sunrise", "sunset": "example.sun.sunset"}
    await play.contract("1-sun/my_day.yaml", "example.day", times, {"morning": 45})
    before = await play.until("example.day", "a part of the day", lambda row: row.get("value"))
    risen = await play.fields("example.sun")
    today = next(
        row
        for row in before["phases"]
        if row["name"] == "Tag" and row["start"][:10] == risen["sunrise"][:10]
    )
    begin = datetime.fromisoformat(risen["sunrise"]) + timedelta(minutes=45)
    assert datetime.fromisoformat(today["start"]) == begin.astimezone(UTC)
    await play.explained("example.sun", "my_sun@1")
    await play.explained("example.day", "my_parts@1")
    await house.restart()
    await play.shows("example.day", phases=before["phases"])
    await house.report("zone.example", "unavailable", {})
    await play.silent("example.sun")
    await play.silent("example.day")
    await home(house)
    await play.shows("example.day", phases=before["phases"])
    await play.way_back("example.sun", "example.day")


async def button(house: House) -> None:
    """2 · the same press twice switches on and off again."""
    play = Player(house)

    async def press() -> None:
        now = house.now().isoformat()
        await house.report("event.example_button", now, {"event_type": "single"})

    await press()  # An old press from before the rule existed counts for nothing.
    await play.contract("2-button/bed_light.yaml", "example.light", {"button": "source.button"})
    await play.shows("example.light", value=False)
    for expected in (True, False, True):
        await press()
        await play.shows("example.light", value=expected)
    await play.explained("example.light", "press_switch@1")
    await house.restart()
    await play.shows("example.light", value=True)
    await house.report("event.example_button", "unavailable", {})
    await play.silent("example.light")
    await press()  # The first report after an outage is a return, not a press.
    await play.shows("example.light", value=True)
    await press()
    await play.shows("example.light", value=False)
    await play.way_back("example.light")


async def calendar(house: House) -> None:
    """3 · an own rule on a real calendar of Home Assistant."""
    play = Player(house)
    today = house.now()
    span = {
        "start": (today - timedelta(hours=1)).isoformat(),
        "end": (today + timedelta(hours=1)).isoformat(),
    }
    await house.appointments("calendar.example", [{"summary": "Papiertonne", **span}])
    await play.activate("3-calendar/my_bins.yaml")
    await play.contract("3-calendar/bin_day.yaml", "example.bins", {"bins": "source.bins"})
    await play.shows("example.bins", value=True, which="Papier")
    await play.explained("example.bins", "my_bins@1")
    await house.restart()
    await play.shows("example.bins", value=True, which="Papier")
    # A silent calendar keeps its last answer until that is too old, then it is unknown.
    await house.appointments("calendar.example", None)
    await play.silent("example.bins", 180)
    await house.appointments("calendar.example", [])
    await play.until("example.bins", "the empty calendar", lambda row: row.get("which") == "", 180)
    await play.way_back("example.bins")


async def media(house: House) -> None:
    """4 · a new media sensor with a memory, and a rule that uses it."""
    play = Player(house)

    async def plays(state: str, title: str | None) -> None:
        await house.report("media_player.example", state, {"media_title": title} if title else {})

    await plays("idle", None)
    await play.activate("4-media/playback.yaml")
    player = {"state": "source.player", "heading": "source.title"}
    await play.contract("4-media/now_playing.yaml", "example.media", player)
    media = {"playing": "example.media.value", "title": "example.media.title"}
    await play.contract("4-media/do_not_disturb.yaml", "example.quiet", media)
    await play.shows("example.quiet", value=False)
    await plays("playing", "Beispielfilm")
    await play.shows("example.media", value=True, title="Beispielfilm", number=1)
    await play.shows("example.quiet", value=True)
    await plays("playing", "Nachrichten am Beispielabend")
    await play.shows("example.media", number=2)
    await play.shows("example.quiet", value=False)
    await play.explained("example.media", "playback@1")
    await play.explained("example.quiet")
    await house.restart()
    # The own memory outlives the restart: the same title is not counted again.
    await play.shows("example.media", number=2, title="Nachrichten am Beispielabend")
    await plays("unavailable", None)
    await play.silent("example.media")
    await play.silent("example.quiet")
    await plays("playing", "Beispielserie")
    await play.shows("example.media", number=3)
    await play.shows("example.quiet", value=True)
    await play.way_back("example.media", "example.quiet")


async def tools(house: House) -> None:
    """5 · a tool made of a tool made of a tool."""
    play = Player(house)
    await warm(house, 19)
    for file in ("shovel", "pickaxe", "pocket_knife"):
        await play.activate(f"5-tools/{file}.yaml")
    inputs = {name: f"source.{name}" for name in ("one", "two", "outside")}
    await play.contract("5-tools/open_the_window.yaml", "example.window", inputs)
    await play.shows("example.window", value=True)
    await house.report("sensor.example_outside", "33", {})
    await play.shows("example.window", value=False)
    await play.explained("example.window", "pocket_knife@1", "pickaxe@1", "shovel@1")
    await house.restart()
    await play.shows("example.window", value=False)
    await house.report("sensor.example_two", "unavailable", {})
    await play.silent("example.window")
    await warm(house, 10)
    await play.shows("example.window", value=True)
    await play.way_back("example.window")


CASES = {"sun": sun, "button": button, "calendar": calendar, "media": media, "tools": tools}
