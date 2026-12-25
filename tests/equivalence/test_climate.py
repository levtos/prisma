"""Branch „Rechner“: four formulas as blueprint and tool."""

import pytest

from core_contracts import replacement
from tests.equivalence import cases, digits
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

IDS = ["climate.dew", "climate.dew_bridged", "climate.water", "climate.feels"]
IDS += ["climate.south", "climate.roof"]


@pytest.fixture(scope="module")
def traces():
    fixed = cases.climate()
    moved = replacement.replaced(fixed, set(IDS))
    steps = [cases.sequence({k: v for k, (_, v) in cases.CLIMATE.items()}, n) for n in range(6)]
    jobs = lambda config: [  # noqa: E731
        {"configs": [config], "watched": [*IDS, "climate.bridged"], "steps": rows} for rows in steps
    ]
    before = run(original(), jobs(fixed))

    def today(config):
        rows = zip(steps, before, run(ROOT / "src", jobs(config)), strict=True)
        return [named(checked_since(*row), types(config)) for row in rows]

    results = {"fixed": today(fixed), "blueprint": today(moved)}
    return {"original": [named(t, types(fixed)) for t in before], **results}


@pytest.mark.parametrize("candidate", ["fixed", "blueprint"])
def test_every_answer_equals_v130(traces, candidate):
    found = [
        row
        for before, after in zip(traces["original"], traces[candidate], strict=True)
        for row in differences(before, after)
    ]
    assert found == []


def test_the_sequences_reach_what_they_are_meant_to_compare(traces):
    fields = [
        row["fields"]["value"]
        for trace in traces["original"]
        for step in trace
        for key, row in step["current"].items()
        if key in IDS and row
    ]
    assert {f["status"] for f in fields} == {"valid", "held", "unknown"}
    codes = {reason["code"] for f in fields for reason in f["reasons"]}
    assert {"evaluation_error", "input_stale", "source_transition_grace"} <= codes
    assert any(f.get("input_origins") for f in fields)
    reached = {
        key
        for trace in traces["original"]
        for step in trace
        for key, row in step["current"].items()
        if row and row["available"]
    }
    assert set(IDS) <= reached
    assert any(f.get("attribution") for f in fields)


def test_every_digit_of_the_formulas_equals_v130():
    before = run(original(), ["original"], ROOT / "tests/equivalence/digits.py")
    after = run(ROOT / "src", ["tool"], ROOT / "tests/equivalence/digits.py")
    assert {name: len(rows) for name, rows in before.items()} == dict.fromkeys(
        digits.ORIGINAL, 20000
    )
    assert before == after
    # Night, impossible geometry and ordinary values all occur.
    assert {"0.0", "error"} < set(before["expected_radiation"])


def test_with_the_new_switch_on_both_still_agree():
    """v1.3.0 has no such switch, so here today's built-in branch is the reference."""
    fixed = cases.climate()
    for row in fixed["sources"]:
        row["accept_assumed_state"] = True
    moved = replacement.replaced(fixed, set(IDS))
    values = {k: v for k, (_, v) in cases.CLIMATE.items()}
    accepted = {"assumed_state": True, "assumed_accepted": True}
    steps = [cases.sequence(values, seed, assumed=accepted) for seed in (21, 22)]
    results = [
        [
            named(trace, types(config))
            for trace in run(
                ROOT / "src", [{"configs": [config], "watched": IDS, "steps": s} for s in steps]
            )
        ]
        for config in (fixed, moved)
    ]
    assert differences(*results) == []
    assert any(step["more"] == accepted for step in steps[0] if "more" in step)


def test_moving_and_the_way_back_equal_a_run_that_never_moved():
    fixed = cases.climate()
    moved = replacement.replaced(fixed, set(IDS))
    back = replacement.returned(moved, set(IDS))
    assert back["contracts"] == fixed["contracts"]
    values = {k: v for k, (_, v) in cases.CLIMATE.items()}
    parts = [cases.sequence(values, seed, 25) for seed in (11, 12, 13)]
    steps = parts[0] + [{"do": "activate", "config": 1}] + parts[1]
    steps += [{"do": "activate", "config": 2}] + parts[2]
    job = {"watched": IDS, "steps": steps}
    stay = [fixed, later(fixed, "zwei"), later(fixed, "drei")]
    move = [fixed, later(moved, "zwei"), later(back, "drei")]
    before = run(original(), [{**job, "configs": stay}])[0]
    after = run(ROOT / "src", [{**job, "configs": move}])[0]
    middle = slice(len(parts[0]) + 1, len(parts[0]) + 2 + len(parts[1]))
    names = types(fixed)
    checked = named(after[: middle.start], names) + named(after[middle], types(moved))
    checked += named(after[middle.stop :], names)
    assert differences(named(before, names), checked) == []


def test_a_result_without_an_end_is_published_as_the_same_error():
    """The old formula says "inf", the tool refuses it. The core publishes neither."""
    fixed = cases.climate()
    moved = replacement.replaced(fixed, {"climate.feels"})
    readings = [("wind_speed", 1.0), ("relative_humidity", 99.9), ("temperature", -243.6383)]
    steps = [
        dict(
            do="observe",
            source=name,
            value=value,
            more={"value_origin": cases.ORIGIN} if name == "wind_speed" else {},
        )
        for name, value in [*readings, ("temperature", 20)]
    ]
    job = {"watched": ["climate.feels"], "steps": steps}
    before = named(run(original(), [{**job, "configs": [fixed]}])[0], types(fixed))
    after = named(run(ROOT / "src", [{**job, "configs": [moved]}])[0], types(moved))
    assert differences(before, after) == []
    field = before[3]["current"]["climate.feels"]["fields"]["value"]
    assert [reason["code"] for reason in field["reasons"]] == ["evaluation_error"]
