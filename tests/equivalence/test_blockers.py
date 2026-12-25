"""Why nine branches of 1.3.0 stay built in: shown, not claimed.

Since 2.0.0b2 a blueprint reads and gives lists, objects and events, so the same rules can
be written as files; readable templates are shipped. Moving a contract without changing one
byte of its answer is more: an exact successor tracks the evidence of every value, and that
exists for plain values only. A failing test here means: look at that branch again.
"""

import pytest

from core_contracts import library
from core_contracts.rules.blueprint import compile_blueprint
from core_contracts.rules.replacements import BLUEPRINTS
from tests.equivalence import branches as b
from tests.equivalence.cases import template
from tests.equivalence.harness import original, run

OBJECTS = {
    "Ressourcen": [("resource.light", 1), ("resource.cover", 1)],
    "Gruppen": [("light.group", 1)],
    "Raumhelligkeit": [("room.dark", 1)],
    "Tagesphase": [("day.phase", 2)],
    "Kalender": [("day.context_at", 4)],
    "Schlaf": [("sleep.flow", 3)],
}
OTHERS = {"Flur": ("presence.hallway", 1), "Arbeitslicht": ("activity.work_light", 1)}
OTHERS |= {"Medien": ("media.lead_device", 3)}


def test_no_branch_is_both_replaced_and_explained():
    built_in = {key for keys in OBJECTS.values() for key in keys} | set(OTHERS.values())
    assert not built_in & BLUEPRINTS.keys()


@pytest.mark.parametrize("branch", OBJECTS)
def test_these_branches_take_or_give_objects(branch):
    for key in OBJECTS[branch]:
        model = template(*key)
        shapes = [i["schema"] for i in model["inputs"]] + [*model["schema"]["fields"].values()]
        assert "object" in {shape["type"] for shape in shapes}, key


@pytest.mark.parametrize("side", ["inputs:\n  signal: {type: ", "outputs:\n  value: {type: "])
def test_an_exact_successor_cannot_take_or_give_an_object(side):
    source = next(s for s in library.recipes() if "id: activity_homeoffice" in s)
    assert source.count(side + "boolean") == 1
    with pytest.raises(ValueError, match="evidence_unsupported"):
        compile_blueprint(source.replace(side + "boolean", side + "object"))


def answers(trace, contract_id, field):
    return [step["current"][contract_id]["fields"][field]["value"] for step in trace[1:]]


def test_the_hallway_needs_to_know_that_something_just_happened():
    """Same values at the same moments, once as an event and once as a mere report."""
    live = b.leaving()
    told = [
        {**step, "more": {"observation_kind": "report"}} if step["do"] == "observe" else step
        for step in live
    ]
    job = {"start": b.START.isoformat(), "configs": [b.movement()], "watched": ["presence.hall"]}
    first, second = run(original(), [{**job, "steps": live}, {**job, "steps": told}])
    assert answers(first, "presence.hall", "value") == answers(second, "presence.hall", "value")
    assert True in answers(first, "presence.hall", "left")
    assert set(answers(second, "presence.hall", "left")) == {None}


def test_the_work_light_needs_to_know_that_the_button_was_pressed_again():
    """The same value again: a press switches the light, a report does not."""
    start = [("location", "home"), ("sleep", "awake"), ("button", b.MOVEMENT["button"][0])]
    known = [dict(do="observe", source=name, value=value) for name, value in start]
    again = {**known[-1]}
    wait = {"do": "advance", "seconds": 5}
    job = {"start": b.START.isoformat(), "configs": [b.movement()], "watched": ["activity.light"]}
    pressed, told = run(
        original(),
        [
            {**job, "steps": [*known, wait, again]},
            {**job, "steps": [*known, wait, {**again, "more": {"observation_kind": "report"}}]},
        ],
    )
    assert answers(pressed, "activity.light", "value")[-2:] == [True, False]
    assert answers(told, "activity.light", "value")[-2:] == [True, True]


def test_the_leading_device_invents_a_name_for_every_session():
    """Two identical runs differ. A blueprint gives the same answer to the same question."""
    steps = [dict(do="observe", source="lead_device.appletv", value="playing")]
    contract_id = "media.lead_device.fixture"
    job = {"start": b.START.isoformat(), "configs": [b.media()], "watched": [contract_id]}
    first, second = run(original(), [{**job, "steps": steps}] * 2)
    names = [answers(trace, contract_id, "appletv_session_id")[-1] for trace in (first, second)]
    assert all(names) and names[0] != names[1]
    assert answers(first, contract_id, "appletv") == answers(second, contract_id, "appletv")
