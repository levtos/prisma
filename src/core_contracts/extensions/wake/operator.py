"""Calendar-cache boundary and explicit #61 additions over the unchanged pure port."""

from datetime import date, datetime, time, timedelta
from fnmatch import fnmatchcase
from typing import Any
from zoneinfo import ZoneInfo

from core_contracts.calendar_coverage import missing_coverage
from core_contracts.extensions.wake import wake_config as config
from core_contracts.extensions.wake import wake_planning as planning
from core_contracts.extensions.wake.settings import WakeSettings
from core_contracts.model import checksum, utc
from core_contracts.quality import FieldValue, ReasonCode, derive, unknown
from core_contracts.rules.wake import WakeException

ZONE = ZoneInfo("Europe/Berlin")


def local_start(day: date) -> datetime:
    return datetime.combine(day, time(), ZONE)


def calendar_events(value: Any, now: datetime, start: date, end: date) -> list[dict[str, Any]]:
    if not isinstance(value, dict):
        raise ValueError("calendar_invalid")
    a, b, fetched, expires = (
        utc(datetime.fromisoformat(value[name]))
        for name in ("window_start", "window_end", "fetched_at", "expires_at")
    )
    if a > local_start(start) or b < local_start(end) or not fetched <= now < expires:
        raise ValueError("calendar_not_covered")
    events = value["events"]
    if not isinstance(events, list) or len(events) > 1000:
        raise ValueError("calendar_event_limit")
    result = []
    for event in events:
        if not isinstance(event, dict) or not isinstance(event.get("summary"), str):
            raise ValueError("calendar_event_invalid")
        if len(event["summary"]) > 256 or type(event.get("all_day")) is not bool:
            raise ValueError("calendar_event_invalid")
        begin, finish = (
            utc(datetime.fromisoformat(event[key])).astimezone(ZONE) for key in ("start", "end")
        )
        if begin >= finish:
            raise ValueError("calendar_event_invalid")
        result.append(
            {
                "summary": event["summary"],
                "start": begin,
                "end": finish,
                "all_day": event["all_day"],
                "key": event["key"],
            }
        )
    return result


def holiday_days(
    events: list[dict[str, Any]],
    start: date,
    end: date,
    *,
    vacation: bool = False,
    pattern: list[str] | None = None,
) -> dict[date, planning.WakeHoliday]:
    result = {}
    for event in events:
        if (
            not event["all_day"]
            or pattern is not None
            and not any(
                fnmatchcase(event["summary"].strip().casefold(), item.casefold())
                for item in pattern
            )
        ):
            continue
        day = max(start, event["start"].date())
        while day < end and local_start(day) < event["end"]:
            result[day] = planning.WakeHoliday(True, is_vacation=vacation, source="calendar")
            day += timedelta(days=1)
    return result


def manual_target(item: WakeException) -> datetime:
    if item.wake_time is None:
        raise ValueError("exception_time_or_skip")
    if item.target_utc:
        return utc(datetime.fromisoformat(item.target_utc))
    local = datetime.combine(
        date.fromisoformat(item.date), time.fromisoformat(item.wake_time), ZONE
    )
    target = utc(local)
    if target.astimezone(ZONE).replace(tzinfo=None) != local.replace(tzinfo=None):
        raise ValueError("wake_time_nonexistent")
    return target


def candidate_key(day: str, effective: datetime, source: str, identity: str | None) -> str:
    return checksum(
        {
            "date": day,
            "effective": utc(effective).isoformat(),
            "source": source,
            "exception": identity,
        }
    )


