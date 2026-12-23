"""Dated sleep context and permission from the active phase and one parameter owner."""

from datetime import date, datetime, time, timedelta
from typing import Any

from core_contracts import declarative_models as dm
from core_contracts.calendar_coverage import missing_coverage
from core_contracts.extensions.wake.operator import (
    ZONE,
    calendar_events,
    day_context_at,
    day_reasons,
)
from core_contracts.extensions.wake.settings import WakeSettings
from core_contracts.extensions.wake.wake_config import default_config
from core_contracts.model import utc
from core_contracts.quality import FieldValue, ReasonCode, derive, unknown


def check_day(
    rule: dm.SleepParameterRule, definition: Any, inputs: Any, args: Any, require: Any, scalar: Any
) -> Any:
    required = {
        "context": ("date", "appointments", "holidays"),
        "permission": ("phase", "today_workday", "tomorrow_workday"),
    }.get("context" if rule.field in ("kind", "reasons") else rule.field, ())
    if any(key not in inputs for key in required):
        raise ValueError("wake_input_required")
    return scalar("text" if rule.field in ("context", "kind", "reasons") else "bool")


def shared_settings(ev: Any) -> WakeSettings:
    if ev.context and ev.context.registry:
        owners = [
            c.parameters["wake_settings"]
            for c in ev.context.registry.contracts
            if c.enabled and c.type_id == "sleep.flow" and "wake_settings" in c.parameters
        ]
        if len(owners) != 1:
            raise ValueError("sleep_parameter_owner")
        return WakeSettings.model_validate(owners[0])
    # Isolated authoring preview.
    raw = default_config().to_dict()
    return WakeSettings.model_validate(
        {
            **{k: v for k, v in raw.items() if k in WakeSettings.model_fields},
            **{k: v for k, v in ev.parameters.items() if k in WakeSettings.model_fields},
        }
    )


def start_at(day: date, clock: str) -> datetime:
    local = time.fromisoformat(clock)
    stamp = datetime.combine(day - timedelta(days=int(local.hour >= 12)), local, ZONE)
    while utc(stamp).astimezone(ZONE).replace(tzinfo=None) != stamp.replace(tzinfo=None):
        stamp += timedelta(minutes=1)
    return utc(stamp)


def evaluate_day(ev: Any, rule: dm.SleepParameterRule) -> FieldValue:
    now, inputs = ev.now, ev.inputs
    try:
        settings = shared_settings(ev)
        if rule.field in ("context", "kind", "reasons"):
            deps = [inputs[k] for k in ("date", "appointments", "holidays")]
            if not all(v.usable(now) for v in deps):
                return derive(None, deps, now)
            day = date.fromisoformat(deps[0].value)
            end = day + timedelta(days=1)
            expiries = []
            for item in deps[1:]:
                coverage = item.calendar_coverage
                if coverage:
                    if (
                        utc(datetime.combine(day, time(), ZONE)) >= coverage.before
                        or now >= coverage.expires_at
                    ):
                        return missing_coverage(
                            coverage.source_id, now, "Die Kalenderprüfung belegt den Tag nicht."
                        )
                    expiries.append(coverage.expires_at)
                expiries.append(utc(datetime.fromisoformat(item.value["expires_at"])))
            if ev.context:
                ev.context.node.setdefault("clock_due", []).extend(
                    t.isoformat() for t in expiries if t > now
                )
            appointments = calendar_events(deps[1].value, now, day, end)
            holidays = calendar_events(deps[2].value, now, day, end)
            if rule.field == "context":
                days = day_context_at(settings, appointments, holidays, day, end)
                answer = (
                    "day_off" if day in days else "weekend" if day.weekday() >= 5 else "workday"
                )
            else:
                reasons = day_reasons(settings, appointments, holidays, day)
                answer = (
                    next(iter(reasons))
                    if rule.field == "kind"
                    else "; ".join(k + "=" + ",".join(v) for k, v in reasons.items())
                )
            result = derive(answer, deps, now)
            if result.valid_until:
                expiries.append(result.valid_until)
            return result.model_copy(update={"valid_until": min(expiries)})
        if rule.field != "permission":
            return FieldValue(
                status="valid", quality="healthy", value=getattr(settings, rule.field)
            )
        phase: FieldValue = inputs["phase"]
        if not phase.usable(now):
            return phase
        local = now.astimezone(ZONE)
        morning = local.hour < 12
        work: FieldValue = inputs["today_workday" if morning else "tomorrow_workday"]
        if not work.usable(now):
            return work
        target = local.date() + timedelta(days=int(not morning))
        start = start_at(
            target, settings.before_workday if work.value else settings.before_free_day
        )
        extra = []
        if "today_kind" in inputs:
            kind: FieldValue = inputs["today_kind" if morning else "tomorrow_kind"]
            if not kind.usable(now):
                return kind
            extra.append(kind)
            if kind.value == "absent":
                return derive(False, [kind], now)
        if ev.context:
            for stamp in (start, utc(datetime.combine(target, time(), ZONE))):
                if stamp > now:
                    ev.context.node.setdefault("clock_due", []).append(stamp.isoformat())
        active = now >= start and (
            not morning
            or phase.value
            in (
                {"early_night", "night", "early_morning", "late_evening"}
                if extra
                else {"early_night", "late_night", "early_morning", "late_evening"}
            )
        )
        return derive(active, [phase, work, *extra], now)
    except ValueError, TypeError, KeyError, OverflowError:
        return unknown(ReasonCode.INVALID_VALUE, rule.field, now)


def day_preview(runtime: Any, state: Any, config: Any, day: date) -> dict[str, Any]:
    """Read-only: why one date counts as it does. Event titles never leave the server."""
    answer: dict[str, Any] = {
        "date": day.isoformat(),
        "status": "unavailable",
        "kinds": [],
        "source_id": None,
    }
    contracts = [c for c in (config.contracts if config else ()) if c.enabled]
    owners = [
        c.parameters["wake_settings"]
        for c in contracts
        if c.type_id == "sleep.flow" and "wake_settings" in c.parameters
    ]
    wanted = ("appointments", "holidays")
    reader = next((c for c in contracts if set(wanted) <= {i.name for i in c.inputs}), None)
    if len(owners) != 1 or reader is None:
        return answer
    now = runtime.clock.now_utc()
    inputs = runtime._inputs(reader, config, state)
    refs = {i.name: i.ref for i in reader.inputs}
    begin = utc(datetime.combine(day, time(), ZONE))
    events = []
    for name in wanted:
        item = inputs[name]
        coverage = item.calendar_coverage
        unknown_day = {
            **answer,
            "status": "unknown",
            "source_id": coverage.source_id if coverage else refs[name],
        }
        if not item.usable(now) or (
            coverage and (begin >= coverage.before or now >= coverage.expires_at)
        ):
            return unknown_day
        try:
            events.append(calendar_events(item.value, now, day, day + timedelta(days=1)))
        except ValueError, TypeError, KeyError, OverflowError:
            return unknown_day
    reasons = day_reasons(WakeSettings.model_validate(owners[0]), events[0], events[1], day)
    return {**answer, "status": "known", "kinds": list(reasons)}
