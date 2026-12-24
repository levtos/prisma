"""One invented configuration and event sequence per built-in branch of 1.3.0.

Every source is entered by hand, except lamps and covers: those need one Home Assistant
entity. That way objects such as calendars also reach both versions the same way.
"""

import random
from datetime import UTC, datetime, timedelta

from core_contracts.extensions.wake.settings import WakeSettings
from core_contracts.extensions.wake.wake_config import default_config
from core_contracts.freshness_templates import upgrade_document

from .cases import contract, document, template

START = datetime(2026, 1, 5, 12, tzinfo=UTC)
KINDS = {"number": "numeric", "bool": "boolean", "text": "text"}


def manual(name: str, schema: dict) -> tuple:
    row = {
        "source_id": "source." + name,
        "source_type": KINDS.get(schema["type"], "state"),
        "source_origin": "local",
        "origin": "manual",
        "dependency_id": "dep.manual",
        "physical_source_key": "synthetic." + name,
        "value_schema": schema,
        "freshness": {"mode": "event_stateful", "future_tolerance_s": 0},
    }
    if name.endswith("manual_exception"):
        row["manual_structured_schema"] = "wake_exception_v1"
    binding = {
        "binding_id": "binding." + name,
        "source_id": "source." + name,
        "adapter": {"kind": "manual"},
    }
    return row, binding


def device(name: str, schema: dict, entity: str) -> tuple:
    """A property of one lamp or cover, as Home Assistant reports it."""
    row, binding = manual(name, schema)
    del row["origin"]
    row["dependency_id"] = "dep.test"
    binding["adapter"] = {
        "kind": "ha_attribute",
        "ha_entity_id": entity,
        "ha_attribute": "synthetic_" + name.rpartition(".")[2],
    }
    if schema["type"] in ("number", "bool"):
        binding["transform"] = {"kind": "type_cast", "target": schema["type"]}
    return row, binding


def assembled(sources: list[tuple], definitions: list[dict], contracts: list[dict]) -> dict:
    result = document(sources, definitions, contracts)
    kinds = {row["dependency_id"] for row in result["sources"]}
    result["dependencies"] = [
        {"dependency_id": key, "kind": kind, "monitor": "internal"}
        for key, kind in (("dep.test", "ha"), ("dep.manual", "manual"))
        if key in kinds
    ]
    return upgrade_document(result)


def bound(key: str, model: dict, names=None, prefix: str = "", refs=None, **parameters) -> tuple:
    """Sources for the named inputs and the contract that reads them."""
    refs = refs or {}
    rows = {i["name"]: i["schema"] for i in model["inputs"] if names is None or i["name"] in names}
    sources = [manual(prefix + name, shape) for name, shape in rows.items() if name not in refs]
    inputs = {name: refs.get(name, "source." + prefix + name) for name in rows}
    return sources, contract(key, model["type_id"], model["type_version"], inputs, **parameters)


def lighting() -> dict:
    lamp, cover = template("resource.light", 1), template("resource.cover", 1)
    group, room = template("light.group", 1), template("room.dark", 1)
    shapes = {i["name"]: i["schema"] for i in [*lamp["inputs"], *cover["inputs"], *room["inputs"]]}
    used = ("power", "brightness", "color_mode", "kelvin", "color")
    sources = [
        device(f"{name}.{field}", shapes[field], f"light.example_{name}")
        for name in ("one", "two")
        for field in used
    ]
    sources += [
        device("cover." + field, shapes[field], "cover.example")
        for field in ("position", "movement", "ready")
    ]
    meters = ("primary", "secondary", "outdoor")
    sources += [manual(name, shapes[name]) for name in meters]
    lamps = [
        contract("lamp." + name, "resource.light", 1, {f: f"source.{name}.{f}" for f in used})
        for name in ("one", "two")
    ]
    snapshots = {"lamp_1": "lamp.one.snapshot", "lamp_2": "lamp.two.snapshot"}
    light = {ref.rpartition(".")[0]: ref for ref in snapshots.values()}
    points = [{"level": 0, "lux": 0}, {"level": 255, "lux": 90}]
    meter = {
        "smoothing_s": 60,
        "calibration": [{"lamps": [name], "points": points} for name in light],
    }
    rooms = {
        "living": ({**{m: "source." + m for m in meters}, **snapshots}, {"primary": meter}),
        "hall": ({"primary": "source.primary"}, {}),
        "bath": ({"primary": "source.primary"}, {}),
    }
    return assembled(
        sources,
        [lamp, cover, group, room],
        [
            *lamps,
            contract(
                "cover.one",
                "resource.cover",
                1,
                {f: "source.cover." + f for f in ("position", "movement", "ready")},
            ),
            contract(
                "group.all", "light.group", 1, dict(zip(("member_1", "member_4"), light.values()))
            ),
            *[
                contract(
                    "room." + name, "room.dark", 1, refs, measurement={"room": name, **settings}
                )
                for name, (refs, settings) in rooms.items()
            ],
        ],
    )


