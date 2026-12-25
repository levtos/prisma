"""Tool files: 23 categories share one header, one pure evaluation and one example run.

A tool reads and writes nothing. It receives checked values, a bounded state of its own
and the evaluation time, and it proposes outputs. Python tools keep their own format
(`python_tool`); everything else is data that this module computes.
"""

import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from fractions import Fraction
from functools import lru_cache
from math import isfinite
from typing import Any, Literal, cast
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import Field

from ..model import canonical, utc
from .blueprint_expression import Tree, ordered, parse, refs, run, run_binary64, unit_of
from .document import (
    ITEMS,
    STRUCTURED,
    Data,
    Expression,
    Guard,
    Kept,
    Name,
    Port,
    Scalar,
    Shape,
    Strict,
    Text,
    ToolStep,
    checked,
    instant,
    parse_blueprint,
    structured,
    wire,
)
from .python_tool import OPENING, PythonTool, parse_tool
from .steps import Run, tool_ref

__all__ = ["ITEMS", "Scalar"]

EPOCH = "1970-01-01T00:00:00Z"
ZERO = Fraction(0)


class ToolPort(Strict):
    type: Shape
    label: str = Field(min_length=1)
    help: str = Field(min_length=1)
    minimum: float | None = None
    maximum: float | None = None
    unit: str | None = None
    options: list[str] | None = Field(default=None, max_length=64)


class ToolInput(ToolPort):
    required: bool = True


class ToolSetting(ToolPort):
    default: Any


class Example(Strict):
    case: Name
    now: str = EPOCH
    input: Data = Field(default_factory=dict)
    settings: Data = Field(default_factory=dict)
    # Continue with the state another case left behind: order, deadline and restart.
    after: Name | None = None
    expect: Data = Field(min_length=1)


class Examples(Strict):
    defaults: Data = Field(default_factory=dict)
    cases: list[Example] = Field(min_length=3, max_length=64)


class ToolHeader(Strict):
    kind: Literal["tool"]
    category: Name
    id: Name
    interface: Literal[1]
    version: int = Field(ge=1, le=2147483647)
    origin: Literal["local", "imported"]
    text: Text
    inputs: dict[Name, ToolInput] = Field(min_length=1, max_length=32)
    settings: dict[Name, ToolSetting] = Field(max_length=32)
    outputs: dict[Name, ToolPort] = Field(min_length=1, max_length=32)
    requires: dict[Name, int]
    cost: Literal["small"]
    spec: Data
    tests: Examples


class Reject(Exception):
    """A decided non-answer. The reason is part of the tool's result."""

    def __init__(self, reason: str, status: str = "unknown") -> None:
        super().__init__(reason)
        self.reason, self.status = reason, status


@dataclass
class Frame:
    tool: Tool
    now: datetime
    state: Data
    inputs: Data = field(default_factory=dict)
    settings: Data = field(default_factory=dict)
    due: list[datetime] = field(default_factory=list)
    path: str | None = None
    reason: str | None = None

    @property
    def spec(self) -> Any:
        return self.tool.spec

    def need(self, name: str) -> Any:
        value = self.inputs.get(name)
        if value is None:
            raise Reject("input_unavailable")
        return value

    def rows(self, name: str) -> list[Data]:
        rows = self.need(name)
        if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
            raise Reject("invalid_type")
        return cast(list[Data], rows)


def number(value: Any) -> Fraction:
    if type(value) not in (int, float, Fraction):
        raise Reject("invalid_type")
    return Fraction(str(value))


def seconds(value: float) -> timedelta:
    return timedelta(seconds=value)


def micros(span: timedelta) -> int:
    return span // timedelta(microseconds=1)


def local_day(now: datetime, zone: str, start_hour: int) -> date:
    """The operating day: before ``start_hour`` still belongs to yesterday."""
    return (now.astimezone(ZoneInfo(zone)) - timedelta(hours=start_hour)).date()


def day_boundary(day: date, zone: str, start_hour: int) -> datetime:
    """UTC instant at which the operating day ``day`` begins."""
    return utc(datetime.combine(day, time(start_hour), ZoneInfo(zone)))


# --- value categories -------------------------------------------------------------


class Guarded(Strict):
    require: str
    otherwise: Name


# "exact" counts in fractions, "binary64" like program code: same steps, same last digit.
type Arithmetic = Literal["exact", "binary64"]


class CalculationSpec(Strict):
    arithmetic: Arithmetic = Field(default="exact", exclude_if=lambda value: value == "exact")
    guards: list[Guarded] = Field(default_factory=list, max_length=32)
    steps: dict[Name, str] = Field(min_length=1, max_length=64)


class FormulaSpec(Strict):
    arithmetic: Arithmetic = Field(default="exact", exclude_if=lambda value: value == "exact")
    expr: str


def _calculation(f: Frame) -> Data:
    env = {"now": f.now, **f.inputs, **f.settings}
    solve = run_binary64 if f.tool.native else run
    for tree, reason in f.tool.guards:
        if solve(tree, env) is not True:
            raise Reject(reason)
    for name, tree in f.tool.formulas:
        env[name] = solve(tree, env)
    return {name: env[name] for name in f.tool.header.outputs}


_RANK = {"healthy": 0, "suspect": 1, "unusable": 2}


class PlausibilitySpec(Strict):
    suspect_step: float = Field(gt=0)
    unusable_step: float | None = Field(default=None, gt=0)
    minimum: float | None = None
    maximum: float | None = None


