"""Lastenheft §10: one new variant for each of the 17 issues solvable as an extension.

Each variant arrives only as files: a tool of its own and a blueprint that uses it. It answers,
explains itself, moves to a second version and is rolled back again. No
variant names a real device, title or person.
"""

import json
from unittest.mock import patch

import pytest

from core_contracts import library
from core_contracts.blueprint_changes import HUMAN, execute
from core_contracts.rules import toolbox
from core_contracts.rules.document import parse_blueprint
from core_contracts.rules.toolbox import instant
from core_contracts.runtime import Runtime
from core_contracts.testing.contract_types import type_registry
from tests.conftest import activate
from tests.test_toolbox_matrix import answer, observe, switch, wire_sources

NOW = "2030-01-01T12:00:00Z"
LIMITS = {"minimum": -1_000_000, "maximum": 1_000_000}


def words(diagnosis="Ergebnis bereit."):
    return {
        "name": "Neue Variante",
        "description": "Eine Variante nur aus Dateien.",
        "help": "Wähle die Quellen.",
        "diagnosis": diagnosis,
        "unavailable": "Prüfe die Quellen.",
    }


def port(kind, **extra):
    return {"type": kind, "label": "Wert", "help": "Ein Wert dieser Variante.", **extra}


# The shipped tool of each category supplies the fixed connections of that category.
SHAPES = {
    "aggregate": "all_closed@1",
    "calendar": "occasions@1",
    "data_list": "code_names@1",
    "lookup": "heating_curve@1",
    "pattern": "double_press@1",
    "selection": "priority_choice@1",
    "state_machine": "open_door@1",
    "timer": "min_duration@1",
    "transform": "minutes_to_seconds@1",
}


def tool(issue, category, types, spec, cases):
    """A tool of its own as a file; ``types`` changes the value types of the shape."""
    name = f"own_{issue}"
    shape = parse_blueprint(library.tools()[SHAPES[category]])

    def ports(part):
        return {
            key: {**value, "type": types.get(key, value["type"])}
            for key, value in shape[part].items()
        }

    document = {
        "kind": "tool",
        "category": category,
        "id": name,
        "interface": 1,
        "version": 1,
        "origin": "local",
        "text": words(),
        "inputs": ports("inputs"),
        "settings": {},
        "outputs": ports("outputs"),
        "requires": {"tool": 1},
        "cost": "small",
        "spec": spec,
        "tests": {"cases": [{"now": NOW, **c} for c in cases]},
    }
    for value in document["outputs"].values():
        value.pop("unit", None)
    for value in document["inputs"].values():
        value.pop("unit", None)
    complete(document)
    return {f"{name}@1": json.dumps(document)}


def complete(document):
    """Fill in the outputs a case does not care about; every stated value stays binding."""
    with patch.object(toolbox.Tool, "examples", lambda self: []):
        engine = toolbox.load_tool(json.dumps(document))
    states = {}
    for row in document["tests"]["cases"]:
        state = states.get(row.get("after"), {})
        got = engine.evaluate(row.get("input", {}), {}, state, instant(row["now"]))
        states[row["case"]] = got["state"]
        expected = {"status": got["status"]}
        if got["reason"]:
            expected["reason"] = got["reason"]
        if got["status"] == "valid":
            expected |= got["outputs"]
        for key, value in row["expect"].items():
            if value is not None and expected.get(key) != value:
                expected[key] = value
        row["expect"] = expected


def case(name, expect, **rest):
    return {"case": name, "expect": expect, **rest}


def valid(**values):
    return {"status": "valid", **values}


def blueprint(issue, version, inputs, outputs, steps, tests, requires):
    def shaped(kind, **extra):
        limits = LIMITS if kind in ("number", "integer") else {}
        return port(kind, **limits, **extra)

    defaults, cases = tests
    return json.dumps(
        {
            "kind": "contract_blueprint",
            "id": f"variant_{issue}",
            "version": version,
            "interface": 1,
            "origin": "local",
            "text": words("Ergebnis: {result}."),
            "inputs": {
                key: shaped(kind.rstrip("?"), required=not kind.endswith("?"), quality="valid")
                for key, kind in inputs.items()
            },
            "settings": {},
            "outputs": {key: shaped(kind) for key, kind in outputs.items()},
            "requires": requires,
            "cost": "small",
            "compute": {
                "missing": {"status": "unknown", "reason": "input_unavailable"},
                "guards": [],
                "steps": steps,
                "return": list(outputs),
            },
            "state": {},
            "schedule": {"on": ["input_change", "settings_change", "start_up"]},
            "tests": {"defaults": defaults, "cases": [{"now": NOW, **c} for c in cases]},
        }
    )


