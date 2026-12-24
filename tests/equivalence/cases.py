"""Invented configurations and event sequences for the comparison with v1.3.0."""

import json
import random
from pathlib import Path

EXAMPLES = Path(__file__).parents[2] / "examples"


def template(type_id: str, version: int) -> dict:
    for file in sorted(EXAMPLES.glob("*.json")):
        rows = json.loads(file.read_text(encoding="utf-8"))
        for row in rows if isinstance(rows, list) else []:
            if (row.get("type_id"), row.get("type_version")) == (type_id, version):
                return row
    raise LookupError(type_id)


def source(name: str, kind: str, schema: dict, freshness: dict | None = None, **more) -> tuple:
    target = {"number": "number", "bool": "bool"}.get(schema["type"])
    cast = {"transform": {"kind": "type_cast", "target": target}} if target else {}
    return (
        {
            "source_id": "source." + name,
            "source_type": kind,
            "source_origin": "local",
            "freshness": freshness or {"mode": "event_stateful", "future_tolerance_s": 1},
            "dependency_id": "dep.test",
            "physical_source_key": "physical." + name,
            "value_schema": {"required": True, "physical_state": False, **schema},
            **more,
        },
        {
            "binding_id": "binding." + name,
            "source_id": "source." + name,
            "adapter": {"kind": "ha_state", "ha_entity_id": "sensor.example_" + name},
            **cast,
        },
    )


def contract(key: str, type_id: str, version: int, inputs: dict, **parameters) -> dict:
    return {
        "contract_id": key,
        "type_id": type_id,
        "type_version": version,
        "enabled": True,
        "inputs": [{"name": name, "ref": ref} for name, ref in inputs.items()],
        "parameters": parameters,
    }


def document(sources: list[tuple], definitions: list[dict], contracts: list[dict]) -> dict:
    return {
        "config_schema_version": 3,
        "fingerprint_version": 3,
        "dependencies": [{"dependency_id": "dep.test", "kind": "ha", "monitor": "internal"}],
        "sources": [row for row, _ in sources],
        "bindings": [row for _, row in sources],
        "definitions": definitions,
        "contracts": contracts,
        "catalogs": [],
    }


def held(type_id: str, schema: dict) -> dict:
    """A contract that bridges a short gap; its readers then see a held value."""
    field = {"required": True, "physical_state": False, **schema}
    return {
        "type_id": type_id,
        "type_version": 1,
        "language_version": 3,
        "display_name": "Überbrückt",
        "inputs": [{"name": "a", "schema": field}],
        "schema": {"fields": {"value": field}, "available_projection": ["value"]},
        "outputs": {
            "value": {
                "op": "temporal",
                "id": "bridge",
                "operation": "grace",
                "duration_s": 90,
                "args": [{"op": "input", "name": "a"}],
            }
        },
    }


# Ordinary values, edges of the formulas and values no sensor reports.
CLIMATE = {
    "temperature": (
        "°C",
        [20, 21.3, -0.0, 0, -10, 24.75, 35.123456789, -243.12, -243.6383, 1e16, -300],
    ),
    "relative_humidity": ("%", [50, 0, 100, 101, -3, 47.7, 0.1, 99.99999, 1e300]),
    "wind_speed": ("m/s", [1, 0, -2, 3.35, 12.0]),
    "sun_elevation": ("°", [30, 0, -20, 90, -90, 90.0001, 12.345678, 1e-9]),
    "sun_azimuth": ("°", [180, 540, -90, 0, 271.828182]),
    "dni": ("W/m²", [800, -1, 0, 612.4]),
    "diffuse": ("W/m²", [100, -5, 0, 77.7]),
}
ORIGIN = {"kind": "model", "provider": "example"}
RADIATION = ("sun_elevation", "sun_azimuth", "dni", "diffuse")


