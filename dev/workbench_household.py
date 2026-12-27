"""An invented household for the walk over all pages (#346): a hundred contracts, a week of life.

Real engine, real API, real PostgreSQL if TEST_DATABASE_DSN names a ``*_test`` server. Rooms,
names and values are made up. A clock that starts a week ago lets the household live through
its seven days before the first page opens.
"""

import json
import math
import os
from datetime import UTC, datetime, timedelta
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING, Any
from urllib.parse import urlsplit, urlunsplit
from uuid import uuid4

import asyncpg
from pydantic import SecretStr
from workbench_media import add_catalog, seed_media

from core_contracts import library, solar
from core_contracts.app import apply_work
from core_contracts.blueprint_changes import HUMAN, execute
from core_contracts.clock import SystemClock
from core_contracts.evidence import Observation
from core_contracts.extension_tools import resolve
from core_contracts.freshness_templates import upgrade_document
from core_contracts.persistence import MemoryStore, PostgresStore
from core_contracts.rules.blueprint import parse_blueprint
from core_contracts.runtime import Runtime
from core_contracts.setup import Connection
from core_contracts.testing.authoring import activate_draft
from core_contracts.work_client import WorkClient

if TYPE_CHECKING:
    from core_contracts.adapters.ha import BridgeAdapter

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
CONTACTS = ("Balkontür", "Haustür", "Kellerfenster", "Garagentor")
PACKAGE = ("Balkontür", "Haustür", "Kellerfenster", "Garagentor", "Fenster unten", "Alle Fenster",
           "Alle Öffnungen", "Verbindung zum Haus")  # fmt: skip
# The invented person is at home, everything reports, only nobody ever said if there is a visitor.
PERSON = {
    "example.phone.gps_icloud": "home",
    "example.phone.gps_app": "home",
    "example.phone.parents_router": False,
    "example.phone.wifi_name": "Heimnetz",
    "example.phone.home_distance": 12.0,
    "example.phone.home_direction": "stationary",
    "synthetic.connectivity": True,
    **{f"test.{n}.{part}": False for n in range(3) for part in ("open", "tilt")},
    "test.3.contact": False,
}
SITE = (50.0, 10.0)
SUN = tuple(f"{edge}_{day}" for edge in ("rising", "setting") for day in
            ("yesterday", "today", "tomorrow"))  # fmt: skip
SUN_NAMES = {f"{edge}_{day}": f"{word} {when}"
             for edge, word in (("rising", "Sonnenaufgang"), ("setting", "Sonnenuntergang"))
             for day, when in (("yesterday", "gestern"), ("today", "heute"), ("tomorrow", "morgen"))}  # fmt: skip
