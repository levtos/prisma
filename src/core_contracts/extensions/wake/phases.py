"""Bind Sun2 attribute snapshots to the central phase calculation."""

from datetime import datetime, time, timedelta
from typing import Any

from core_contracts import declarative_models as dm
from core_contracts import slots, solar
from core_contracts.quality import FieldValue, ReasonCode, derive, unknown

INPUTS = {
    f"{event}_{offset}"
    for event in ("rising", "setting")
    for offset in ("yesterday", "today", "tomorrow")
}


def check(
    rule: dm.SolarRule, definition: Any, inputs: Any, args: Any, require: Any, scalar: Any
) -> Any:
    if set(inputs) != INPUTS or any(i.type not in ("text", "timestamp") for i in inputs.values()):
        raise ValueError("solar_inputs")
    return scalar(
        {"start": "timestamp", "end": "timestamp", "wake_limits": "object"}.get(rule.field, "text")
    )


def compute(ev: Any) -> dict[str, FieldValue]:
    now = ev.now
    today = now.astimezone(solar.ZONE).date()
    times = solar.SolarTimes({}, {})
    valid = []
    due = [datetime.combine(today + solar.DAY, time(), solar.ZONE)]
    for name, value in ev.inputs.items():
        if value.status != "valid" or not value.usable(now):
            continue
        try:
            stamp = datetime.fromisoformat(value.value)
            if stamp.utcoffset() is None:
                continue
        except ValueError, TypeError:
            continue
        event, offset = name.split("_")
        day = today + timedelta(days={"yesterday": -1, "today": 0, "tomorrow": 1}[offset])
        if stamp.astimezone(solar.ZONE).date() != day:
            continue
        (times.rising if event == "rising" else times.setting)[day] = stamp
        valid.append(value)
        if value.valid_until and value.valid_until > now:
            due.append(value.valid_until)
    for day in times.rising.keys() & times.setting.keys():
        if times.rising[day] >= times.setting[day]:
            del times.rising[day], times.setting[day]
    weights = solar.configured(ev.parameters)
    phase = solar.live(now, times, weights)
    fields = {}
    if phase:
        due.append(phase.end)
        for key, data in {
            "value": phase.detail,
            "main": phase.main,
            "start": phase.start.isoformat(),
            "end": phase.end.isoformat(),
            "operating_day": phase.day.isoformat(),
        }.items():
            fields[key] = derive(data, valid, now)
    limits = {}
    for offset in range(31):
        d = today + offset * solar.DAY
        floor = solar.wake_limit(d, times, solar.SITE, weights)
        limits[d.isoformat()] = {
            "at": floor.at.isoformat(),
            "source": floor.source,
            "provisional": floor.provisional,
        }
    fields["wake_limits"] = derive(limits, [], now)
    if ev.context:
        ev.context.node.setdefault("clock_due", []).extend(t.isoformat() for t in due)
    return fields


def evaluate(ev: Any, rule: dm.SolarRule) -> FieldValue:
    if "$solar" not in ev.plans:
        ev.plans["$solar"] = compute(ev)
    return ev.plans["$solar"].get(rule.field) or unknown(ReasonCode.INPUT_UNKNOWN, "sun2", ev.now)


slots.RULES[dm.SolarRule] = slots.Rule(
    check=check,
    evaluate=evaluate,
    children=lambda rule: [],
    due=lambda *args: None,
    minimum_language=6,
)