def _plausibility(f: Frame) -> Data:
    spec, value = f.spec, number(f.need("value"))
    incoming = f.inputs.get("quality") or "healthy"
    if incoming not in _RANK:
        raise Reject("unknown_quality")
    found, previous = "healthy", f.state.get("previous")
    if (spec.minimum is not None and value < number(spec.minimum)) or (
        spec.maximum is not None and value > number(spec.maximum)
    ):
        found = "unusable"
    elif previous is not None:
        jump = abs(value - Fraction(previous))
        if spec.unusable_step is not None and jump >= number(spec.unusable_step):
            found = "unusable"
        elif jump >= number(spec.suspect_step):
            found = "suspect"
    # A check can only lower the quality the reading already had.
    quality = max(incoming, found, key=_RANK.__getitem__)
    f.path = quality
    if quality == "unusable":
        raise Reject("unusable")
    f.state["previous"] = str(value)
    return {"value": value, "quality": quality}


class TransformSpec(Strict):
    factor: float = 1
    offset: float = 0
    digits: int = Field(default=0, ge=0, le=12)
    mapping: dict[str, Scalar] | None = None
    default: Scalar | None = None


def _transform(f: Frame) -> Data:
    spec, value = f.spec, f.need("value")
    unit = f.inputs.get("unit")
    if unit is not None and unit != f.tool.header.inputs["value"].unit:
        raise Reject("unit_mismatch")
    if spec.mapping is None:
        return {
            "value": round(number(value) * number(spec.factor) + number(spec.offset), spec.digits)
        }
    if value in spec.mapping:
        return {"value": spec.mapping[value]}
    if spec.default is None:
        raise Reject("unknown_word")
    f.path = "default"
    return {"value": spec.default}


class PatternSpec(Strict):
    events: list[str] = Field(min_length=2, max_length=8)
    within_s: float = Field(gt=0, le=60)


def _pattern(f: Frame) -> Data:
    spec, state = f.spec, f.state
    seen, progress = state.get("seen", []), state.get("progress", 0)
    started = instant(state["started"]) if state.get("started") else None
    if started and started + seconds(spec.within_s) <= f.now:
        progress, started = 0, None
    matched, event = False, f.inputs.get("event")
    # An event without an id only says that nothing has happened yet.
    if event is not None and event["id"] != "":
        key, name = str(event["id"]), event.get("name", event.get("value"))
        at = instant(event.get("at") or f.now)
        if key in seen:
            f.path = "duplicate"
        else:
            seen = [*seen, key][-64:]
            if started and started + seconds(spec.within_s) <= at:
                progress = 0
            if name == spec.events[progress]:
                started = started if progress else at
                progress += 1
            else:
                progress = int(name == spec.events[0])
                started = at if progress else None
            if progress == len(spec.events):
                matched, progress, started = True, 0, None
                state["count"] = state.get("count", 0) + 1
    state.update(seen=seen, progress=progress, started=wire(started) if progress else None)
    if progress and started:
        f.due.append(started + seconds(spec.within_s))
    return {"matched": matched, "count": state.get("count", 0)}


class TimerSpec(Strict):
    mode: Literal["since", "min_duration", "debounce", "hold", "hysteresis"]
    seconds: float = Field(default=0, ge=0, le=31_536_000)
    on_above: float | None = None
    off_below: float | None = None


def _timer(f: Frame) -> Data:
    spec, state = f.spec, f.state
    value = f.inputs.get("value")
    if value is None:
        # A gap never counts towards a duration.
        state.clear()
        raise Reject("input_unavailable")
    old = state.get("active")
    if spec.mode == "hysteresis":
        reading = number(value)
        active: Any = bool(old)
        if reading >= number(spec.on_above):
            active = True
        elif reading <= number(spec.off_below):
            active = False
    else:
        if type(value) is not bool:
            raise Reject("invalid_type")
        on = value is True
        if state.get("raw") is not on:
            state.update(raw=on, raw_since=wire(f.now))
        due = instant(state["raw_since"]) + seconds(spec.seconds)
        waiting = f.now < due
        if spec.mode == "since":
            active, waiting = on, False
        elif spec.mode == "min_duration":
            active, waiting = on and not waiting, on and waiting
        elif spec.mode == "debounce":
            active = bool(old) if waiting else on
            waiting = active is not on
        else:  # hold
            active = on or (old is True and waiting)
            waiting = not on and active
        if waiting:
            f.due.append(due)
            f.path = "waiting"
    if active is not old:
        state.update(active=active, since=wire(f.now))
    return {"active": active, "since": instant(state["since"])}


class SelectionSpec(Strict):
    strategy: Literal["first", "majority", "weight", "newest"]
    order: list[str] = Field(default_factory=list, max_length=64)
    weights: dict[str, float] = Field(default_factory=dict, max_length=64)
    minimum: int = Field(default=1, ge=1, le=64)
    tie: Literal["open", "order"] = "open"
    max_age_s: float | None = Field(default=None, gt=0)


def _selection(f: Frame) -> Data:
    spec, rows = f.spec, f.rows("candidates")
    usable = [
        row
        for row in rows
        if row.get("value") is not None
        and row.get("quality") != "unusable"
        and (
            spec.max_age_s is None
            or (row.get("at") and f.now - instant(row["at"]) <= seconds(spec.max_age_s))
        )
    ]
    if len(usable) < spec.minimum:
        raise Reject("too_few")
    order = {name: index for index, name in enumerate(spec.order)}

    def rank(row: Data) -> tuple[int, str]:
        return order.get(row["id"], len(order)), str(row["id"])

    if spec.strategy == "first":
        ranked = sorted((row for row in usable if row["id"] in order), key=rank)
        if not ranked:
            raise Reject("no_preferred")
        winner = ranked[0]
    else:
        if spec.strategy == "newest":
            newest = max(instant(row.get("at")) for row in usable)
            best = [row for row in usable if instant(row["at"]) == newest]
        else:
            score: dict[str, Fraction] = {}
            for row in usable:
                weight = spec.weights.get(row["id"], 1) if spec.strategy == "weight" else 1
                key = canonical(row["value"])
                score[key] = score.get(key, ZERO) + number(weight)
            top = max(score.values())
            best = [row for row in usable if score[canonical(row["value"])] == top]
        winner = min(best, key=rank)
        if len({canonical(row["value"]) for row in best}) > 1 and not (
            spec.tie == "order" and winner["id"] in order
        ):
            raise Reject("tie", "unresolved")
    f.path = f"{spec.strategy}:{winner['id']}"
    return {"value": winner["value"], "source": winner["id"]}