def build_plan(
    settings: WakeSettings,
    now: datetime,
    calendar: FieldValue,
    holidays: FieldValue,
    local_date: FieldValue,
    sleep_since: FieldValue,
    exception: FieldValue | None,
    consumed: tuple[str, ...] = (),
    *,
    limits: FieldValue | None = None,
    catch_up: bool = False,
    legacy_settings: dict[str, Any] | None = None,
) -> dict[str, FieldValue]:
    result = automatic_plan(
        settings,
        now,
        calendar,
        holidays,
        local_date,
        sleep_since,
        exception,
        consumed,
        catch_up=catch_up,
        limits=limits,
        legacy_settings=legacy_settings,
    )
    if legacy_settings is not None or not exception or not exception.usable(now):
        return result
    item = WakeException.model_validate(exception.value)
    if item.skip:
        return result
    target = manual_target(item)
    key = candidate_key(item.date, target, "manual", item.exception_id)
    if key in consumed or target < now and (not catch_up or target + timedelta(hours=1) <= now):
        return result
    if "all" not in result and item.date >= now.astimezone(ZONE).date().isoformat():
        return result
    day = date.fromisoformat(item.date)
    profile = settings.profiles["weekend" if day.weekday() >= 5 else "weekday"]
    delta = timedelta(minutes=profile.wake_window_minutes)
    values = {
        "status": "scheduled",
        "next_wake_start": target.isoformat(),
        "window_start": (target - delta).isoformat(),
        "window_end": (target + delta).isoformat(),
        "plan_date": item.date,
        "candidate_key": key,
        "decision": "manual_time",
        "minimum_sleep_applied": False,
    }
    return {**result, **{name: derive(value, [exception], now) for name, value in values.items()}}


