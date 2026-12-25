"""The branches that stay built in still answer exactly as in v1.3.0.

Their code did not change, but the core below them did. With the new switch off nothing
may differ. Two differences are wanted: the calendar proof of #327 has its own tests, and an
answer keeps its beginning over a restart (#346), which ``checked_since`` proves.
"""

import pytest

from tests.equivalence import branches as b
from tests.equivalence.harness import ROOT, checked_since, differences, original, run

CASES = {
    "lighting": (b.lighting, b.LIGHTING, [1, 6, 59, 299, 300, 301], ()),
    "movement": (b.movement, b.MOVEMENT, [1, 29, 119, 120, 121], ()),
    "media": (b.media, b.MEDIA, [1, 30, 89, 90, 300, 901], ()),
    "night": (b.night, b.NIGHT, [60, 899, 900, 2700, 3600, 21600], b.COMMANDS),
}


@pytest.fixture(scope="module", params=CASES)
def traces(request):
    build, values, waits, commands = CASES[request.param]
    config = build()
    watched = [row["contract_id"] for row in config["contracts"]]
    jobs = [
        {
            "start": b.START.isoformat(),
            "configs": [config],
            "watched": watched,
            "steps": rows,
        }
        for rows in [
            *([b.leaving()] if request.param == "movement" else []),
            *[b.steps(values, seed, waits, commands=commands) for seed in range(4)],
        ]
    ]
    before, after = run(original(), jobs), run(ROOT / "src", jobs)
    rows = zip(jobs, before, after, strict=True)
    after = [checked_since(job["steps"], old, new) for job, old, new in rows]
    return request.param, watched, before, after


def test_the_answers_equal_v130(traces):
    _, _, before, after = traces
    assert differences(before, after) == []


# Without these answers the comparison would compare very little.
REACHED = {
    "lighting": {
        "lamp.one": {"origin": {"automatic", "manual", None}, "value": {True, False, None}},
        "group.all": {"value": {"all", "none", "partial", None}},
        "room.living": {"value": {True, False, None}},
        "room.hall": {"value": {True, False, None}},
    },
    "movement": {
        "presence.hall": {"left": {True, False, None}},
        "activity.light": {"value": {True, False, None}},
    },
    "media": {
        "media.lead_device.fixture": {"value": {"appletv", "ps5", "pc", None}},
        "media.private_time.fixture": {"value": {True, False, None}},
    },
    "night": {
        "night.sleep": {"value": {"awake", "pre_sleep", "sleep", "waking"}},
        "night.today": {"value": {"holiday", "workday", None}},
        "night.window": {"value": {True, False, None}},
        "night.phase": {"main": {"day", "evening", None}},
    },
}


def test_the_sequences_reach_the_answers_that_matter(traces):
    name, _, before, _ = traces
    for contract_id, fields in REACHED[name].items():
        for field, wanted in fields.items():
            seen = {
                step["current"][contract_id]["fields"][field]["value"]
                for trace in before
                for step in trace
                if step["current"][contract_id]
            }
            assert wanted <= seen, (contract_id, field, wanted - seen)