class FixedDay(Strict):
    name: str = Field(min_length=1, max_length=64)
    month: int = Field(ge=1, le=12)
    day: int = Field(ge=1, le=31)


class MovingDay(Strict):
    """A feast that moves with Easter or with the first Sunday of Advent."""

    name: str = Field(min_length=1, max_length=64)
    anchor: Literal["easter", "advent"]
    offset_days: int = Field(ge=-100, le=100)
    days: int = Field(default=1, ge=1, le=28)


def easter_sunday(year: int) -> date:
    """Gregorian computus (Meeus, Jones and Butcher)."""
    golden, century, rest = year % 19, year // 100, year % 100
    skipped, shift = century // 4, century % 4
    correction = (century - (century + 8) // 25 + 1) // 3
    epact = (19 * golden + century - skipped - correction + 15) % 30
    weekday = (32 + 2 * shift + 2 * (rest // 4) - epact - rest % 4) % 7
    late = (golden + 11 * epact + 22 * weekday) // 451
    month, day = divmod(epact + weekday - 7 * late + 114, 31)
    return date(year, month, day + 1)


def first_advent(year: int) -> date:
    """Four Sundays before 25 December; the fourth one is strictly earlier."""
    christmas = date(year, 12, 25)
    return christmas - timedelta(days=christmas.weekday() + 1 + 21)


def moved(rule: MovingDay, day: date) -> bool:
    anchor = easter_sunday if rule.anchor == "easter" else first_advent
    # Advent ends on Christmas Eve, however long the rule is.
    if rule.anchor == "advent" and (day.month, day.day) > (12, 24):
        return False
    # A span may reach across New Year.
    return any(
        0 <= (day - anchor(year)).days - rule.offset_days < rule.days
        for year in (day.year - 1, day.year, day.year + 1)
    )


class CalendarWord(Strict):
    """Appointments whose title contains the word count under this name."""

    contains: str = Field(min_length=1, max_length=128)
    name: str = Field(min_length=1, max_length=64)


class CalendarSpec(Strict):
    fixed: list[FixedDay] = Field(default_factory=list, max_length=128)
    moving: list[MovingDay] = Field(default_factory=list, max_length=64)
    calendars: list[Name] = Field(default_factory=list, max_length=16)
    # Without words every appointment counts under its own title.
    words: list[CalendarWord] = Field(default_factory=list, max_length=64)
    day_start_hour: int = Field(default=0, ge=0, le=23)
    zone: str = "Europe/Berlin"


def _calendar(f: Frame) -> Data:
    spec = f.spec
    given = f.inputs.get("date")
    if given:
        day = date.fromisoformat(given)
    else:
        day = local_day(f.now, spec.zone, spec.day_start_hour)
        f.due.append(day_boundary(day + timedelta(days=1), spec.zone, spec.day_start_hour))
    begin = day_boundary(day, spec.zone, spec.day_start_hour)
    end = day_boundary(day + timedelta(days=1), spec.zone, spec.day_start_hour)
    supplied: dict[str, list[Data]] = {}
    for row in f.rows("calendars"):
        if row.get("value", row) is not None:
            supplied[row["id"]] = _appointments(row, day, begin, end)
    # An absent calendar is not an empty day.
    if missing := sorted(set(spec.calendars) - set(supplied)):
        raise Reject("calendar_missing:" + missing[0])
    found = [
        {**event, "calendar": key}
        for key in spec.calendars or sorted(supplied)
        for event in supplied[key]
    ]
    names = {fixed.name for fixed in spec.fixed if (fixed.month, fixed.day) == (day.month, day.day)}
    names |= {rule.name for rule in spec.moving if moved(rule, day)}
    names |= {
        name
        for event in found
        if event["calendar"] in spec.calendars
        for name in _names(spec.words, event["name"])
    }
    return {
        "occasions": ", ".join(sorted(names)),
        "count": len(names),
        "date": day.isoformat(),
        "events": found,
    }


def _names(words: list[CalendarWord], title: str) -> list[str]:
    if not words:
        return [title]
    return [word.name for word in words if word.contains.casefold() in title.casefold()]


def _appointments(row: Data, day: date, begin: datetime, end: datetime) -> list[Data]:
    """Appointments of one day: a plain list of dates or a calendar as Home Assistant has it."""
    calendar = row.get("value", row)
    if "window_start" not in calendar:
        return [e for e in calendar.get("events", []) if e.get("date") == day.isoformat()]
    if instant(calendar["window_start"]) > begin or instant(calendar["window_end"]) < end:
        raise Reject("calendar_not_covered")
    return [
        {
            "name": e["summary"],
            **{key: e[key] for key in ("start", "end", "all_day", "location") if key in e},
        }
        for e in calendar["events"]
        if instant(e["start"]) < end and instant(e["end"]) > begin
    ]


class Move(Strict):
    source: str = Field(alias="from")
    to: Name
    when: str
    cause: Name
    after_s: float | None = Field(default=None, gt=0, le=31_536_000)


class MachineSpec(Strict):
    states: list[Name] = Field(min_length=2, max_length=32)
    initial: Name
    moves: list[Move] = Field(min_length=1, max_length=64)


def _state_machine(f: Frame) -> Data:
    spec, state = f.spec, f.state
    current = state.get("current", spec.initial)
    changed = instant(state.get("changed_at") or f.now)
    env = {"now": f.now, **f.inputs, **f.settings}
    cause = "unchanged"
    if f.inputs.get("reset") is True:
        if current != spec.initial:
            current, changed = spec.initial, f.now
        cause = "reset"
    else:
        # The listed order decides between reasons that hold at the same time.
        for tree, move in zip(f.tool.moves, spec.moves, strict=True):
            if move.source != current:
                continue
            if move.after_s is not None and f.now < changed + seconds(move.after_s):
                continue
            if run(tree, env) is True:
                current, changed, cause = move.to, f.now, move.cause
                break
    for move in spec.moves:
        if move.source == current and move.after_s is not None:
            f.due.append(changed + seconds(move.after_s))
    state.update(current=current, changed_at=wire(changed))
    f.path = cause
    return {"state": current, "cause": cause, "changed_at": changed}


class WindowSpec(Strict):
    span_s: float = Field(gt=0, le=31_536_000)
    max_gap_s: float = Field(gt=0, le=31_536_000)
    min_coverage: float = Field(ge=0, le=1)
    op: Literal["mean", "min", "max", "trend"]


def _window(f: Frame) -> Data:
    spec = f.spec
    span, gap = seconds(spec.span_s), seconds(spec.max_gap_s)
    start = f.now - span
    samples = [(instant(at), Fraction(value)) for at, value in f.state.get("samples", [])]
    if (value := f.inputs.get("value")) is not None:
        samples = [s for s in samples if s[0] != f.now] + [(f.now, number(value))]
    # The newest sample before the window still holds at its left edge.
    samples = ([s for s in samples if s[0] <= start][-1:] + [s for s in samples if s[0] > start])[
        -ITEMS:
    ]
    f.state["samples"] = [[wire(at), str(value)] for at, value in samples]
    covered, weighted, used = 0, ZERO, []
    for index, (at, reading) in enumerate(samples):
        following = samples[index + 1][0] if index + 1 < len(samples) else f.now
        end = min(following, at + gap, f.now)
        part = micros(end - max(at, start))
        if part > 0:
            covered, weighted = covered + part, weighted + reading * part
        if part > 0 or at == f.now:
            used.append(reading)
    coverage = Fraction(covered, micros(span))
    if not used or coverage < number(spec.min_coverage):
        raise Reject("low_coverage")
    if spec.op == "mean":
        result = weighted / covered if covered else used[-1]
    elif spec.op == "trend":
        result = used[-1] - used[0]
    else:
        result = min(used) if spec.op == "min" else max(used)
    f.due.append(samples[0][0] + span)
    return {"result": result, "coverage": round(coverage, 4), "samples": len(used)}


class LookupSpec(Strict):
    points: list[list[float]] = Field(min_length=1, max_length=ITEMS)
    match: Literal["exact", "step", "linear"]


def _lookup(f: Frame) -> Data:
    x = number(f.need("x"))
    points = [(number(a), number(b)) for a, b in f.spec.points]
    # Beyond the measured range there is no silent continuation.
    if not points[0][0] <= x <= points[-1][0]:
        raise Reject("outside_range")
    index = max(i for i, (a, _) in enumerate(points) if a <= x)
    left, value = points[index]
    if x != left:
        if f.spec.match == "exact":
            raise Reject("no_match")
        if f.spec.match == "linear":
            right, high = points[index + 1]
            value += (high - value) * (x - left) / (right - left)
    return {"y": value}


class AggregateSpec(Strict):
    op: Literal["all", "any", "count", "share"]
    min_coverage: float = Field(default=1, ge=0, le=1)


def _aggregate(f: Frame) -> Data:
    op, rows = f.spec.op, f.rows("members")
    if not rows:
        raise Reject("empty_group")
    if len({row["id"] for row in rows}) != len(rows):
        raise Reject("duplicate_member")
    known = [
        row["value"]
        for row in rows
        if type(row.get("value")) is bool and row.get("quality") != "unusable"
    ]
    coverage = Fraction(len(known), len(rows))
    yes = sum(known)
    if op in ("all", "any"):
        # One known "no" decides "all", one known "yes" decides "any", gaps or not.
        decided = op == "any"
        if decided in known:
            result: Any = decided
        elif coverage < 1:
            raise Reject("member_missing")
        else:
            result = not decided
    else:
        if coverage < number(f.spec.min_coverage) or not known:
            raise Reject("low_coverage")
        result = yes if op == "count" else Fraction(yes, len(known))
    return {"result": result, "coverage": coverage, "total": len(rows), "known": len(known)}


class AccumulatorSpec(Strict):
    mode: Literal["count", "sum", "runtime"]
    reset: Literal["never", "daily"] = "never"
    day_start_hour: int = Field(default=0, ge=0, le=23)
    zone: str = "Europe/Berlin"


def _accumulator(f: Frame) -> Data:
    spec, state = f.spec, f.state
    period, floor = "all", None
    if spec.reset == "daily":
        day = local_day(f.now, spec.zone, spec.day_start_hour)
        period, floor = day.isoformat(), day_boundary(day, spec.zone, spec.day_start_hour)
        f.due.append(day_boundary(day + timedelta(days=1), spec.zone, spec.day_start_hour))
    total = Fraction(state.get("total", "0"))
    since = instant(state["since"]) if state.get("since") else None
    if state.get("period") not in (None, period):
        total = ZERO
        since = floor if since else None
    if (event := f.inputs.get("event")) is not None:
        identity = event["id"]
        if type(identity) is not int:
            raise Reject("invalid_type")
        if identity <= state.get("last_id", -1):
            f.path = "duplicate"
        else:
            state["last_id"] = identity
            at = instant(event.get("at") or f.now)
            old = floor is not None and at < floor
            if spec.mode == "runtime":
                at = max(at, floor) if floor else at
                if event["value"] is True and since is None:
                    since = at
                elif event["value"] is False and since is not None:
                    total += Fraction(micros(at - since), 1_000_000)
                    since = None
            elif not old:
                total += 1 if spec.mode == "count" else number(event["value"])
    state.update(total=str(total), period=period, since=wire(since))
    running = Fraction(micros(f.now - since), 1_000_000) if since else ZERO
    return {"total": total + running}


class ManualSpec(Strict):
    input: Literal["button", "switch", "number", "choice"]
    valid_s: float | None = Field(default=None, gt=0, le=31_536_000)
    # "operating_day" ends with the next start of the day instead of after a duration.
    until: Literal["duration", "operating_day"] = "duration"
    day_start_hour: int = Field(default=0, ge=0, le=23)
    zone: str = "Europe/Berlin"


def _manual_input(f: Frame) -> Data:
    spec, entry = f.spec, f.need("entry")
    identity, at = entry["id"], instant(entry["at"])
    if type(identity) is not int:
        raise Reject("invalid_type")
    fresh = identity > f.state.get("last_id", -1)
    # Remembered before any refusal: an old press never fires later.
    f.state["last_id"] = max(identity, f.state.get("last_id", -1))
    if spec.until == "operating_day":
        following = local_day(at, spec.zone, spec.day_start_hour) + timedelta(days=1)
        expires = day_boundary(following, spec.zone, spec.day_start_hour)
    else:
        expires = at + seconds(spec.valid_s)
    if at > f.now:
        raise Reject("future_entry")
    if f.now >= expires:
        raise Reject("expired")
    value = True if spec.input == "button" else entry.get("value")
    port = f.tool.header.outputs["value"]
    if spec.input == "choice" and value not in (port.options or []):
        raise Reject("unknown_option")
    f.due.append(expires)
    return {"value": value, "pressed": spec.input == "button" and fresh, "expires_at": expires}


class ListEntry(Strict):
    key: str = Field(max_length=256)
    value: Scalar


class ListSpec(Strict):
    entries: list[ListEntry] = Field(max_length=ITEMS)


def _data_list(f: Frame) -> Data:
    key = f.need("key")
    if not f.spec.entries:
        raise Reject("empty_list")
    for position, entry in enumerate(f.spec.entries, 1):
        if entry.key == key:
            return {"value": entry.value, "position": position}
    raise Reject("not_listed")


# --- setup, output, diagnosis and move categories ---------------------------------


class Role(Strict):
    label: str = Field(min_length=1)
    help: str = Field(min_length=1)
    required: bool = True


class TemplateSpec(Strict):
    blueprint: str = Field(pattern=r"^[a-z][a-z0-9_]{0,63}@[1-9]\d{0,9}$")
    settings: dict[Name, Scalar] = Field(default_factory=dict, max_length=32)
    roles: dict[Name, Role] = Field(min_length=1, max_length=32)


def _template(f: Frame) -> Data:
    spec, roles = f.spec, f.need("roles")
    if set(roles) - set(spec.roles):
        raise Reject("unknown_role")
    for name, role in spec.roles.items():
        if role.required and not roles.get(name):
            raise Reject("missing_role:" + name, "unresolved")
    bound = {name: roles[name] for name in spec.roles if roles.get(name)}
    return {"binding": {"inputs": bound, "settings": dict(spec.settings)}}


class Slot(Strict):
    source_type: str | None = None
    unit: str | None = None
    sensor_kind: str | None = None
    required: bool = True


class DeviceSpec(Strict):
    roles: dict[Name, Slot] = Field(min_length=1, max_length=32)


def _device_profile(f: Frame) -> Data:
    sources, choices = f.rows("sources"), f.inputs.get("choices") or {}
    assignment: Data = {}
    for name, slot in sorted(f.spec.roles.items()):
        wanted = slot.model_dump(exclude={"required"}, exclude_none=True)
        fits = sorted(
            row["ref"] for row in sources if all(row.get(k) == v for k, v in wanted.items())
        )
        if choices.get(name) in fits:
            assignment[name] = choices[name]
        elif len(fits) == 1:
            assignment[name] = fits[0]
        elif fits:
            raise Reject("ambiguous_role:" + name, "unresolved")
        elif slot.required:
            raise Reject("missing_role:" + name)
    if len(set(assignment.values())) != len(assignment):
        raise Reject("duplicate_source", "unresolved")
    return {"assignment": assignment}


class OutputSpec(Strict):
    platform: Literal["sensor", "binary_sensor"]
    name: str = Field(min_length=1, max_length=128)
    unit: str | None = None
    options: list[str] | None = Field(default=None, min_length=1, max_length=64)


def _output_profile(f: Frame) -> Data:
    spec, value = f.spec, f.need("value")
    unit = f.inputs.get("unit")
    if unit is not None and unit != spec.unit:
        raise Reject("unit_mismatch")
    if spec.platform == "binary_sensor" and type(value) is not bool:
        raise Reject("invalid_type")
    if spec.options is not None and value not in spec.options:
        raise Reject("unknown_option")
    return {"state": value, "name": spec.name, "unit": spec.unit}


class ProblemSpec(Strict):
    after_s: float = Field(ge=0, le=31_536_000)
    code: Name


def _problem(f: Frame) -> Data:
    spec, state = f.spec, f.state
    event = "none"
    if f.inputs.get("present") is True:
        if state.get("open"):
            event = "closed"
        state.clear()
    else:
        since = instant(state.setdefault("since", wire(f.now)))
        due = since + seconds(spec.after_s)
        if f.now < due:
            f.due.append(due)
        elif not state.get("open"):
            # Kept in the state, so a restart does not report the same reason twice.
            state["open"], event = True, "opened"
    is_open = bool(state.get("open"))
    f.reason = spec.code if is_open else None
    since_at = state.get("since")
    return {"open": is_open, "since": instant(since_at) if since_at else None, "event": event}


_COLUMNS = Literal["contract", "field", "value", "status", "quality", "since"]


class ViewSpec(Strict):
    statuses: list[str] = Field(default_factory=list, max_length=8)
    quality: list[str] = Field(default_factory=list, max_length=8)
    older_than_s: float | None = Field(default=None, ge=0)
    columns: list[_COLUMNS] = Field(min_length=1, max_length=6)
    limit: int = Field(ge=1, le=500)


def _view(f: Frame) -> Data:
    spec, admin = f.spec, f.inputs.get("role") == "admin"
    hidden, hits = 0, []
    for row in sorted(f.rows("rows"), key=lambda r: (str(r.get("contract")), str(r.get("field")))):
        if row.get("access") == "admin" and not admin:
            hidden += 1
            continue
        if spec.statuses and row.get("status") not in spec.statuses:
            continue
        if spec.quality and row.get("quality") not in spec.quality:
            continue
        if spec.older_than_s is not None and (
            not row.get("since") or f.now - instant(row["since"]) < seconds(spec.older_than_s)
        ):
            continue
        hits.append({column: row.get(column) for column in spec.columns})
    return {
        "hits": hits[: spec.limit],
        "total": len(hits),
        "truncated": len(hits) > spec.limit,
        "hidden": hidden,
    }


class Conversion(Strict):
    name: Name
    to: Name | None = None
    factor: float = 1
    offset: float = 0


class MigrationSpec(Strict):
    from_version: int = Field(ge=1)
    to_version: int = Field(ge=1)
    fields: list[Conversion] = Field(min_length=1, max_length=32)


def _migration(f: Frame) -> Data:
    spec = f.spec
    settings = dict(f.need("settings"))
    version = f.need("version")
    previous = f.inputs.get("previous")
    if f.inputs.get("revert") is True:
        if version != spec.to_version or previous is None:
            raise Reject("no_way_back")
        for item in spec.fields:
            settings.pop(item.to or item.name, None)
        settings.update(previous)
        return {
            "settings": settings,
            "version": spec.from_version,
            "previous": {},
            "changed": sorted(previous),
        }
    if version == spec.to_version:
        f.path = "already_moved"
        return {"settings": settings, "version": version, "previous": previous or {}, "changed": []}
    if version != spec.from_version:
        raise Reject("wrong_version")
    kept, changed = {}, []
    for item in spec.fields:
        if item.name not in settings:
            continue
        old = kept[item.name] = settings.pop(item.name)
        target = item.to or item.name
        settings[target] = wire(number(old) * number(item.factor) + number(item.offset))
        changed.append(target)
    return {
        "settings": settings,
        "version": spec.to_version,
        "previous": kept,
        "changed": sorted(changed),
    }


class CheckSpec(Strict):
    roles: dict[Name, bool] = Field(min_length=1, max_length=32)


def _setup_check(f: Frame) -> Data:
    bindings, health = f.need("bindings"), f.inputs.get("health") or {}
    for name, required in sorted(f.spec.roles.items()):
        if required and not bindings.get(name):
            raise Reject("unbound:" + name, "unresolved")
    # A bound source that is down right now is no setup error.
    failed = sorted(name for name in f.spec.roles if health.get(name) == "failed")
    f.reason = "source_failed:" + failed[0] if failed else None
    return {"ready": True, "failed": failed}


# --- register ----------------------------------------------------------------------


@dataclass(frozen=True)
class Category:
    spec: type[Strict]
    evaluate: Callable[[Frame], Data]
    # ``None``: the file names its own ports.
    inputs: frozenset[str] | None
    outputs: frozenset[str] | None
    optional: frozenset[str] = frozenset()
    stateful: bool = False
    # Used as a step inside a blueprint; the others attach to setup, output or diagnosis.
    step: bool = True


def _ports(*names: str) -> frozenset[str]:
    return frozenset(names)


class CompositeSpec(Strict):
    """A tool made of other tools. The steps read and write like those of a blueprint."""

    guards: list[Guard] = Field(default_factory=list, max_length=32)
    steps: dict[Name, Expression | ToolStep] = Field(min_length=1, max_length=64)
    # What the tool remembers, and which step or input fills it after a valid result.
    keep: dict[Name, Kept] = Field(default_factory=dict, max_length=16)
    remember: dict[Name, Name] = Field(default_factory=dict, max_length=16)
    # A step with the time at which to calculate again.
    wake: Name | None = None


def _composite(f: Frame) -> Data:
    raise Reject("tool_not_linked")


CATEGORIES: dict[str, Category] = {
    "composite": Category(CompositeSpec, _composite, None, None),
    "calculation": Category(CalculationSpec, _calculation, None, None),
    "formula": Category(FormulaSpec, _calculation, None, None),
    "plausibility": Category(
        PlausibilitySpec,
        _plausibility,
        _ports("value", "quality"),
        _ports("value", "quality"),
        _ports("quality"),
        stateful=True,
    ),
    "transform": Category(
        TransformSpec, _transform, _ports("value", "unit"), _ports("value"), _ports("unit")
    ),
    "pattern": Category(
        PatternSpec,
        _pattern,
        _ports("event"),
        _ports("matched", "count"),
        _ports("event"),
        stateful=True,
    ),
    "timer": Category(TimerSpec, _timer, _ports("value"), _ports("active", "since"), stateful=True),
    "selection": Category(
        SelectionSpec, _selection, _ports("candidates"), _ports("value", "source")
    ),
    "calendar": Category(
        CalendarSpec,
        _calendar,
        _ports("calendars", "date"),
        _ports("occasions", "count", "date", "events"),
        _ports("date", "events"),
    ),
    "problem": Category(
        ProblemSpec,
        _problem,
        _ports("present"),
        _ports("open", "since", "event"),
        _ports("present"),
        stateful=True,
        step=False,
    ),
    "template": Category(TemplateSpec, _template, _ports("roles"), _ports("binding"), step=False),
    "device_profile": Category(
        DeviceSpec,
        _device_profile,
        _ports("sources", "choices"),
        _ports("assignment"),
        _ports("choices"),
        step=False,
    ),
    "output_profile": Category(
        OutputSpec,
        _output_profile,
        _ports("value", "unit"),
        _ports("state", "name", "unit"),
        _ports("unit"),
        step=False,
    ),
    "view": Category(
        ViewSpec,
        _view,
        _ports("rows", "role"),
        _ports("hits", "total", "truncated", "hidden"),
        _ports("role"),
        step=False,
    ),
    "migration": Category(
        MigrationSpec,
        _migration,
        _ports("settings", "version", "previous", "revert"),
        _ports("settings", "version", "previous", "changed"),
        _ports("previous", "revert"),
        step=False,
    ),
    "state_machine": Category(
        MachineSpec,
        _state_machine,
        None,
        _ports("state", "cause", "changed_at"),
        _ports("reset"),
        stateful=True,
    ),
    "window": Category(
        WindowSpec,
        _window,
        _ports("value"),
        _ports("result", "coverage", "samples"),
        _ports("value"),
        stateful=True,
    ),
    "lookup": Category(LookupSpec, _lookup, _ports("x"), _ports("y")),
    "aggregate": Category(
        AggregateSpec,
        _aggregate,
        _ports("members"),
        _ports("result", "coverage", "total", "known"),
    ),
    "accumulator": Category(
        AccumulatorSpec,
        _accumulator,
        _ports("event"),
        _ports("total"),
        _ports("event"),
        stateful=True,
    ),
    "manual_input": Category(
        ManualSpec,
        _manual_input,
        _ports("entry"),
        _ports("value", "pressed", "expires_at"),
        stateful=True,
    ),
    "data_list": Category(ListSpec, _data_list, _ports("key"), _ports("value", "position")),
    "setup_check": Category(
        CheckSpec,
        _setup_check,
        _ports("bindings", "health"),
        _ports("ready", "failed"),
        _ports("health"),
        step=False,
    ),
}


def checked_value(port: ToolPort, value: Any) -> Any:
    if port.type in STRUCTURED:
        if port.type != "event":
            if not isinstance(value, list if port.type == "list" else dict) or len(value) > ITEMS:
                raise Reject("invalid_type")
            return value
        try:
            return structured("event", value)
        except ValueError as error:
            raise Reject(str(error)) from None
    try:
        result = checked(cast(Port, port), value)
    except ValueError as error:
        raise Reject(str(error)) from None
    if port.options is not None and result not in port.options:
        raise Reject("unknown_option")
    return result


def native_value(port: ToolPort, value: Any) -> Any:
    """A number stays the number it is; only its type and declared range are checked."""
    if port.type not in ("integer", "number"):
        return checked_value(port, value)
    if type(value) not in (int, float) or (port.type == "integer" and value % 1):
        raise Reject("invalid_type")
    if (
        not isfinite(value)
        or (port.minimum is not None and value < port.minimum)
        or (port.maximum is not None and value > port.maximum)
    ):
        raise Reject("invalid_range")
    return value


def plain(value: Any) -> Any:
    """JSON form of a result, including nested rows."""
    if isinstance(value, dict):
        return {key: plain(item) for key, item in value.items()}
    if isinstance(value, list):
        return [plain(item) for item in value]
    return wire(value)


def after_gap(state: Data) -> Data:
    """A gap never counts as time. What already happened stays true."""
    return {k: v for k, v in state.items() if k in ("last_id", "count", "current", "seen")}


class Tool:
    """A checked declarative tool. Python tools keep the class of `python_tool`."""

    def __init__(self, header: ToolHeader, source: str) -> None:
        kind = CATEGORIES.get(header.category)
        if kind is None:
            raise ValueError("unknown_category")
        if header.requires != {"tool": 1}:
            raise ValueError("unsupported_interface")
        self.header, self.source, self.kind = header, source, kind
        self.digest = hashlib.sha256(source.encode()).hexdigest()
        self.spec: Any = kind.spec.model_validate(header.spec)
        self.native = getattr(self.spec, "arithmetic", "exact") == "binary64"
        for declared, fixed in (
            (header.inputs, kind.inputs),
            (header.outputs, kind.outputs),
        ):
            if fixed is not None and not fixed - kind.optional <= declared.keys() <= fixed:
                raise ValueError("port_mismatch")
        if any(header.inputs[name].required for name in kind.optional & header.inputs.keys()):
            raise ValueError("port_mismatch")
        for setting in header.settings.values():
            checked_value(setting, setting.default)
        self.guards: list[tuple[Tree, str]] = []
        self.formulas: list[tuple[str, Tree]] = []
        self.moves: list[Tree] = []
        self._compile()
        self.tested = self.examples()

    def _compile(self) -> None:
        header, spec = self.header, self.spec
        names = {"now", *header.inputs, *header.settings}
        units = {
            k: v.unit for k, v in {**header.inputs, **header.settings, **header.outputs}.items()
        }
        if header.category in ("calculation", "formula"):
            if header.category == "formula" and len(header.outputs) != 1:
                raise ValueError("port_mismatch")
            sources = (
                spec.steps
                if header.category == "calculation"
                else {next(iter(header.outputs)): spec.expr}
            )
            guards = getattr(spec, "guards", [])
            self.guards = [(parse(g.require, self.native), g.otherwise) for g in guards]
            if any(refs(tree) - names for tree, _ in self.guards):
                raise ValueError("unknown_name")
            trees = {key: parse(text, self.native) for key, text in sources.items()}
            if names & trees.keys() or not header.outputs.keys() <= trees.keys():
                raise ValueError("output_mismatch")
            for tree, _ in self.guards:
                unit_of(tree, units)
            for key in ordered({k: refs(t) for k, t in trees.items()}, set(names)):
                self.formulas.append((key, trees[key]))
                inferred = unit_of(trees[key], units)
                if inferred is not None:
                    if units.get(key) not in (None, inferred):
                        raise ValueError("unit_mismatch")
                    units[key] = inferred
        elif header.category == "state_machine":
            known = set(spec.states)
            if spec.initial not in known or any(
                move.source not in known or move.to not in known for move in spec.moves
            ):
                raise ValueError("unknown_state")
            self.moves = [parse(move.when) for move in spec.moves]
            if any(refs(tree) - names for tree in self.moves):
                raise ValueError("unknown_name")
        elif header.category == "data_list":
            if len({entry.key for entry in spec.entries}) != len(spec.entries):
                raise ValueError("duplicate_entry")
        elif header.category == "lookup":
            if any(len(point) != 2 for point in spec.points) or any(
                a[0] >= b[0] for a, b in zip(spec.points, spec.points[1:], strict=False)
            ):
                raise ValueError("unordered_points")
        elif header.category == "selection":
            if spec.strategy == "first" and not spec.order:
                raise ValueError("order_required")
        elif header.category == "manual_input":
            if spec.until == "duration" and spec.valid_s is None:
                raise ValueError("duration_required")
        elif header.category == "timer":
            if spec.mode == "hysteresis" and not (
                spec.on_above is not None
                and spec.off_below is not None
                and spec.off_below < spec.on_above
            ):
                raise ValueError("thresholds_required")
        elif header.category == "migration":
            if spec.from_version == spec.to_version:
                raise ValueError("same_version")
        if zone := getattr(spec, "zone", None):
            try:
                ZoneInfo(zone)
            except ZoneInfoNotFoundError, ValueError:
                raise ValueError("unknown_zone") from None

    @property
    def key(self) -> str:
        return f"{self.header.id}@{self.header.version}"

    def evaluate(self, inputs: Data, settings: Data, state: Data, now: datetime) -> Data:
        """One outcome with the new state. The given state is never changed."""
        header, now = self.header, utc(now)
        if set(inputs) - set(header.inputs) or set(settings) - set(header.settings):
            raise ValueError("binding_mismatch")
        # The copy goes through JSON: what survives here also survives a restart.
        frame = Frame(self, now, json.loads(canonical(state)))
        status, reason, outputs = "valid", None, {}
        check = native_value if self.native else checked_value
        try:
            for name, port in header.inputs.items():
                value = inputs.get(name)
                if value is not None:
                    frame.inputs[name] = check(port, value)
                elif port.required:
                    if self.kind.stateful:
                        frame.state = after_gap(frame.state)
                    raise Reject("input_unavailable")
            for name, setting in header.settings.items():
                frame.settings[name] = check(setting, settings.get(name, setting.default))
            result = self.kind.evaluate(frame)
            for name, out in header.outputs.items():
                value = result[name]
                outputs[name] = None if value is None else plain(check(out, value))
            reason = frame.reason
        except Reject as refusal:
            status, reason, outputs = refusal.status, refusal.reason, {}
        except ArithmeticError, AttributeError, IndexError, KeyError, TypeError, ValueError:
            status, reason, outputs = "unknown", "evaluation_error", {}
        due = [moment for moment in frame.due if moment > now]
        return {
            "status": status,
            "reason": reason,
            "next_due": wire(min(due)) if due else None,
            "path": frame.path or reason or "valid",
            "outputs": outputs,
            "state": frame.state,
        }

    @property
    def remembers(self) -> bool:
        """An example has to show what happens after another one."""
        return self.kind.stateful

    def step(self, values: Data, settings: Data, run_: Run, place: str) -> Data:
        """One use inside a contract. The memory of the run keeps the state under its place."""
        slot = f"{place}:{self.header.category}"
        states = run_.memory.setdefault("tools", {})
        outcome = self.evaluate(values, settings, states.get(slot, {}), run_.now)
        states[slot] = outcome.pop("state")
        return outcome

    def examples(self) -> list[str]:
        """Every example runs before a version can exist at all."""
        tests = self.header.tests
        if len({case.case for case in tests.cases}) != len(tests.cases):
            raise ValueError("duplicate_case")
        left: dict[str, tuple[Data, datetime]] = {}
        valid = 0
        for case in tests.cases:
            now = instant(case.now)
            state: Data = {}
            if case.after is not None:
                if case.after not in left:
                    raise ValueError("unknown_case")
                state, before = left[case.after]
                if now < before:
                    raise ValueError("unordered_sequence")
            got = self.evaluate({**tests.defaults, **case.input}, case.settings, state, now)
            flat = {
                **got["outputs"],
                **{k: got[k] for k in ("status", "reason", "next_due", "path")},
            }
            if "status" not in case.expect or any(
                key not in flat or type(flat[key]) is not type(want) or flat[key] != want
                for key, want in case.expect.items()
            ):
                raise ValueError("example_mismatch:" + case.case)
            if got["status"] == "valid":
                if self.header.outputs.keys() - case.expect.keys():
                    raise ValueError("missing_expectation")
                valid += 1
            left[case.case] = got["state"], now
        if valid < 2 or not any(case.expect.get("reason") for case in tests.cases):
            raise ValueError("coverage_required")
        if self.remembers and not any(case.after for case in tests.cases):
            raise ValueError("sequence_required")
        return [case.case for case in tests.cases]


type AnyTool = Tool | PythonTool


def is_tool(source: str) -> bool:
    """Recognition without running anything: a Python tool header or ``kind: tool``."""
    if source.startswith(OPENING):
        return True
    try:
        return bool(parse_blueprint(source).get("kind") == "tool")
    except ValueError:
        return False


# Categories with a class of their own register it here.
CLASSES: dict[str, Callable[[ToolHeader, str], Tool]] = {}


@lru_cache(maxsize=256)
def load_tool(source: str) -> AnyTool:
    """YAML tools are compiled and tested here. Python text stays text."""
    if source.startswith(OPENING):
        return parse_tool(source)
    header = ToolHeader.model_validate(parse_blueprint(source))
    return CLASSES.get(header.category, Tool)(header, source)


def category(tool: AnyTool) -> str:
    return str(tool.header.category)


def tool_key(tool: AnyTool) -> str:
    return tool_ref(tool)