WEEK = timedelta(days=7)
CHANGES = 400  # lived through one by one
# Answers of one contract within the week, as measured in a real house (#338).
BUSY, ANSWERS = "room.office.climate_dew_point", 11_000
COUNT = "SELECT count(*) FROM contract_state_history WHERE payload->>'contract_id' = $1"
# The rest of those answers: copies of a real one with their own time and value.
MORE = """INSERT INTO contract_state_history
SELECT 'walk' || n || ':' || (payload->>'contract_id'), jsonb_set(jsonb_set(jsonb_set(jsonb_set(
    payload, '{fields,value,value}', to_jsonb(8 + (n % 300) / 100.0)),
    '{fields,value,since_at}', to_jsonb(stamp)), '{published_at}', to_jsonb(stamp)),
    '{computed_at}', to_jsonb(stamp))
FROM (SELECT payload FROM contract_state_history WHERE payload->>'contract_id' = $1
        AND payload->'fields'->'value'->>'status' = 'valid' LIMIT 1) AS one,
     (SELECT n, to_char((now() - interval '7 days' + n * interval '7 days' / $2::int)
        AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS"Z"') AS stamp
      FROM generate_series(1, $2::int) AS n) AS times"""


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
            "source_type": {
                "number": "numeric",
                "bool": "boolean",
                "text": "text",
                "timestamp": "state",
            }[kind],  # fmt: skip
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
            **({} if kind == "timestamp" else {"transform": {"kind": "type_cast", "target": kind}}),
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
    pairs += [source(f"sun_{name}", "timestamp", None, SUN_NAMES[name]) for name in SUN]
    package |= {"config_schema_version": 3, "fingerprint_version": 3}
    package["sources"] += [row for row, _ in pairs]
    package["bindings"] += [row for _, row in pairs]
    package["dependencies"].append(
        {"dependency_id": "dep.house", "kind": "ha", "monitor": "internal"}
    )
    parts = {"open": "offen", "tilt": "gekippt", "contact": "Kontakt"}
    for row in package["sources"]:
        if row["source_id"].startswith("source.test."):
            _, _, number, part = row["source_id"].split(".")
            row["display_name"] = f"{CONTACTS[int(number)]} · {parts[part]}"
        row["display_name"] = row.get("display_name") or "Erreichbarkeit"
    networks = {"home_wifi_1": "Heimnetz", "home_wifi_2": "Gastnetz", "parents_wifi": "Elternnetz"}
    for row in package["contracts"]:
        row["parameters"] |= {k: v for k, v in networks.items() if k in row["parameters"]}
    names = iter(PACKAGE)
    for row in package["contracts"]:
        row["display_name"] = row.get("display_name") or next(names)
    for row in package["definitions"]:
        if row["type_id"] == "synthetic.connectivity":
            row["display_name"] = "Verbindung"
    package["definitions"] += json.loads(
        (ROOT / "examples/solar-templates-v2.json").read_text(encoding="utf-8")
    )
    package["contracts"].append(
        {
            "contract_id": "day.phase",
            "display_name": "Tagesphase",
            "type_id": "day.phase",
            "type_version": 2,
            "enabled": True,
            "inputs": [{"name": name, "ref": f"source.sun_{name}"} for name in SUN],
            "parameters": {},
        }
    )
    add_catalog(package)
    return upgrade_document(package, version=5)