def step(issue, take, **wiring):
    return {"use": f"own_{issue}@1", "take": take, "with": wiring}


def seen(at, **values):
    """One arrival: seconds to wait before it, then the reported values."""
    return at, values


def event(number, name, at="2026-01-01T12:00:00Z"):
    # The number arrives last: it is what makes the report a new event.
    return seen(1, event_name=name, event_at=at, event_id=number)


def refused(**inputs):
    return case("refused", {"status": None}, input=inputs)


def choice(issue, order, **options):
    """A source choice: the first named source that reports wins."""
    first, second = order
    both = [{"id": second, "value": "zwei"}, {"id": first, "value": "eins"}]
    return tool(
        issue,
        "selection",
        {"value": "text"},
        {"strategy": "first", "order": order, **options},
        [
            case("preferred", {"value": "eins", "source": first}, input={"candidates": both}),
            case("fallback", {"value": "zwei", "source": second}, input={"candidates": both[:1]}),
            refused(candidates=[]),
        ],
    )


def mapping(issue, pairs, default):
    (first, one), (second, two) = list(pairs.items())[:2]
    return tool(
        issue,
        "transform",
        {"value": "text"},
        {"mapping": pairs, "default": default},
        [
            case("first", {"value": one}, input={"value": first}),
            case("second", {"value": two}, input={"value": second}),
            case("other", {"value": default}, input={"value": "etwas anderes"}),
            refused(),
        ],
    )


def table(issue, points, match, checks):
    return tool(
        issue,
        "lookup",
        {},
        {"points": points, "match": match},
        [
            *(case(f"point_{n}", {"y": y}, input={"x": x}) for n, (x, y) in enumerate(checks)),
            refused(),
        ],
    )


def aggregate(issue, op, members, expected):
    shown = [{"id": f"m{n}", "value": value} for n, value in enumerate(members)]
    return tool(
        issue,
        "aggregate",
        {} if op in ("all", "any") else {"result": "number"},
        {"op": op},
        [
            case("shown", {"result": expected, "known": len(shown)}, input={"members": shown}),
            case("again", {"result": expected}, input={"members": shown}),
            refused(),
        ],
    )


def machine(issue, states, moves, checks):
    rows = [
        case(f"case_{n}", {"state": state}, input={"open": on})
        for n, (on, state) in enumerate(checks)
    ]
    rows[-1]["after"] = "case_1"
    return tool(
        issue,
        "state_machine",
        {},
        {"states": states, "initial": states[0], "moves": moves},
        [*rows, refused()],
    )


def sequence(issue, events, within_s):
    def given(number, name):
        return {"event": {"id": number, "name": name}}

    return tool(
        issue,
        "pattern",
        {},
        {"events": events, "within_s": within_s},
        [
            case("start", {"matched": False}, input=given(1, events[0])),
            case("other", {"matched": False}, input=given(2, "other"), after="start"),
            refused(event="nothing"),
        ],
    )


EVENT_INPUTS = {"event_id": "integer", "event_name": "text", "event_at": "instant"}
EVENT_DEFAULTS = {"event_id": 1, "event_name": "other", "event_at": NOW}
EVENT_WIRING = {"event": {"id": "event_id", "name": "event_name", "at": "event_at"}}


def missing(name):
    return case("missing", {"status": "unknown", "reason": "input_unavailable"}, input={name: None})


def variant(issue, own, inputs, outputs, steps, defaults, cases, seen_values, expected):
    return {
        "issue": issue,
        "tools": own,
        "inputs": inputs,
        "outputs": outputs,
        "steps": steps,
        "defaults": defaults,
        "cases": cases,
        "seen": seen_values,
        "expected": expected,
    }


def simple(issue, own, inputs, output, steps, typical, checks, last):
    """A variant with one result: typical inputs, two checked answers and a gap."""
    defaults = dict(typical)
    name = next(iter(inputs))
    cases = [
        case("typical", valid(result=checks[0]), input={}),
        case("second", valid(result=checks[1][1]), input=checks[1][0]),
        missing(name),
    ]
    return variant(issue, own, inputs, {"result": output}, steps, defaults, cases, *last)