def automatic_plan(
    settings: WakeSettings,
    now: datetime,
    calendar: FieldValue,
    holidays: FieldValue,
    local_date: FieldValue,
    sleep_since: FieldValue,
    exception: FieldValue | None,
    consumed: tuple[str, ...] = (),
    *,
    limits: FieldValue | None = None,
    catch_up: bool = False,
    legacy_settings: dict[str, Any] | None = None,
) -> dict[str, FieldValue]:
    inputs = [calendar, holidays, local_date]
    coverage = holidays.calendar_coverage
    coverage_end = min(coverage.before, coverage.expires_at) if coverage else None
    if coverage and coverage_end and now >= coverage_end:
        return {
            "all": missing_coverage(
                coverage.source_id, now, "Der Nachweis für die Feiertagsabdeckung ist abgelaufen."
            )
        }
    if sleep_since.status != "not_applicable" and not sleep_since.usable(now):
        return {"all": derive(None, [*inputs, sleep_since], now)}
    if any(not value.usable(now) for value in inputs):
        return {"all": derive(None, inputs, now)}
    try:
        today = date.fromisoformat(local_date.value)
        if today != now.astimezone(ZONE).date():
            raise ValueError("local_calendar_date_mismatch")
        end = today + timedelta(days=31)
        if limits is not None:
            for feed in (calendar, holidays):
                through = utc(datetime.fromisoformat(feed.value["window_end"]))
                if feed.calendar_coverage:
                    if feed.calendar_coverage.expires_at <= now:
                        raise ValueError("coverage_expired")
                    through = min(through, feed.calendar_coverage.before)
                end = min(end, through.astimezone(ZONE).date())
            if end <= today:
                raise ValueError("calendar_not_covered")
        appointments = calendar_events(calendar.value, now, today, end)
        holiday_events = calendar_events(holidays.value, now, today, end)
    except ValueError, TypeError, KeyError, OverflowError:
        return {"all": unknown(ReasonCode.INVALID_VALUE, "wake_calendar", now)}
    days = day_context_at(settings, appointments, holiday_events, today, end)
    # Expand all-day markers over their local dates; timed appointments retain original order.
    expanded = []
    for event in appointments:
        if not event["all_day"]:
            expanded.append(event)
            continue
        day = max(today, event["start"].date())
        while day < end and local_start(day) < event["end"]:
            expanded.append(
                {**event, "start": day.isoformat(), "end": (day + timedelta(days=1)).isoformat()}
            )
            day += timedelta(days=1)
    decisions = planning.calendar_decisions_from_events(
        expanded,
        skip_titles=settings.calendar_skip_titles,
        wake_pattern=settings.calendar_wake_pattern,
    )
    original = settings.original()
    rules = config.planning_rules(original)
    if limits is not None or any(rule.day_kinds for rule in settings.rules):
        from dataclasses import replace

        order = {rule.id: i for i, rule in enumerate(settings.rules)}
        rules = tuple(
            replace(rule, priority=order.get(rule.id, len(order) + i))
            for i, rule in enumerate(rules)
        )
    override = (
        WakeException.model_validate(exception.value)
        if exception and exception.usable(now)
        else None
    )
    candidates: list[tuple[datetime, datetime, datetime, str, str, str, bool]] = []
    current = None
    floors: dict[str, dict[str, Any]] = {}
    for offset in range((end - today).days):
        day = today + timedelta(days=offset)
        kind = next(iter(day_reasons(settings, appointments, holiday_events, day)))
        excluded = {
            rule.id for rule in settings.rules if rule.day_kinds and kind not in rule.day_kinds
        }
        profile_id = config.profile_id_for_date(day, days)
        profile = original.profile_for(profile_id)
        floor_time = planning.parse_time(settings.wake_floor)
        if limits is not None:
            from core_contracts import solar

            raw = (
                limits.value.get(day.isoformat())
                if limits.usable(now) and isinstance(limits.value, dict)
                else None
            )
            try:
                if not isinstance(raw, dict):
                    raise ValueError("missing_limit")
                at = utc(datetime.fromisoformat(raw["at"]))
                if (
                    at.astimezone(ZONE).date() != day
                    or raw["source"] not in ("sun2", "astronomy", "fallback")
                    or type(raw["provisional"]) is not bool
                ):
                    raise ValueError("invalid_limit")
            except KeyError, TypeError, ValueError:
                fallback = solar.wake_limit(day, solar.SolarTimes({}, {}), solar.SITE)
                at = fallback.at
                raw = {"at": at.isoformat(), "source": fallback.source, "provisional": True}
            floors[day.isoformat()] = raw
            floor_time = at.astimezone(ZONE).time()
        params = planning.WakePlanningInputs(
            now=now.astimezone(ZONE),
            day_state=None,
            rules=tuple(rule for rule in rules if rule.id not in excluded),
            holidays=days,
            calendar_decisions=decisions,
            floor_time=floor_time,
            wake_window_minutes=profile.wake_window_minutes,
            minimum_sleep_minutes=profile.minimum_sleep_minutes,
            routine_duration_minutes=settings.routine_duration_minutes,
            calendar_conflict_behavior=settings.calendar_conflict_behavior,
            holiday_behavior=settings.holiday_behavior,
        )
        decision = planning._decide_for_date(params, day)
        if kind == "absent":
            decision = planning.WakeDayDecision(day, "skipped", None, "calendar", "absent")
        if override and override.date == day.isoformat():
            if override.skip:
                decision = planning.WakeDayDecision(day, "skipped", None, "manual", "manual_skip")
            elif legacy_settings is not None:
                decision = planning._build_decision(
                    params,
                    day,
                    planning.parse_time(override.wake_time),
                    "scheduled",
                    "manual",
                    "manual_time",
                    holiday=planning._holiday_for_day(params, day),
                )
            else:
                decision = planning.WakeDayDecision(
                    day,
                    "scheduled",
                    planning.parse_time(override.wake_time),
                    "manual",
                    "manual_time",
                    next_wake=manual_target(override),
                )
        if offset == 0:
            current = decision
        if decision.next_wake is None:
            continue
        base = utc(decision.next_wake)
        manual = decision.reason == "manual_time"
        effective = base
        if (
            (not manual or legacy_settings is not None)
            and profile_id == "weekend"
            and profile.minimum_sleep_minutes
            and sleep_since.usable(now)
        ):
            effective = max(
                base,
                utc(datetime.fromisoformat(sleep_since.value))
                + timedelta(minutes=profile.minimum_sleep_minutes),
            )
        # A v1 machine waiting for the idle handover still holds v1 receipts.
        key = (
            checksum(
                {
                    "date": day.isoformat(),
                    "base": base.isoformat(),
                    "settings": legacy_settings,
                    "reason": decision.reason,
                }
            )
            if legacy_settings is not None
            else candidate_key(
                day.isoformat(),
                effective,
                decision.decided_by,
                override.exception_id if manual and override else None,
            )
        )
        if (
            key in consumed
            or effective < now
            and (not catch_up or effective + timedelta(hours=1) <= now)
        ):
            continue
        window = timedelta(minutes=profile.wake_window_minutes)
        candidates.append(
            (
                effective,
                effective - window,
                effective + window,
                day.isoformat(),
                key,
                decision.reason,
                effective != base,
            )
        )
    assert current is not None
    selected = min(candidates, key=lambda row: (row[0], row[4])) if candidates else None
    if not selected and end < today + timedelta(days=31) and current.reason != "absent":
        return {"all": unknown(ReasonCode.INPUT_UNKNOWN, "wake_calendar", now)}
    # The first missing day invalidates the whole run of dates up to the candidate.
    if coverage and selected and local_start(date.fromisoformat(selected[3])) >= coverage.before:
        return {
            "all": missing_coverage(
                coverage.source_id, now, "Für den Weckplan fehlt ein lückenloser Feiertagsnachweis."
            )
        }
    if legacy_settings is None and selected and selected[5] == "manual_time" and exception:
        # Keep the independent hand decision usable through a cache expiry.
        inputs = [exception]
        coverage_end = None
    elif exception and exception.usable(now):
        inputs.append(exception)
    if sleep_since.usable(now) and selected and selected[6]:
        inputs.append(sleep_since)
    values: dict[str, Any] = {
        "status": current.state,
        "next_wake_start": selected[0].isoformat() if selected else None,
        "window_start": selected[1].isoformat() if selected else None,
        "window_end": selected[2].isoformat() if selected else None,
        "plan_date": selected[3] if selected else None,
        "candidate_key": selected[4] if selected else None,
        "decision": selected[5] if selected else current.reason,
        "minimum_sleep_applied": bool(selected and selected[6]),
    }
    if limits is not None:
        chosen = floors.get(selected[3], {}) if selected and selected[5] != "manual_time" else {}
        values.update(
            floor_at=chosen.get("at"),
            floor_source=chosen.get("source"),
            floor_provisional=chosen.get("provisional"),
        )
    result = {}
    for name, value in values.items():
        if value is None:
            result[name] = FieldValue(
                status="not_applicable",
                quality="healthy",
                positively_not_applicable=True,
                evidence=tuple(e for item in inputs for e in item.evidence),
            )
        else:
            field = derive(value, inputs, now)
            result[name] = (
                field.model_copy(
                    update={"valid_until": min(coverage_end, field.valid_until or coverage_end)}
                )
                if coverage_end
                else field
            )
    return result