class Household:
    def __init__(self, runtime: Runtime, clock: LivedClock) -> None:
        self.runtime, self.clock, self.seq = runtime, clock, 0
        assert runtime.config
        self.bindings = {b.source_id: b.binding_id for b in runtime.config.bindings}

    async def report(self, name: str, value: Any) -> None:
        now, self.seq = self.clock.now_utc(), self.seq + 1
        await self.runtime.submit(
            "observation",
            Observation(
                source_id=f"source.{name}",
                binding_id=self.bindings[f"source.{name}"],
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
            values = (19.5 + index / 4, 52 + index, 5.0 * index, index % 3 == 0, False, index > 8)
            for key, value in zip(SENSORS, values, strict=True):
                await self.report(f"{slug}_{key}", value)

    async def person_and_sun(self) -> None:
        for name, value in PERSON.items():
            await self.report(name, value)
        today = self.clock.now_utc().astimezone(solar.ZONE).date()
        times = solar.series(today, SITE)
        for name in SUN:
            edge, _, day = name.partition("_")
            when = today + timedelta(days=("yesterday", "today", "tomorrow").index(day) - 1)
            await self.report(f"sun_{name}", getattr(times, edge)[when].isoformat())

    async def week(self, changes: int) -> None:
        """The office thermometer never rests, everything else changes a few times a day."""
        step = WEEK / changes
        for turn in range(changes):
            self.clock.behind = WEEK - step * (turn + 1)
            await self.report("office_temperature", round(20 + 3 * math.sin(turn / 40), 2))
            if turn % (changes // 168 or 1) == 0:
                await self.person_and_sun()
            if turn % (changes // 28 or 1) == 0:
                slug = SLUGS[turn // (changes // 28 or 1) % len(SLUGS)]
                if slug != "attic":
                    await self.report(f"{slug}_window_a", turn % 2 == 0)
                    await self.report(f"{slug}_lux", float(turn % 90))
        self.clock.behind = timedelta()
        await self.person_and_sun()


async def opened(clock: LivedClock, types: Any) -> Runtime:
    """A started runtime that already knows the sources, on an empty database of its own."""
    solar.set_site({"latitude": SITE[0], "longitude": SITE[1]})

    async def started(store: Any) -> Runtime:
        runtime = Runtime(store, clock, types)
        await runtime.start()
        return runtime

    async def known(runtime: Runtime) -> None:
        draft = await runtime.submit("draft_create", {"config": registry()})
        await activate_draft(runtime, draft, expected_active_revision=0)

    dsn = os.environ.get("TEST_DATABASE_DSN", "")
    if not dsn:
        runtime = await started(MemoryStore())
        await known(runtime)
        return runtime
    parts = urlsplit(dsn)
    if not parts.path.endswith("_test"):
        raise SystemExit("TEST_DATABASE_DSN must name an isolated *_test database")
    admin = await asyncpg.connect(dsn, ssl=False)
    try:
        await admin.execute('DROP DATABASE IF EXISTS "prisma_walk_test" WITH (FORCE)')
        await admin.execute('CREATE DATABASE "prisma_walk_test"')
    finally:
        await admin.close()
    own = urlunsplit(parts._replace(path="/prisma_walk_test"))
    for objects in (False, True):  # sources first, then the storage of a house in use
        store = PostgresStore(own, ROOT / "migrations", tls=False, object_storage=objects)
        await store.open()
        runtime = await started(store)
        if not objects:
            await known(runtime)
            await runtime.stop()
            await store.close()
    return runtime


def on_disk(runtime: Runtime) -> PostgresStore | None:
    """The database of this house; the runtime wraps it to measure its times."""
    store = getattr(runtime.store, "_wrapped", runtime.store)
    return store if isinstance(store, PostgresStore) else None


def work_client(runtime: Runtime) -> WorkClient:
    """Jobs and long questions run beside the house, in the helper processes of the app."""

    async def discover(*, preview: bool = False) -> list[Data]:
        return []

    return WorkClient(
        runtime.clock,
        discover,
        partial(apply_work, runtime),
        writer_idle=runtime.writer_idle,
    )


def beside(
    runtime: Runtime, clock: LivedClock, work: WorkClient | None, installation: str
) -> list[Any]:
    """What the app does beside its answers (see app.py): care for the history, and jobs."""
    store = on_disk(runtime)
    if store is None:
        return []
    care = store.complete_history(
        clock.sleep, lambda: runtime.load_guard.state != "normal", now=clock.now_utc
    )
    if work is None:
        return [care]
    parts = urlsplit(store.dsn)
    connection = Connection(
        host=parts.hostname or "",
        port=parts.port or 5432,
        database=parts.path[1:],
        user=parts.username or "",
        password=SecretStr(parts.password or ""),
        sslmode="disable",
    )
    options = {
        "connection": connection.private(),
        "database_address": None,
        "operations": runtime.operations.model_dump(mode="json"),
        "installation_id": installation,  # without one a helper refuses every question
        "title_classifier": {"database": "", "user": "", "password": ""},
    }
    return [care, work.supervise(options)]


async def live(runtime: Runtime, clock: LivedClock) -> None:
    """The person and the sun keep reporting, as devices do."""
    house = Household(runtime, clock)
    house.seq = 1_000_000
    while True:
        await clock.sleep(60)
        await house.person_and_sun()


async def seed(
    runtime: Runtime, clock: LivedClock, bridge: BridgeAdapter, changes: int = CHANGES
) -> None:
    runtime.first_snapshot = True
    await runtime.submit("bridge_state", ("connected", "connected"))
    house = Household(runtime, clock)
    await house.person_and_sun()
    await house.first_values()
    await house.contracts()
    await house.own_rules()
    await house.rooms()
    await seed_media(runtime, clock, bridge)
    await house.week(changes)
    if store := on_disk(runtime):
        connection = await asyncpg.connect(store.dsn, ssl=False)
        try:
            await connection.execute(MORE, BUSY, ANSWERS, timeout=120)
            found = await connection.fetchval(COUNT, BUSY)
            if found < ANSWERS:
                raise SystemExit(f"only {found} answers in the week of {BUSY}")
        finally:
            await connection.close()