def climate() -> dict:
    slow = {"mode": "periodic_ttl", "interval_s": 300, "future_tolerance_s": 1}
    sources = []
    for name, (unit, _) in CLIMATE.items():
        more = {"value_origin": ORIGIN} if name == "wind_speed" else {}
        fresh = slow if name in ("relative_humidity", "dni") else None
        sources.append(source(name, "numeric", {"type": "number", "unit": unit}, fresh, **more))
    air = {"temperature": "source.temperature", "relative_humidity": "source.relative_humidity"}
    bridged = {**air, "temperature": "climate.bridged.value"}
    sun = {name: "source." + name for name in RADIATION}
    names = ("dew_point", "absolute_humidity", "apparent_temperature", "expected_radiation")
    return document(
        sources,
        [held("test.bridge", {"type": "number", "unit": "°C"})]
        + [template("climate." + name, 1) for name in names],
        [
            contract("climate.bridged", "test.bridge", 1, {"a": "source.temperature"}),
            contract("climate.dew", "climate.dew_point", 1, air),
            contract("climate.dew_bridged", "climate.dew_point", 1, bridged),
            contract("climate.water", "climate.absolute_humidity", 1, bridged),
            contract(
                "climate.feels",
                "climate.apparent_temperature",
                1,
                {**bridged, "wind_speed": "source.wind_speed"},
            ),
            contract(
                "climate.south",
                "climate.expected_radiation",
                1,
                sun,
                window_azimuth=180,
                window_tilt=90,
            ),
            contract(
                "climate.roof",
                "climate.expected_radiation",
                1,
                sun,
                window_azimuth=47.5,
                window_tilt=33.3,
            ),
        ],
    )


def sequence(
    values: dict[str, list], seed: int, length: int = 90, *, assumed: dict | None = None
) -> list[dict]:
    """Arrivals, repeats, gaps, waiting and restarts in one fixed random order."""
    chance = random.Random(seed)
    steps = [{"do": "observe", "source": name, "value": rows[0]} for name, rows in values.items()]
    for _ in range(length):
        name = chance.choice(list(values))
        roll = chance.random()
        if roll < 0.55:
            more: dict = {}
            if chance.random() < 0.3:
                more = {"observation_kind": "report"}
            if chance.random() < 0.6:
                more["attribution"] = {"kind": "known_automatic", "basis": "registered_context"}
            if name == "wind_speed":
                more["value_origin"] = ORIGIN
            steps.append(
                dict(do="observe", source=name, value=chance.choice(values[name]), more=more)
            )
        elif roll < 0.7:
            state = chance.choice(["unavailable", "unknown", "absent"])
            steps.append(dict(do="observe", source=name, value=None, more={"availability": state}))
        elif roll < 0.75:
            steps.append(
                dict(
                    do="observe",
                    source=name,
                    value=values[name][0],
                    more=assumed or {"assumed_state": True},
                )
            )
        elif roll < 0.95:
            steps.append(dict(do="advance", seconds=chance.choice([1, 45, 89, 90, 91, 301, 3600])))
        else:
            steps.append(dict(do="restart"))
    return steps


ACTIVITY = {
    "signal": [True, False],
    "location": ["home", "away", "parents", ""],
    "kind": ["workday", "weekend", "vacation", "holiday"],
}


def homeoffice() -> dict:
    slow = {"mode": "periodic_ttl", "interval_s": 300, "future_tolerance_s": 1}
    text = {"type": "text", "required": False}
    flag = {"type": "bool", "required": False}
    refs = {name: "source." + name for name in ACTIVITY}
    return document(
        [
            source("signal", "boolean", flag, slow),
            source("location", "text", text),
            source("kind", "text", text, slow),
        ],
        [held("test.bridge", text), template("activity.homeoffice", 1)],
        [
            contract("activity.bridged", "test.bridge", 1, {"a": "source.location"}),
            contract("activity.work", "activity.homeoffice", 1, refs),
            contract(
                "activity.work_bridged",
                "activity.homeoffice",
                1,
                {**refs, "location": "activity.bridged.value"},
            ),
        ],
    )