def event_variant(issue, events, within_s, names, expected):
    cases = [
        case("start", valid(result=False), input={"event_name": events[0]}),
        case("other", valid(result=False)),
        missing("event_name"),
    ]
    return variant(
        issue,
        sequence(issue, events, within_s),
        EVENT_INPUTS,
        {"result": "boolean"},
        {"result": step(issue, "matched", **EVENT_WIRING)},
        EVENT_DEFAULTS,
        cases,
        [event(number, name) for number, name in enumerate(names, 1)],
        expected,
    )


VARIANTS = [
    # A stable key for titles that arrive in different spellings.
    simple(
        "259",
        mapping("259", {"Folge 1 HD": "folge-1", "Folge 2 HD": "folge-2"}, "unbekannt"),
        {"title": "text"},
        "text",
        {"result": step("259", "value", value="title")},
        {"title": "Folge 1 HD"},
        ["folge-1", ({"title": "Folge 2 HD"}, "folge-2")],
        ([seen(0, title="Folge 2 HD")], "folge-2"),
    ),
    # A year table and a formula for the lowest sun elevation that still counts.
    simple(
        "266",
        table("266", [[1, -5], [172, 20], [366, -5]], "linear", [(1, -5), (172, 20), (366, -5)]),
        {"day_of_year": "number"},
        "number",
        {
            "base": step("266", "y", x="day_of_year"),
            "result": {"expr": "round(base + 1.5, 1)"},
        },
        {"day_of_year": 172},
        [21.5, ({"day_of_year": 1}, -3.5)],
        ([seen(0, day_of_year=366)], -3.5),
    ),
    # A further title source that only counts when the preferred one is silent.
    variant(
        "268",
        choice("268", ["katalog", "geraet"]),
        {"katalog": "text?", "geraet": "text?"},
        {"result": "text"},
        {"result": step("268", "value", candidates=["katalog", "geraet"])},
        {"katalog": "Katalogtitel", "geraet": "Gerätetitel"},
        [
            case("preferred", valid(result="Katalogtitel")),
            case("fallback", valid(result="Gerätetitel"), input={"katalog": None}),
            case(
                "empty",
                {"status": "unknown", "reason": "too_few"},
                input={"katalog": None, "geraet": None},
            ),
        ],
        [seen(0, geraet="Gerätetitel"), seen(0, katalog="Katalogtitel")],
        "Katalogtitel",
    ),
    # A room counts as dark below another pair of limits.
    simple(
        "275",
        tool(
            "275",
            "timer",
            {"value": "number"},
            {"mode": "hysteresis", "on_above": 60, "off_below": 30},
            [
                case("bright", {"active": True}, input={"value": 80}),
                case("dim", {"active": False}, input={"value": 10}, after="bright"),
                refused(),
            ],
        ),
        {"lux": "number"},
        "boolean",
        {
            "bright": step("275", "active", value="lux"),
            "result": {"expr": "not bright"},
        },
        {"lux": 10},
        [True, ({"lux": 80}, False)],
        ([seen(0, lux=80), seen(1, lux=12)], True),
    ),
    # Any lamp of a group, each with its own quality.
    variant(
        "276",
        aggregate("276", "any", [True, False], True),
        {"links": "boolean?", "rechts": "boolean?", "oben": "boolean?"},
        {"result": "boolean"},
        {"result": step("276", "result", members=["links", "rechts", "oben"])},
        {"links": False, "rechts": False, "oben": False},
        [
            case("dark", valid(result=False)),
            case("one", valid(result=True), input={"oben": True}),
            case("gap", {"status": "unknown", "reason": "member_missing"}, input={"oben": None}),
        ],
        [seen(0, links=False, rechts=True, oben=False)],
        True,
    ),
    # A cover position read as closed, partly open or open.
    simple(
        "277",
        table("277", [[0, 0], [5, 50], [95, 100]], "step", [(0, 0), (40, 50), (95, 100)]),
        {"position": "number"},
        "number",
        {"result": step("277", "y", x="position")},
        {"position": 40},
        [50, ({"position": 0}, 0)],
        ([seen(0, position=95)], 100),
    ),
    # Door first, then movement: someone came in.
    event_variant("278", ["door", "motion"], 30, ["door", "motion"], True),
    # Player words read as pause or running.
    simple(
        "279",
        mapping("279", {"paused": "pause", "playing": "läuft"}, "aus"),
        {"player": "text"},
        "text",
        {"result": step("279", "value", value="player")},
        {"player": "paused"},
        ["pause", ({"player": "playing"}, "läuft")],
        ([seen(0, player="paused")], "pause"),
    ),
    # A new occasion on a fixed day.
    simple(
        "280",
        tool(
            "280",
            "calendar",
            {},
            {"fixed": [{"name": "Testfest", "month": 6, "day": 1}]},
            [
                case("feast", {"count": 1}, input={"calendars": [], "date": "2030-06-01"}),
                case("before", {"count": 0}, input={"calendars": [], "date": "2030-05-31"}),
                refused(date="kein Tag"),
            ],
        ),
        {"day": "text"},
        "text",
        {"result": step("280", "occasions", calendars=[], date="day")},
        {"day": "2030-06-01"},
        ["Testfest", ({"day": "2030-06-02"}, "")],
        ([seen(0, day="2031-06-01")], "Testfest"),
    ),
    # Three presses in a row instead of two.
    event_variant("281", ["press", "press", "press"], 10, ["press", "press", "press"], True),
    # The simulation window of a day, by the minute.
    simple(
        "282",
        table(
            "282",
            [[0, 0], [1080, 1], [1320, 0]],
            "step",
            [(0, 0), (1100, 1), (1320, 0)],
        ),
        {"minute": "number"},
        "number",
        {"result": step("282", "y", x="minute")},
        {"minute": 1100},
        [1, ({"minute": 600}, 0)],
        ([seen(0, minute=1200)], 1),
    ),
    # Working at home while the computer is docked.
    simple(
        "283",
        machine(
            "283",
            ["free", "working"],
            [
                {"from": "free", "to": "working", "when": "open", "cause": "docked"},
                {"from": "working", "to": "free", "when": "not open", "cause": "left"},
            ],
            [(False, "free"), (True, "working"), (False, "free")],
        ),
        {"docked": "boolean"},
        "text",
        {"result": step("283", "state", open="docked")},
        {"docked": True},
        ["working", ({"docked": False}, "free")],
        ([seen(0, docked=True)], "working"),
    ),
    # Which player leads when two report at once.
    variant(
        "285",
        choice("285", ["konsole", "fernseher"]),
        {"konsole": "text?", "fernseher": "text?"},
        {"result": "text"},
        {"result": step("285", "value", candidates=["konsole", "fernseher"])},
        {"konsole": "spielt", "fernseher": "sendet"},
        [
            case("console", valid(result="spielt")),
            case("television", valid(result="sendet"), input={"konsole": None}),
            case(
                "silent",
                {"status": "unknown", "reason": "too_few"},
                input={"konsole": None, "fernseher": None},
            ),
        ],
        [seen(0, fernseher="sendet"), seen(0, konsole="spielt")],
        "spielt",
    ),
    # Asleep after ten quiet minutes in bed, by a deadline of its own.
    simple(
        "286",
        machine(
            "286",
            ["awake", "settling", "asleep"],
            [
                {"from": "awake", "to": "settling", "when": "open", "cause": "bed"},
                {"from": "settling", "to": "awake", "when": "not open", "cause": "up"},
                {
                    "from": "settling",
                    "to": "asleep",
                    "when": "open",
                    "cause": "quiet",
                    "after_s": 600,
                },
                {"from": "asleep", "to": "awake", "when": "not open", "cause": "up"},
            ],
            [(False, "awake"), (True, "settling"), (False, "awake")],
        ),
        {"in_bed": "boolean"},
        "text",
        {"result": step("286", "state", open="in_bed")},
        {"in_bed": True},
        ["settling", ({"in_bed": False}, "awake")],
        ([seen(0, in_bed=True), seen(601)], "asleep"),
    ),
    # How many windows are open, and how many of them are known.
    variant(
        "288",
        aggregate("288", "count", [True, True], 2),
        {"kueche": "boolean?", "bad": "boolean?"},
        {"result": "number", "known": "number"},
        {
            "result": step("288", "result", members=["kueche", "bad"]),
            "known": step("288", "known", members=["kueche", "bad"]),
        },
        {"kueche": True, "bad": True},
        [
            case("both", valid(result=2, known=2)),
            case("one", valid(result=1, known=2), input={"bad": False}),
            case("none", valid(result=0, known=2), input={"kueche": False, "bad": False}),
            case("gap", {"status": "unknown", "reason": "low_coverage"}, input={"bad": None}),
        ],
        [seen(0, kueche=True, bad=False)],
        1,
    ),
    # The computer counts as running only after two steady minutes, also after a restart.
    simple(
        "290",
        tool(
            "290",
            "timer",
            {},
            {"mode": "min_duration", "seconds": 120},
            [
                case("start", {"active": False}, input={"value": True}),
                case("off", {"active": False}, input={"value": False}, after="start"),
                refused(),
            ],
        ),
        {"computer": "boolean"},
        "boolean",
        {"result": step("290", "active", value="computer")},
        {"computer": False},
        [False, ({"computer": True}, False)],
        ([seen(0, computer=True), seen(121)], True),
    ),
    # Six kinds of days from a list of its own.
    simple(
        "297",
        tool(
            "297",
            "data_list",
            {},
            {
                "entries": [
                    {"key": key, "value": value}
                    for key, value in (
                        ("werktag", "Arbeit"),
                        ("freitag", "Ausklang"),
                        ("samstag", "Frei"),
                        ("sonntag", "Ruhe"),
                        ("feiertag", "Fest"),
                        ("urlaub", "Urlaub"),
                    )
                ]
            },
            [
                *(
                    case(key, {"value": value}, input={"key": key})
                    for key, value in (("werktag", "Arbeit"), ("urlaub", "Urlaub"))
                ),
                refused(),
            ],
        ),
        {"kind": "text"},
        "text",
        {"result": step("297", "value", key="kind")},
        {"kind": "werktag"},
        ["Arbeit", ({"kind": "sonntag"}, "Ruhe")],
        ([seen(0, kind="urlaub")], "Urlaub"),
    ),
]