def day_reasons(
    settings: WakeSettings,
    appointments: list[dict[str, Any]],
    holiday_events: list[dict[str, Any]],
    day: date,
) -> dict[str, list[str]]:
    reasons: dict[str, list[str]] = {}
    for kind, patterns in settings.lists().items():
        for event in appointments:
            if (
                event["all_day"]
                and event["start"].date() <= day
                and local_start(day) < event["end"]
            ):
                for index, pattern in enumerate(patterns):
                    if fnmatchcase(event["summary"].strip().casefold(), pattern.casefold()):
                        reasons.setdefault(kind, []).append(
                            f"{checksum(event['key'])[:12]}:{index}"
                        )
    if day in planning.parse_manual_holiday_dates(settings.manual_holiday_intervals, day, day):
        reasons.setdefault("vacation", []).append("manual")
    if day in holiday_days(holiday_events, day, day + timedelta(days=1)):
        reasons["holiday"] = ["calendar"]
    if day.weekday() >= 5:
        reasons["weekend"] = ["weekday"]
    return reasons or {"workday": ["weekday"]}


def day_context_at(
    settings: WakeSettings,
    appointments: list[dict[str, Any]],
    holiday_events: list[dict[str, Any]],
    today: date,
    end: date,
) -> dict[date, planning.WakeHoliday]:
    days = holiday_days(holiday_events, today, end)
    days.update(
        holiday_days(
            appointments,
            today,
            end,
            vacation=True,
            pattern=[p for group in settings.lists().values() for p in group],
        )
    )
    days.update(
        planning.parse_manual_holiday_dates(
            settings.manual_holiday_intervals, today, end - timedelta(days=1)
        )
    )
    return days