LIGHTING = {
    **{
        f"{name}.{field}": values
        for name in ("one", "two")
        for field, values in {
            "power": [True, False, True],
            "brightness": [100, 255, 1],
            "color_mode": ["color_temp", "onoff", "xy"],
            "kelvin": [2700, 4000],
            "color": [{"xy": [0.3, 0.3]}, {"xy": [0.5, 0.4]}],
        }.items()
    },
    "cover.position": [0, 100, 40.5, 101],
    "cover.movement": ["opening", "stopped"],
    "cover.ready": [True, False],
    "primary": [10, 39.9, 40, 60, 90, 150, 400, -1],
    "secondary": [20, 95, 300],
    "outdoor": [100, 250, 400, 5000],
}


def movement() -> dict:
    hall, work = template("presence.hallway", 1), template("activity.work_light", 1)
    sources, first = bound("presence.hall", hall)
    more, second = bound("activity.light", work)
    return assembled([*sources, *more], [hall, work], [first, second])


MOVEMENT = {
    "motion": [True, False],
    "door": [True, False],
    "arrival": [True, False],
    "button": ["2026-01-05T12:00:00+00:00", "2026-01-05T12:00:01+00:00"],
    "location": ["home", "home", "away", "parents"],
    "sleep": ["awake", "awake", "sleep"],
}


GRACES = {
    "host_grace_s": 45,
    "power_on_w": 60,
    "power_off_w": 20,
    "source_grace_s": 5,
    "private_end_grace_s": 90,
}


def media() -> dict:
    models = [
        template(*key)
        for key in (
            ("media.lead_device", 3),
            ("device.pc_state", 1),
            ("media.tv_source", 1),
            ("media.private_time", 1),
            ("media.activity_flow", 1),
        )
    ]
    sources, contracts = [], []
    for model in models:
        prefix = model["type_id"].rpartition(".")[2] + "."
        chosen = {name: GRACES[name] for name in model.get("parameter_schema", {})}
        rows, item = bound("media." + prefix + "fixture", model, prefix=prefix, **chosen)
        sources += rows
        contracts.append(item)
    return assembled(sources, models, contracts)


PLAYER = ["playing", "paused", "idle", "off", "menu", "ps5_menu", "stopped"]
MEDIA = {
    "lead_device.tv_power": [True, False],
    "lead_device.device": ["appletv", "apple_tv", "ps5", "none", "other", "tv"],
    **{f"lead_device.{n}": PLAYER for n in ("appletv", "tv", "ps5", "nintendo", "pc", "homepods")},
    **{
        f"lead_device.{n}_title": ["Synthetischer Titel A", "Synthetischer Titel B", " "]
        for n in ("appletv", "ps5", "homepods")
    },
    "pc_state.host": [True, False],
    "pc_state.watts": [0, 5, 30, 80, 200],
    "tv_source.tv": [True, False],
    "tv_source.source": ["HDMI 1", "HDMI 2", "Example"],
    "private_time.streams": [0, 1, 2],
    "private_time.appletv": [True, False],
    "private_time.app_class": ["private", "normal"],
    **{f"activity_flow.{n}": [True, False] for n in ("tv", "pc", "ps5", "appletv", "ps5_session")},
    "activity_flow.ps5_title": ["Synthetisches Spiel"],
    "activity_flow.device": ["ps5", "appletv", "none"],
}


def feed(now: datetime, *events: tuple) -> dict:
    """A calendar as the core stores it: bounded, with the time it was asked."""
    first = now.replace(hour=0, minute=0, second=0, microsecond=0)
    return {
        "window_start": (first - timedelta(days=1)).isoformat(),
        "window_end": (first + timedelta(days=32)).isoformat(),
        "fetched_at": now.isoformat(),
        "expires_at": (now + timedelta(days=2)).isoformat(),
        "events": [
            {
                "summary": title,
                "start": (first + timedelta(days=day, hours=-1)).isoformat(),
                "end": (first + timedelta(days=day + 1, hours=-1)).isoformat(),
                "all_day": True,
                "key": f"{title}:{day}",
            }
            for title, day in events
        ],
    }


HOLIDAYS = [feed(START), feed(START, ("Synthetischer Feiertag", 1))]
APPOINTMENTS = [
    feed(START),
    feed(START, ("Urlaub", 0), ("Reise", 1)),
    feed(START, ("Reise", 0), ("Synthetischer Termin", 1)),
]


def wake(**changes) -> dict:
    raw = default_config().to_dict()
    known = {k: v for k, v in raw.items() if k in WakeSettings.model_fields}
    patterns = {"vacation_pattern": ["*Urlaub*"], "absent_pattern": ["*Reise*"]}
    return WakeSettings.model_validate({**known, **patterns, **changes}).model_dump(mode="json")