async def arrive(runtime, roles, arrivals):
    for wait, values in arrivals:
        if wait:
            runtime.clock.advance(wait)
            await runtime.submit("tick")
        await observe(runtime, roles, values)


def test_every_extension_issue_of_the_requirements_has_a_variant():
    assert [row["issue"] for row in VARIANTS] == (
        "259 266 268 275 276 277 278 279 280 281 282 283 285 286 288 290 297".split()
    )


@pytest.mark.parametrize("row", VARIANTS, ids=lambda row: row["issue"])
async def test_variant_arrives_as_files_explains_itself_and_leaves(runtime, config, row):
    issue = row["issue"]

    def version(number):
        return blueprint(
            issue,
            number,
            row["inputs"],
            row["outputs"],
            row["steps"],
            (row["defaults"], row["cases"]),
            {"formula": 1, "tool": 1},
        )

    async def explained_at(number):
        explained = await execute(runtime, "explain", {"target": "demo.first"}, HUMAN)
        assert explained["binding"]["target"] == f"variant_{issue}@{number}"
        assert explained["binding"]["inputs"] == roles
        return explained["trace"]

    roles = wire_sources(config, version(1))
    await activate(runtime, config)
    chosen = {"contract_id": "demo.first", "inputs": roles, "settings": {}}
    await switch(runtime, {"source": version(1), "tools": row["tools"], "bindings": [chosen]})
    await arrive(runtime, roles, row["seen"])
    assert answer(runtime, field="result") == row["expected"]
    trace = await explained_at(1)
    assert trace["result"]["status"] == "valid" and set(trace["inputs"]) <= set(roles)

    if issue == "290":
        # The same store, a new process: the answer returns with the next report.
        await runtime.stop()
        runtime = Runtime(runtime.store, runtime.clock, type_registry())
        await runtime.start()
        runtime.clock.advance(1)
        await runtime.submit("tick")
        await arrive(runtime, roles, row["seen"])
        assert answer(runtime, field="result") == row["expected"]

    await switch(runtime, {"source": version(2), "tools": row["tools"], "bindings": [chosen]})
    await explained_at(2)
    await switch(runtime, {"source": version(1), "bindings": [chosen]}, "rollback")
    await arrive(runtime, roles, row["seen"][-1:])
    await explained_at(1)
    if issue == "290":
        await runtime.stop()
