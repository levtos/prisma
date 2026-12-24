"""The bare formulas on many invented numbers, as text with every digit."""

import json
import math
import random
import sys

ORIGINAL = {
    "dew_point": ("temperature", "relative_humidity"),
    "absolute_humidity": ("temperature", "relative_humidity"),
    "apparent_temperature": ("temperature", "relative_humidity", "wind_speed"),
    "expected_radiation": (
        "sun_elevation",
        "sun_azimuth",
        "dni",
        "diffuse",
        "window_azimuth",
        "window_tilt",
    ),
}
TOOLS = {
    "dew_point": ("dew_point_float@1", "dew_point"),
    "absolute_humidity": ("absolute_humidity_float@1", "absolute_humidity"),
    "apparent_temperature": ("apparent_temperature_float@1", "apparent_temperature"),
    "expected_radiation": ("window_radiation_float@1", "radiation"),
}
RANGES = {
    "temperature": (-60, 80),
    "relative_humidity": (-5, 110),
    "wind_speed": (-1, 60),
    "sun_elevation": (-92, 92),
    "sun_azimuth": (-400, 800),
    "dni": (-10, 1400),
    "diffuse": (-10, 900),
    "window_azimuth": (0, 360),
    "window_tilt": (-1, 181),
}


# Far outside any weather, so that rounding to two digits hides no last bit.
WIDE = {"temperature": [(1e13, 1e14), (-256, -243.6)], "relative_humidity": [(99, 100)]}


def points(names, amount=20000):
    chance = random.Random("1.3.0")
    for index in range(amount):
        digits = index % 6
        if digits == 5:
            yield {n: chance.uniform(*chance.choice(WIDE.get(n, [RANGES[n]]))) for n in names}
            continue
        yield {
            name: chance.randint(*RANGES[name])
            if digits == 0
            else round(chance.uniform(*RANGES[name]), digits * 4)
            for name in names
        }


def original(name):
    from core_contracts import environment_formulas

    return getattr(environment_formulas, name)


def tool(name):
    from datetime import UTC, datetime

    from core_contracts import library
    from core_contracts.rules.toolbox import load_tool

    ref, output = TOOLS[name]
    loaded, now = load_tool(library.tools()[ref]), datetime(2026, 1, 1, tzinfo=UTC)

    def calculate(values):
        result = loaded.evaluate(values, {}, {}, now)
        if result["status"] != "valid":
            raise ValueError
        return result["outputs"][output]

    return calculate


def answers(calculate, names):
    for values in points(names):
        try:
            result = calculate(values)
            # Neither ever leaves the core: test_climate sends such a reading through both.
            yield repr(result) if math.isfinite(result) else "error"
        except ArithmeticError, ValueError:
            yield "error"


if __name__ == "__main__":
    choose = {"original": original, "tool": tool}[json.load(sys.stdin)[0]]
    print(json.dumps({name: list(answers(choose(name), n)) for name, n in ORIGINAL.items()}))
