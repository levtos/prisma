"""A calendar is asked again while its last proof still counts (#327, finding 2)."""

from datetime import datetime, timedelta

import pytest

from core_contracts.calendar_coverage import identity
from core_contracts.clock import berlin_zone
from core_contracts.model import checksum
from core_contracts.service_jobs import calendar_status

from .conftest import activate
from .test_alpha9_calendar import fetch
from .test_b22_p8 import holiday_config, regular_coverage, sweep

COVERAGE = "calendar_coverage:binding.a"


def answer(runtime):
    return runtime.snapshot()["contracts"]["fixture.echo"]["fields"]["value"]


def coverage(runtime):
    return calendar_status(runtime.state, runtime.config, runtime.clock.now_utc())[0]["coverage"]


async def covered(runtime, config):
    await activate(runtime, holiday_config(config))
    events = regular_coverage(runtime, runtime.clock.now_utc() + timedelta(days=1))
    await sweep(runtime, events)
    assert answer(runtime)["status"] == "valid"
    return {"calendar.example": {"events": events}}


async def refresh(runtime, data, seen):
    """Answer every planned request one by one, as Home Assistant does."""
    runtime.bridge, runtime.bridge_protocol_selected = "connected", 2
    for count in range(40):
        seen.append(answer(runtime)["status"])
        job = await runtime.submit("service_claim")
        if not job:
            return count
        seen.append(answer(runtime)["status"])
        await runtime.submit(
            "service_complete",
            {"job_id": job["job_id"], "response": {"outcome": "completed", "data": data}},
        )
    raise AssertionError("refresh did not finish")


async def test_the_answer_stays_while_the_calendar_is_asked_again(runtime, config):
    data = await covered(runtime, config)
    proof = runtime.state.tables["service_state"][COVERAGE]["expires_at"]
    seen = []
    for _ in range(3):
        runtime.clock.advance(900)
        await runtime.submit("tick")
        assert await refresh(runtime, data, seen) > 12  # One year in windows of 31 days.
    assert set(seen) == {"valid"}
    assert runtime.state.tables["service_state"][COVERAGE]["expires_at"] > proof


async def test_an_old_proof_is_never_renewed_by_asking(runtime, config):
    await covered(runtime, config)
    expires = datetime.fromisoformat(runtime.state.tables["service_state"][COVERAGE]["expires_at"])
    runtime.clock.advance(900)
    await runtime.submit("tick")
    # Home Assistant refuses: the proof keeps its own end and nothing longer.
    await fetch(runtime, outcome="failed")
    while (wait := (expires - runtime.clock.now_utc()).total_seconds()) > 1:
        runtime.clock.advance(min(300, wait - 1))
        await runtime.submit("tick")
        assert coverage(runtime)["covered"]
    runtime.clock.advance(1)
    await runtime.submit("tick")
    assert not coverage(runtime)["covered"]
    assert answer(runtime)["status"] == "unknown"


async def test_midnight_does_not_forget_the_calendar(runtime, config):
    data = await covered(runtime, config)
    seen = []
    while runtime.clock.now_utc().astimezone(berlin_zone()).hour != 0:
        runtime.clock.advance(900)
        await runtime.submit("tick")
        await refresh(runtime, data, seen)
    assert set(seen) == {"valid"}


async def test_a_new_day_never_uses_a_proof_of_other_settings(runtime, config):
    await covered(runtime, config)
    document = holiday_config(runtime.config.model_dump(mode="json", exclude_unset=True))
    document["sources"][0]["calendar_max_gap_months"] = 2
    await activate(runtime, document)
    assert not coverage(runtime)["covered"]
    assert answer(runtime)["status"] == "unknown"


def renamed(document):
    document["sources"][0]["display_name"] = "Anderer Name"
    document["bindings"][0]["display_name"] = "Noch ein Name"


def asked_more_often(document):
    document["bindings"][0]["adapter"]["refresh_s"] = 600


def other_contract(document):
    document["contracts"][0]["display_name"] = "Anderer Vertrag"


@pytest.mark.parametrize("change", [renamed, asked_more_often, other_contract])
async def test_saving_never_forgets_confirmed_calendar_data(runtime, config, change):
    """#345: every save made "Arbeitstag heute" unknown until the calendar had answered again."""
    data = await covered(runtime, config)
    published = []
    envelopes = runtime.state.publications
    before = set(envelopes)
    document = runtime.config.model_dump(mode="json", exclude_unset=True)
    change(document)
    await activate(runtime, document)
    assert coverage(runtime)["covered"]
    await refresh(runtime, data, published)
    assert set(published) == {"valid"}
    told = [
        row["fields"]["value"]["status"]
        for key, row in runtime.state.publications.items()
        if key not in before and row.get("contract_id") == "fixture.echo"
    ]
    assert set(told) <= {"valid"}


async def test_another_calendar_is_never_answered_with_the_old_one(runtime, config):
    await covered(runtime, config)
    document = runtime.config.model_dump(mode="json", exclude_unset=True)
    document["bindings"][0]["adapter"]["ha_entity_id"] = "calendar.other"
    await activate(runtime, document)
    assert not coverage(runtime)["covered"]
    assert answer(runtime)["status"] == "unknown"


async def test_an_update_keeps_the_proof_written_by_the_version_before(runtime, config):
    data = await covered(runtime, config)
    binding, source = runtime.config.bindings[0], runtime.config.sources[0]
    rows = runtime.state.tables["service_state"]
    rows[COVERAGE]["signature"] = identity(
        binding, source.calendar_coverage_months, source.calendar_max_gap_months, stored=True
    )
    document = {
        "binding": binding.model_dump(mode="json"),
        "source": source.model_dump(mode="json"),
    }
    rows["calendar:binding.a"]["evidence_key"] = checksum(document)
    seen = []
    # Across midnight both rows are written anew.
    while runtime.clock.now_utc().astimezone(berlin_zone()).hour != 1:
        runtime.clock.advance(900)
        await runtime.submit("tick")
        await refresh(runtime, data, seen)
    assert set(seen) == {"valid"}
