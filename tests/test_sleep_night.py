"""One whole night as it went wrong on 22 December (#327), with invented values.

The other system needed no button: it saw the TV run at night and then stay off.
Prisma never saw the TV at all, because Home Assistant only assumes its state.
"""

import copy
from datetime import datetime, timedelta
from uuid import uuid4

import pytest

from core_contracts.adapters.ha import BridgeAdapter
from core_contracts.runtime import Runtime

from .conftest import activate
from .test_b22_p8 import regular_coverage
from .test_beta_sleep import configuration, fields, machine, observe

TV = "media_player.synthetic_tv"
OFF_LONG = dict(source="bedside", button="off_key", gesture="long")


def night(config, *, accept=True, wake="06:45"):
    """The published sleep flow; TV and holidays come from Home Assistant."""
    doc = configuration(config)
    doc["dependencies"].append(dict(dependency_id="dep.ha", kind="ha", monitor="internal"))
    sources = {row["source_id"]: row for row in doc["sources"]}
    bindings = {row["source_id"]: row for row in doc["bindings"]}
    for name in ("tv", "holiday_days"):
        row = sources["source." + name]
        for key in ("origin", "manual_structured_schema"):
            row.pop(key, None)
        row["dependency_id"] = "dep.ha"
    if accept:
        sources["source.tv"]["accept_assumed_state"] = True
    bindings["source.tv"].update(
        adapter=dict(kind="ha_state", ha_entity_id=TV),
        transform=dict(kind="type_cast", target="bool"),
    )
    sources["source.holiday_days"].update(
        calendar_coverage_months=12,
        freshness_selection=dict(
            kind="own", rule=dict(mode="periodic_ttl", interval_s=3600, future_tolerance_s=0)
        ),
    )
    bindings["source.holiday_days"]["adapter"] = dict(
        kind="ha_calendar",
        ha_entity_id="calendar.example",
        window=dict(timezone="Europe/Berlin", past_days=0, future_days=31),
        refresh_s=900,
        max_age_s=3600,
    )
    for profile in doc["contracts"][0]["parameters"]["wake_settings"]["profiles"].values():
        profile.update(wake_time=wake, minimum_sleep_minutes=None)
    return doc


def adapter(runtime):
    result = BridgeAdapter(runtime, None, "ws://unused", "synthetic")
    result.sequence = runtime.state.generation + 1
    result.contexts.set_epoch("epoch")
    return result


async def television(runtime, state, *, kind="live_change"):
    stamp = runtime.clock.now_utc().isoformat()
    binding = next(row for row in runtime.config.bindings if row.source_id == "source.tv")
    row = dict(
        state=state,
        attributes=dict(assumed_state=True),
        last_changed=stamp,
        last_reported=stamp,
        last_updated=stamp,
    )
    await runtime.submit(
        "observation",
        adapter(runtime).observation(binding, row, kind, {"time_fired": stamp}, runtime.config),
    )


async def press(runtime, command, arguments=None):
    """A press arrives through the bridge, exactly as from Home Assistant."""
    now = runtime.clock.now_utc()
    return await adapter(runtime).incoming_command(
        dict(
            kind="command_request",
            request_id=str(uuid4()),
            installation_id=runtime.installation_id,
            ha_epoch_id="epoch",
            issued_at=now.isoformat(),
            valid_until=(now + timedelta(seconds=30)).isoformat(),
            contract_id="fixture.sleep",
            command=command,
            arguments=arguments or {},
        )
    )


async def evening(runtime, config, **options):
    await activate(runtime, night(config, **options))
    now = runtime.clock.now_utc()
    window = dict(
        window_start=(now - timedelta(days=1)).isoformat(),
        window_end=(now + timedelta(days=32)).isoformat(),
        fetched_at=now.isoformat(),
        expires_at=(now + timedelta(days=2)).isoformat(),
        events=[],
    )
    for name, value in (
        ("pc", False),
        ("location", "home"),
        ("permission", False),
        ("local_date", now.date().isoformat()),
        ("appointments", window),
    ):
        await observe(runtime, name, value, kind="snapshot")
    await television(runtime, "off", kind="snapshot")
    data = {"calendar.example": {"events": regular_coverage(runtime, now + timedelta(days=1))}}
    await refresh_all(runtime, data, [])
    return data


async def refresh_all(runtime, data, seen):
    runtime.bridge, runtime.bridge_protocol_selected = "connected", 2
    while job := await runtime.submit("service_claim"):
        seen.append(fields(runtime)["wake_next_wake_start"]["status"])
        await runtime.submit(
            "service_complete",
            {"job_id": job["job_id"], "response": {"outcome": "completed", "data": data}},
        )


@pytest.mark.parametrize("accept", [True, False])
async def test_a_running_tv_at_night_starts_pre_sleep_only_if_its_assumption_counts(
    runtime, config, accept
):
    await evening(runtime, config, accept=accept)
    runtime.clock.advance(60)
    await television(runtime, "on")
    await observe(runtime, "permission", True)
    # Off is the night of 22 December: awake all along, without any reason to see.
    assert machine(runtime)["state"] == ("pre_sleep" if accept else "awake")
    runtime.clock.advance(600)
    await television(runtime, "off")
    runtime.clock.advance(2700 - 600)
    await runtime.submit("tick")
    assert machine(runtime)["state"] == ("sleep" if accept else "awake")


@pytest.mark.parametrize(
    "command,arguments,target",
    [
        ("confirm_sleep", None, "sleep"),
        ("start_pre_sleep", None, "pre_sleep"),
        ("button_gesture", OFF_LONG, "sleep"),
    ],
)
@pytest.mark.parametrize("reported", [True, False])
async def test_a_press_shortly_after_a_restart_counts(
    runtime, config, command, arguments, target, reported
):
    await evening(runtime, config)
    await runtime.stop()
    restarted = Runtime(runtime.store, runtime.clock, runtime.types)
    await restarted.start()
    try:
        runtime.clock.advance(1)
        if reported:
            await television(restarted, "off", kind="snapshot")
        else:
            # Home Assistant has not told the TV again; sleep needs no TV.
            assert machine(restarted)["state"] == "awake"
        assert (await press(restarted, command, arguments))["status"] == "accepted"
        assert machine(restarted)["state"] == target
        assert fields(restarted)["value"]["value"] == target
    finally:
        await restarted.stop()


async def test_the_wake_time_counts_while_the_holidays_are_asked_again(runtime, config):
    # 12:00 UTC is 13:00 in Berlin: the first refresh falls exactly on the wake time.
    data = await evening(runtime, config, wake="13:15")
    await press(runtime, "confirm_sleep")
    planned = datetime.fromisoformat(fields(runtime)["wake_next_wake_start"]["value"])
    assert planned - runtime.clock.now_utc() == timedelta(seconds=900)
    runtime.clock.advance(900)
    await runtime.submit("tick")
    jobs = runtime.state.tables["service_job"].values()
    assert any(job["status"] == "planned" for job in jobs)  # The refresh is under way …
    assert machine(runtime)["state"] == "waking"  # … and the alarm does not wait for it.
    before = copy.deepcopy(machine(runtime)["since_at"])
    seen = []
    await refresh_all(runtime, data, seen)
    assert set(seen) == {"valid"} and len(seen) > 12
    assert machine(runtime)["state"] == "waking" and machine(runtime)["since_at"] == before
