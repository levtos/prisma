"""Ordered observations for hallway departure and local work-light state."""

from datetime import datetime, timedelta
from typing import Any

from .model import checksum
from .quality import FieldValue, ReasonCode, derive, unknown


def stream(node: dict[str, Any], epoch: str, after: str | None, now: datetime) -> dict[str, Any]:
    current = node.get("motion", {})
    if current.get("epoch") != epoch:
        current = {}
    head = current.get("head", 0)
    result: dict[str, Any] = {
        "stream": "motion.events.v1",
        "cursor": f"{epoch}:{head}",
        "events": [],
        "status": "ok",
    }
    if after is None:
        return result
    token, _, raw = after.rpartition(":")
    seq = int(raw) if raw.isascii() and raw.isdigit() and len(raw) <= 18 else -1
    rows = [row for row in current.get("events", []) if row["seq"] > seq]
    if (
        token != epoch
        or seq < 0
        or head - seq != len(rows)
        or any(datetime.fromisoformat(r["valid_until"]) <= now for r in rows)
    ):
        result["status"] = "resync_required"
    elif rows:
        result["events"] = rows[:64]
        result["cursor"] = f"{epoch}:{result['events'][-1]['seq']}"
    return result


def event(ev: Any, name: str) -> datetime | None:
    ctx = ev.context
    item = ev.inputs.get(name)
    if not ctx or not item or not item.usable(ev.now) or item.status != "valid":
        return None
    obs = ctx.event
    if (
        not obs
        or obs.observation_kind != "live_change"
        or obs.ha_restored
        or obs.reference not in item.evidence
    ):
        return None
    stamp: datetime = obs.ha_time_fired or obs.received_at
    return stamp


def hallway(ev: Any) -> dict[str, FieldValue]:
    ctx = ev.context
    now = ev.now
    motion = ev.inputs["motion"]
    door = ev.inputs["door"]
    if not ctx:
        return {"value": motion}
    node = ctx.node.setdefault("motion", {})
    epoch = ctx.state.epoch_id
    if node.get("epoch") != epoch:
        node.update(epoch=epoch, events=[], head=0)
        node.pop("candidate", None)
        node.pop("until", None)
        node.pop("opened", None)
        node.pop("waiting", None)

    def cancel() -> None:
        for key in ("candidate", "until", "opened", "waiting"):
            node.pop(key, None)

    def returned(at: datetime) -> None:
        cancel()
        node.update(left=False, changed=at.isoformat())

    if not motion.usable(now) or not door.usable(now):
        cancel()
    for name in ("arrival", "door", "motion"):
        at = event(ev, name)
        if not at or at > now or node.get("last") and at < datetime.fromisoformat(node["last"]):
            continue
        node["last"] = at.isoformat()
        if name == "arrival" and ev.inputs[name].value:
            if "changed" not in node or at > datetime.fromisoformat(node["changed"]):
                returned(at)
        if name == "door" and door.value != node.get("door"):
            if door.value:
                if node.get("until") or node.get("waiting"):
                    cancel()
                node["opened"] = True
            elif node.pop("opened", False):
                if node.get("left"):
                    node["waiting"] = True
                elif node.get("candidate"):
                    if motion.value is False:
                        node["until"] = (at + timedelta(minutes=2)).isoformat()
                    else:
                        node["waiting"] = True
        if name == "motion" and motion.value != node.get("active") and "active" in node:
            node["head"] += 1
            row = {
                "event_id": checksum([epoch, ctx.contract.contract_id, node["head"]]),
                "stream_epoch": epoch,
                "seq": node["head"],
                "occurred_at": at.isoformat(),
                "active": motion.value,
                "valid_until": (at + timedelta(seconds=30)).isoformat(),
                "source": ctx.contract.contract_id,
            }
            node["events"] = [*node["events"][-255:], row]
            if motion.value:
                if node.get("opened") or node.get("until") or node.get("waiting"):
                    returned(at)
                elif door.value is False:
                    node["candidate"] = True
            elif node.get("waiting") and node.get("candidate"):
                node.pop("waiting", None)
                node["until"] = (at + timedelta(minutes=2)).isoformat()
    if motion.usable(now):
        node["active"] = motion.value
    if door.usable(now):
        node["door"] = door.value
    if node.get("until"):
        end = datetime.fromisoformat(node["until"])
        if door.value is not False or motion.value is not False:
            cancel()
        elif now >= end:
            cancel()
            node.update(left=True, changed=end.isoformat())
        else:
            ctx.node.setdefault("clock_due", []).append(end.isoformat())
    out = {"value": motion}
    if "changed" in node:
        out["left"] = derive(node["left"], [], now)
        out["changed_at"] = derive(node["changed"], [], now)
    return out


def homeoffice(ev: Any) -> dict[str, FieldValue]:
    expected = {"signal": True, "location": "home", "kind": "workday"}
    for key, value in expected.items():
        field = ev.inputs[key]
        if field.usable(ev.now) and field.value != value:
            return {"value": derive(False, [field], ev.now)}
    return {"value": derive(True, list(ev.inputs.values()), ev.now)}


def work_light(ev: Any) -> dict[str, FieldValue]:
    if not ev.context:
        return {}
    node = ev.context.node.setdefault("work_light", {})
    now = ev.now
    at = event(ev, "button")
    if at and at <= now and ("last" not in node or at > datetime.fromisoformat(node["last"])):
        node.update(active=not node.get("active", False), last=at.isoformat())
    request = ev.context.node.pop("work_light_on", None)
    if request and (
        "last" not in node or datetime.fromisoformat(request) > datetime.fromisoformat(node["last"])
    ):
        node.update(active=True, last=request)
    # The quick message that everyone left ends what was switched on before it (version 2).
    left, left_at = ev.inputs.get("left"), ev.inputs.get("left_at")
    if (
        node.get("active")
        and left
        and left_at
        and left.usable(now)
        and left_at.usable(now)
        and left.value is True
        and datetime.fromisoformat(left_at.value) > datetime.fromisoformat(node["last"])
    ):
        node.update(active=False, last=left_at.value)
    location, sleep = ev.inputs["location"], ev.inputs["sleep"]
    if (
        location.usable(now)
        and location.value in ("parents", "away")
        or sleep.usable(now)
        and sleep.value == "sleep"
    ):
        node.update(active=False, last=now.isoformat())
    if not location.usable(now) or not sleep.usable(now):
        return {"value": unknown(ReasonCode.INPUT_UNKNOWN, "work_light", now)}
    return {"value": derive(node.get("active", False), [location, sleep], now)}