def night() -> dict:
    """Sleep, day kinds and pre-sleep window together: they share calendars and settings."""
    flow, kind = template("sleep.flow", 3), template("day.context_at", 4)
    window, phase = template("daily.window", 3), template("day.phase", 2)
    sources, first = bound("night.sleep", flow, wake_settings=wake())
    solar = {n: s["default"] for n, s in phase["parameter_schema"].items() if "default" in s}
    more, second = bound("night.phase", phase, **solar)
    tomorrow, _ = bound("night.tomorrow", kind, names=("date",), prefix="tomorrow.")
    shared = {
        "date": "source.local_date",
        "holidays": "source.holiday_days",
        "appointments": "source.appointments",
    }
    _, today = bound("night.today", kind, refs=shared)
    _, after = bound("night.tomorrow", kind, refs={**shared, "date": "source.tomorrow.date"})
    _, daily = bound(
        "night.window",
        window,
        refs={
            "date": "source.local_date",
            "today_workday": "night.today.workday",
            "tomorrow_workday": "night.tomorrow.workday",
            "phase": "night.phase.value",
            "today_kind": "night.today.value",
            "tomorrow_kind": "night.tomorrow.value",
        },
    )
    return assembled(
        [*sources, *more, *tomorrow],
        [flow, kind, window, phase],
        [first, second, today, after, daily],
    )


def sun(day: int, hour: float) -> str:
    return (START.replace(hour=0) + timedelta(days=day, hours=hour)).isoformat()


NIGHT = {
    "tv": [False, True],
    "pc": [False, True],
    "location": ["home", "home", "away"],
    "permission": [True, False],
    "local_date": ["2026-01-05", "2026-01-06"],
    "tomorrow.date": ["2026-01-06", "2026-01-07"],
    "appointments": APPOINTMENTS,
    "holiday_days": HOLIDAYS,
    "hallway": [False, True],
    "coffee": [False, True],
    "volume": [10, 30],
    "terrace": ["closed", "open"],
    "window_1": ["closed", "tilted"],
    "operating_day": ["2026-01-05"],
    "rising_yesterday": [sun(-1, 7.3)],
    "rising_today": [sun(0, 7.3), sun(1, 7.29)],
    "rising_tomorrow": [sun(1, 7.29), sun(2, 7.28)],
    "setting_yesterday": [sun(-1, 15.6)],
    "setting_today": [sun(0, 15.6), sun(1, 15.62)],
    "setting_tomorrow": [sun(1, 15.62), sun(2, 15.64)],
}
COMMANDS = [
    ("confirm_sleep", {}),
    ("start_pre_sleep", {}),
    ("sleep_focus_off", {}),
    ("button_gesture", {"source": "bedside", "button": "off_key", "gesture": "long"}),
    ("button_gesture", {"source": "bedside", "button": "on_key", "gesture": "long"}),
]


AUTOMATIC = {
    "kind": "known_automatic",
    "basis": "registered_context",
    "producer_id": "synthetic.producer",
}


def leaving() -> list[dict]:
    """Move, open, stop moving, close, stay still for two minutes: nobody is home."""
    order = [("motion", False), ("door", False), ("arrival", False), ("location", "home")]
    order += [("sleep", "awake"), ("motion", True), ("door", True), ("motion", False)]
    order += [("door", False)]
    result = []
    for name, value in order:
        result += [dict(do="advance", seconds=1), dict(do="observe", source=name, value=value)]
    result += [dict(do="advance", seconds=119), dict(do="advance", seconds=1)]
    result += [dict(do="restart"), dict(do="observe", source="arrival", value=True)]
    return result


def steps(values: dict, seed: int, waits: list[int], length: int = 120, commands=()) -> list[dict]:
    """First every input once, then arrivals, gaps, waiting, commands and restarts."""
    chance = random.Random(seed)
    result = [dict(do="observe", source=name, value=rows[0]) for name, rows in values.items()]
    for _ in range(length):
        name, roll = chance.choice(list(values)), chance.random()
        if roll < 0.55:
            more = {} if chance.random() < 0.8 else {"observation_kind": "report"}
            if roll < 0.4:
                more["ha_change_epoch"] = "synthetic"
                more["ha_context"] = {"id": f"context-{len(result)}", "user_id": "synthetic"}
            if roll < 0.15:
                more["attribution"] = AUTOMATIC
            result.append(
                dict(do="observe", source=name, value=chance.choice(values[name]), more=more)
            )
        elif roll < 0.62:
            gone = {"availability": chance.choice(["unavailable", "unknown"])}
            result.append(dict(do="observe", source=name, value=None, more=gone))
        elif roll < 0.72 and commands:
            command, args = chance.choice(commands)
            result.append(dict(do="command", contract="night.sleep", command=command, args=args))
        elif roll < 0.95:
            result.append(dict(do="advance", seconds=chance.choice(waits)))
        else:
            result.append(dict(do="restart"))
    return result
