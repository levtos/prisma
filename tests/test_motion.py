from datetime import UTC, datetime, timedelta
from types import SimpleNamespace as NS

from core_contracts.motion import hallway, homeoffice, stream, work_light

from .test_beta_wake import valid


def setup():
    ctx = NS(node={}, state=NS(epoch_id="x"), contract=NS(contract_id="test.hall"), event=None)
    return NS(
        now=datetime(2028, 1, 1, tzinfo=UTC),
        context=ctx,
        inputs={k: valid(False) for k in ("door", "motion", "arrival")},
    )


def edge(ev, name, value, delay=1):
    ev.now += timedelta(seconds=delay)
    ref = ev.now.isoformat()
    ev.context.event = NS(
        observation_kind="live_change", ha_restored=False, reference=ref, ha_time_fired=ev.now
    )
    ev.inputs[name] = valid(value).model_copy(update={"evidence": (ref,)})


def test_door():
    ev = setup()
    hallway(ev)
    for k, v in [("motion", True), ("door", True), ("motion", False)]:
        edge(ev, k, v)
        hallway(ev)
    rows = stream(ev.context.node, "x", "x:0", ev.now)
    assert [r["active"] for r in rows["events"]] == [True, False]
    assert not stream(ev.context.node, "x", rows["cursor"], ev.now)["events"]
    ev.now += timedelta(seconds=130)
    ev.context.event = None
    assert "left" not in hallway(ev)
    assert stream(ev.context.node, "x", "x:0", ev.now)["status"] == "resync_required"
    edge(ev, "door", False)
    hallway(ev)
    ev.context.event = None
    ev.now += timedelta(seconds=119)
    assert "left" not in hallway(ev)
    ev.now += timedelta(seconds=1)
    assert hallway(ev)["left"].value
    ev.context.state.epoch_id = "y"
    assert hallway(ev)["left"].value
    edge(ev, "arrival", True, -10)
    assert hallway(ev)["left"].value
    edge(ev, "door", True, 12)
    hallway(ev)
    edge(ev, "motion", True)
    assert not hallway(ev)["left"].value


def test_return_before_timeout():
    ev = setup()
    hallway(ev)
    for k, v in [("motion", True), ("door", True), ("door", False), ("motion", False)]:
        edge(ev, k, v)
        hallway(ev)
    edge(ev, "motion", True, 119)
    assert not hallway(ev)["left"].value
    ev.now += timedelta(minutes=5)
    assert not hallway(ev)["left"].value


def test_overflow_duplicate_and_epoch():
    ev = setup()
    hallway(ev)
    for i in range(258):
        edge(ev, "motion", i % 2 == 0, 0.01)
        hallway(ev)
        hallway(ev)
    assert stream(ev.context.node, "x", None, ev.now)["cursor"] == "x:258"
    assert stream(ev.context.node, "x", "x:0", ev.now)["status"] == "resync_required"
    page = stream(ev.context.node, "x", "x:2", ev.now)
    assert len(page["events"]) == 64 and page["cursor"] == "x:66"
    assert stream(ev.context.node, "y", page["cursor"], ev.now)["status"] == "resync_required"


def test_restart_interrupts_unconfirmed_departure():
    ev = setup()
    hallway(ev)
    for name, value in [("motion", True), ("door", True), ("motion", False), ("door", False)]:
        edge(ev, name, value)
        hallway(ev)
    ev.context.event = None
    ev.context.state.epoch_id = "new"
    ev.now += timedelta(minutes=3)
    assert "left" not in hallway(ev)


def test_work():
    ev = setup()
    ev.inputs = {"kind": valid("workday"), "location": valid("home"), "signal": valid(True)}
    assert homeoffice(ev)["value"].value
    for kind in ["sick", "vacation", "holiday", "absent", "weekend"]:
        ev.inputs["kind"] = valid(kind)
        assert not homeoffice(ev)["value"].value
    ev.inputs = {"location": valid("home"), "sleep": valid("awake")}
    edge(ev, "button", True)
    assert work_light(ev)["value"].value
    ev.now += timedelta(hours=4)
    assert work_light(ev)["value"].value
    ev.inputs["location"] = valid("parents")
    assert not work_light(ev)["value"].value
    ev.inputs["location"] = valid("home")
    assert not work_light(ev)["value"].value
