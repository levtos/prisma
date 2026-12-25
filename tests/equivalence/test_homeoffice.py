"""Part of the branch „Arbeitslicht“: home office as a blueprint of three questions."""

import itertools

import pytest

from core_contracts import replacement
from tests.equivalence import cases
from tests.equivalence.harness import (
    ROOT,
    checked_since,
    differences,
    later,
    named,
    original,
    run,
    types,
)

IDS = ["activity.work", "activity.work_bridged"]


def every_combination():
    """Each input known, missing or never reported, against every state of the other two."""
    known = {"signal": True, "kind": "workday", "location": "home"}
    steps = [dict(do="observe", source=name, value=value) for name, value in known.items()]
    # At home until a moment ago: the bridged reader still says yes.
    gone = {"availability": "unavailable"}
    steps.append(dict(do="observe", source="location", value=None, more=gone))
    states = {name: [*values, None] for name, values in cases.ACTIVITY.items()}
    for values in itertools.product(*states.values()):
        for name, value in zip(states, values, strict=True):
            more = {"availability": "unavailable"} if value is None else {}
            steps.append(dict(do="observe", source=name, value=value, more=more))
    return steps


@pytest.fixture(scope="module")
def runs():
    fixed = cases.homeoffice()
    moved = replacement.replaced(fixed, set(IDS))
    back = replacement.returned(moved, set(IDS))
    random = [cases.sequence(cases.ACTIVITY, seed) for seed in range(6)]
    parts = [cases.sequence(cases.ACTIVITY, seed, 25) for seed in (11, 12, 13)]
    changing = [*parts[0], {"do": "activate", "config": 1}, *parts[1]]
    changing += [{"do": "activate", "config": 2}, *parts[2]]
    lists = [every_combination(), *random]

    def jobs(config, configs):
        rows = [{"configs": [config], "watched": IDS, "steps": steps} for steps in lists]
        return [*rows, {"configs": configs, "watched": IDS, "steps": changing}]

    stay = jobs(fixed, [fixed, later(fixed, "zwei"), later(fixed, "drei")])
    move = jobs(moved, [fixed, later(moved, "zwei"), later(back, "drei")])
    before = run(original(), stay)
    rows = zip([*lists, changing], before, run(ROOT / "src", move), strict=True)
    *after, changed = [checked_since(*row) for row in rows]
    before = [named(trace, types(fixed)) for trace in before]
    start = len(parts[0]) + 1
    end = start + 1 + len(parts[1])
    checked = named(changed[:start], types(fixed)) + named(changed[start:end], types(moved))
    checked += named(changed[end:], types(fixed))
    return before, [*[named(trace, types(moved)) for trace in after], checked]


def test_every_answer_equals_v130_also_while_moving_and_going_back(runs):
    assert differences(*runs) == []


def test_yes_no_bridged_and_open_answers_all_occur(runs):
    fields = [
        row["fields"]["value"]
        for trace in runs[0]
        for step in trace
        for row in step["current"].values()
        if row
    ]
    assert {(f["status"], f["value"]) for f in fields} >= {
        ("valid", True),
        ("valid", False),
        ("held", True),
        ("unknown", None),
    }
    # One known "no" is enough, whatever else is missing.
    assert any(f["value"] is False and len(f["evidence"]) == 1 for f in fields)
