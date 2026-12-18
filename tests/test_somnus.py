"""Synthetic acceptance of the combined P3 and sleep contract."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from core_contracts.declarative import Evaluation
from core_contracts.declarative_models import DeclarativeDefinition
from core_contracts.extensions.wake.operator import build_plan
from core_contracts.extensions.wake.registration import manual
from core_contracts.extensions.wake.settings import WakeSettings
from core_contracts.quality import ReasonCode, unknown
from core_contracts.runtime import Runtime

from .test_beta_sleep import (
    TEMPLATES,
    command,
    configuration,
    fields,
    machine,
    observe,
    ready,
    settings,
)
from .test_beta_wake import plan, valid


@pytest.mark.parametrize(
    "work,stamp,phase,expected",
    [
        (True, "22:59", "evening", False),
        (True, "23:00", "late_evening", True),
        (False, "23:59", "late_evening", False),
        (False, "00:00", "early_night", True),
        (False, "04:00", "early_morning", True),
        (True, "07:00", "forenoon", False),
    ],
)
def test_permission(work, stamp, phase, expected):
    now = datetime.fromisoformat("2032-04-04T" + stamp + ":00+02:00").astimezone(UTC)
    definition = DeclarativeDefinition.model_validate(TEMPLATES[-1])
    inputs = dict(
        phase=valid(phase),
        today_workday=valid(work),
        tomorrow_workday=valid(work),
        date=valid("2032-04-04"),
    )
    result = Evaluation(definition, inputs, now).evaluate(definition.outputs["value"])
    assert result.value is expected


def test_patterns_and_sick_leave():
    for original, expected in [
        ("*Urlaub*", ["*Urlaub*", "*Krank*"]),
        ("*X*", ["*X*"]),
        ([" A ", "a", "b"], ["A", "b"]),
        ([], []),
    ]:
        assert (
            WakeSettings.model_validate(
                {**settings(), "vacation_pattern": original}
            ).vacation_pattern
            == expected
        )
    now = datetime(2032, 4, 5, 0, tzinfo=UTC)
    event = dict(
        summary="Krank",
        all_day=True,
        key="x",
        start=(now - timedelta(hours=2)).isoformat(),
        end=(now + timedelta(days=2)).isoformat(),
    )
    result = plan(now, events=[event], capture=now)
    assert result["minimum_sleep_applied"].value
    assert not plan(now, events=[event], capture=now, vacation_pattern=[])[
        "minimum_sleep_applied"
    ].value


def test_manual_priority_unknown_calendar_and_dst():
    now = datetime(2032, 4, 4, 0, tzinfo=UTC)
    item = dict(date="2032-04-04", wake_time="03:00")
    assert (
        plan(now, exception=item, capture=now)["next_wake_start"].value
        == "2032-04-04T01:00:00+00:00"
    )
    absent = unknown(ReasonCode.INPUT_STALE, "calendar", now)
    result = build_plan(
        WakeSettings.model_validate(settings()), now, absent, absent, absent, absent, valid(item)
    )
    assert result["all"].status == "unknown"
    assert result["next_wake_start"].value == "2032-04-04T01:00:00+00:00"
    with pytest.raises(ValueError, match="nonexistent"):
        manual(dict(date="2033-03-27", wake_time="02:30"), None, now)
    with pytest.raises(ValueError, match="past"):
        manual(dict(date="2032-04-04", wake_time="01:59"), None, now)
    data, _ = manual(dict(date="2032-10-31", wake_time="02:30"), None, now)
    assert data["target_utc"] == "2032-10-31T00:30:00+00:00"


@pytest.mark.parametrize("delay", [0, 120])
async def test_gestures_cursor_and_restore(runtime, config, delay):
    await ready(runtime, config, wake_time="13:02")
    await command(runtime, "confirm_sleep")
    runtime.clock.advance(delay)
    await runtime.submit("tick")
    runtime.clock.advance(1)
    cursor = runtime.read_buttons(None)["cursor"]
    for gesture in ["long", "long", "short", "short", "double", "hold", "release"]:
        key = str(uuid4())
        args = dict(source="bedside", button="on_key", gesture=gesture)
        for _ in range(2):
            assert (await command(runtime, "button_gesture", key, args))["status"] == "accepted"
    rows = runtime.read_buttons(cursor)
    assert [r["gesture"] for r in rows["events"]] == [
        "long",
        "long",
        "short",
        "short",
        "double",
        "hold",
        "release",
    ]
    assert rows["events"][0]["wake_only"] and not rows["events"][1]["wake_only"]
    assert machine(runtime)["state"] == "awake"
    assert not runtime.read_buttons(rows["cursor"])["events"]
    assert not runtime.read_buttons(None)["events"]
    runtime.clock.advance(30)
    assert runtime.read_buttons(cursor)["status"] == "resync_required"
    await runtime.stop()
    restarted = Runtime(runtime.store, runtime.clock, runtime.types)
    await restarted.start()
    try:
        assert not restarted.read_buttons(None)["events"]
        assert restarted.read_buttons(cursor)["status"] == "resync_required"
    finally:
        await restarted.stop()


@pytest.mark.parametrize("signal", ["hot_water", "floor_door", "nintendo"])
async def test_fresh_only(runtime, config, signal):
    await ready(runtime, config, **{signal + "_enabled": True})
    await command(runtime, "confirm_sleep")
    runtime.clock.advance(1)
    on, off = ("open", "closed") if signal == "floor_door" else (True, False)
    await observe(runtime, signal, on, kind="snapshot")
    await observe(runtime, signal, off)
    await observe(runtime, signal, on, retained=True)
    assert machine(runtime)["state"] == "sleep"
    await observe(runtime, signal, off)
    await observe(runtime, signal, on)
    assert machine(runtime)["state"] == "awake"


async def test_focus_and_reentry(runtime, config):
    await ready(runtime, config)
    await command(runtime, "confirm_sleep")
    await observe(runtime, "tv", True)
    await observe(runtime, "permission", True)
    runtime.clock.advance(1)
    await command(runtime, "sleep_focus_on")
    assert machine(runtime)["state"] == "sleep"
    old = machine(runtime)["episode_id"]
    await command(runtime, "sleep_focus_off")
    assert machine(runtime)["state"] == "awake"
    runtime.clock.advance(1)
    await runtime.submit("tick")
    assert machine(runtime)["state"] == "pre_sleep" and machine(runtime)["episode_id"] != old


@pytest.mark.parametrize("late", [0, 3599, 3600])
async def test_catchup_and_waking_restore(runtime, config, late):
    await ready(runtime, config, wake_time="13:02")
    await command(runtime, "confirm_sleep")
    began = fields(runtime)["last_sleep_entered_at"]["value"]
    end = runtime.clock.now_utc() + timedelta(seconds=3720)
    runtime.clock.advance(120 + late)
    await runtime.submit("tick")
    if late == 3600:
        assert machine(runtime)["state"] == "sleep"
        assert machine(runtime)["missed_at"]
        return
    assert machine(runtime)["state"] == "waking"
    assert datetime.fromisoformat(machine(runtime)["deadline"]["at"]) == end
    since = fields(runtime)["since_at"]["value"]
    await runtime.stop()
    restarted = Runtime(runtime.store, runtime.clock, runtime.types)
    await restarted.start()
    try:
        assert fields(restarted)["since_at"]["value"] == since
        assert fields(restarted)["last_sleep_entered_at"]["value"] == began
    finally:
        await restarted.stop()


async def test_upgrade_waits_for_awake(runtime, config):
    from .conftest import activate

    data = configuration(config)
    data["definitions"][0]["type_version"] = 1
    data["contracts"][0]["type_version"] = 1
    await activate(runtime, data)
    await observe(runtime, "tv", True)
    await command(runtime, "confirm_sleep")
    await runtime.stop()
    restarted = Runtime(runtime.store, runtime.clock, runtime.types)
    await restarted.start()
    try:
        assert restarted.service_state()["sleep_upgrade"] == "waiting"
        restarted.clock.advance(1)
        await command(restarted, "sleep_focus_off")
        assert "sleep_upgrade" not in restarted.service_state()
        assert restarted.config.contracts[0].type_version == 2
        assert fields(restarted)["value"]["value"] == "awake"
    finally:
        await restarted.stop()


def test_candidate_identity_and_dst_permission():
    from datetime import date

    from core_contracts.extensions.wake.day import start_at
    from core_contracts.extensions.wake.operator import candidate_key

    now = datetime(2032, 4, 4, 0, tzinfo=UTC)
    assert (
        plan(now)["candidate_key"].value == plan(now, before_workday="22:00")["candidate_key"].value
    )
    keys = {
        candidate_key(day, at, source, identity)
        for day, at, source, identity in [
            ("2032-04-04", now, "manual", "a"),
            ("2032-04-05", now, "manual", "a"),
            ("2032-04-04", now, "manual", "b"),
            ("2032-04-04", now, "calendar", "a"),
            ("2032-04-04", now + timedelta(seconds=1), "manual", "a"),
        ]
    }
    assert len(keys) == 5
    assert start_at(date(2033, 3, 27), "02:30") == datetime(2033, 3, 27, 1, tzinfo=UTC)
    assert start_at(date(2032, 10, 31), "02:30") == datetime(2032, 10, 31, 0, 30, tzinfo=UTC)


async def test_settings_change_preserves_episode(runtime, config):
    from .conftest import activate

    await ready(runtime, config)
    await command(runtime, "confirm_sleep")
    old = machine(runtime)
    changed = configuration(config)
    changed["contracts"][0]["parameters"]["wake_settings"]["before_workday"] = "22:00"
    await activate(runtime, changed)
    assert machine(runtime)["episode_id"] == old["episode_id"]
    assert fields(runtime)["since_at"]["value"] == fields(runtime)["last_sleep_entered_at"]["value"]


async def test_read_gap_and_multiple_pages(runtime, config):
    await ready(runtime, config)
    start = runtime.read_buttons(None)["cursor"]
    epoch = runtime.state.epoch_id
    runtime.button_sequence = 256
    runtime.button_events = [
        dict(
            seq=i,
            stream_epoch=epoch,
            valid_until=(runtime.clock.now_utc() + timedelta(seconds=30)).isoformat(),
        )
        for i in range(1, 257)
    ]
    first = runtime.read_buttons(start)
    assert len(first["events"]) == 64
    assert runtime.read_buttons(first["cursor"])["events"][0]["seq"] == 65
    assert (
        await command(
            runtime, "button_gesture", args=dict(source="room", button="on_key", gesture="short")
        )
    )["status"] == "busy"
    runtime.button_events.pop(0)
    assert runtime.read_buttons(start)["status"] == "resync_required"
