"""Read-only views of the day phases for the UI: the plan of one day and the year check.

Nothing here writes or changes a contract answer; it only evaluates the same
``solar`` functions the live phase uses, with the weights the user is editing.
"""

import json
import operator
import re
from datetime import date, datetime
from functools import lru_cache
from math import isfinite
from typing import Any

from . import solar

MINIMUM_MINUTES = 30
PROBLEM_LIMIT = 50
WEIGHT_KEY = re.compile(r"(summer|transition|winter)_(?:[0-9]|1[01])")


def weights_from(parameters: Any) -> solar.Weights:
    """Weights for the three forms. Unknown keys and non-positive numbers are refused."""
    if parameters is None:
        return solar.STANDARD
    if not isinstance(parameters, dict):
        raise ValueError("invalid_solar_weights")
    for key, value in parameters.items():
        valid = isinstance(value, (int, float)) and not isinstance(value, bool)
        if not WEIGHT_KEY.fullmatch(str(key)) or not valid or not isfinite(value) or value <= 0:
            raise ValueError("invalid_solar_weights")
    return solar.configured(parameters)


def _site() -> tuple[float, float] | None:
    return solar.SITE


def _local(stamp: datetime) -> str:
    return stamp.astimezone(solar.ZONE).isoformat(timespec="seconds")


def day_plan(day: date, weights: solar.Weights, site: tuple[float, float]) -> dict[str, Any]:
    """The 12 phase starts of one calendar day, with sunrise and sunset."""
    times = solar.series(day, site)
    starts = [solar.boundary(day, i, times, weights) for i in range(12)]
    starts.append(solar.boundary(day + solar.DAY, 0, times, weights))
    rows = [
        {
            "index": i,
            "phase": solar.PHASES[i],
            "main": solar.MAIN[i],
            "start": _local(start),
            "end": _local(end),
            "minutes": round((end - start).total_seconds() / 60, 1),
        }
        for i, (start, end) in enumerate(zip(starts[:-1], starts[1:], strict=True))
    ]
    return {
        "date": day.isoformat(),
        "sunrise": _local(times.rising[day]),
        "sunset": _local(times.setting[day]),
        "season": round(solar.season(day), 3),
        "phases": rows,
    }


def _wall_minutes(stamp: datetime, day: date) -> float:
    """Minutes since 00:00 of ``day`` on the wall clock (more than 1440 means the next day)."""
    local = stamp.astimezone(solar.ZONE).replace(tzinfo=None)
    return (local - datetime.combine(day, datetime.min.time())).total_seconds() / 60


@lru_cache(maxsize=16)
def _year(year: int, site: tuple[float, float], weights: solar.Weights, minimum: int) -> str:
    # Cached as JSON text so callers cannot change the cached value.
    best: list[dict[str, Any]] = [
        {"phase": name, "earliest": None, "latest": None, "shortest": None, "longest": None}
        for name in solar.PHASES
    ]
    problems: list[dict[str, Any]] = []
    problem_count = 0
    clock_changes: list[str] = []
    day = date(year, 1, 1)
    while day.year == year:
        times = solar.series(day, site)
        starts = [solar.boundary(day, i, times, weights) for i in range(12)]
        starts.append(solar.boundary(day + solar.DAY, 0, times, weights))
        for i, (start, end) in enumerate(zip(starts[:-1], starts[1:], strict=True)):
            row = best[i]
            minutes = (end - start).total_seconds() / 60
            wall = _wall_minutes(start, day)
            for key, value, better in (
                ("earliest", wall, operator.lt),
                ("latest", wall, operator.gt),
                ("shortest", minutes, operator.lt),
                ("longest", minutes, operator.gt),
            ):
                if row[key] is None or better(value, row[key]["value"]):
                    row[key] = {"date": day.isoformat(), "value": round(value, 1)}
            if minutes < minimum:
                problem_count += 1
                if len(problems) < PROBLEM_LIMIT:
                    problems.append(
                        {
                            "date": day.isoformat(),
                            "phase": solar.PHASES[i],
                            "minutes": round(minutes, 1),
                        }
                    )
        offset = datetime.combine(day, datetime.min.time(), solar.ZONE).utcoffset()
        following = datetime.combine(day + solar.DAY, datetime.min.time(), solar.ZONE).utcoffset()
        if offset != following:
            clock_changes.append(day.isoformat())
        day += solar.DAY
    return json.dumps(
        {
            "year": year,
            "minimum_minutes": minimum,
            "days": (date(year + 1, 1, 1) - date(year, 1, 1)).days,
            "phases": best,
            "clock_changes": clock_changes,
            "problem_count": problem_count,
            "problems": problems,
            "ok": problem_count == 0,
        }
    )


def year_check(
    year: int, weights: solar.Weights, site: tuple[float, float], minimum: int = MINIMUM_MINUTES
) -> dict[str, Any]:
    """Earliest and latest start and shortest and longest duration of each phase over a year."""
    if not 1990 <= year <= 2100 or minimum <= 0:
        raise ValueError("invalid_year")
    return json.loads(_year(year, site, weights, minimum))  # type: ignore[no-any-return]


def answer(body: dict[str, Any], now: datetime) -> dict[str, Any]:
    """Answer ``day-phase/plan``: ``{"kind": "day"|"year", "date"|"year", "parameters"}``."""
    kind = body.get("kind")
    if kind not in ("day", "year") or set(body) - {"kind", "date", "year", "parameters"}:
        raise ValueError("invalid_day_phase_request")
    weights = weights_from(body.get("parameters"))
    site = _site()
    if site is None:
        return {"available": False, "reason": "site_missing"}
    reference = now.astimezone(solar.ZONE).date()
    if kind == "day":
        raw = body.get("date")
        day = reference if raw is None else date.fromisoformat(str(raw))
        if abs((day - reference).days) > 3700:
            raise ValueError("invalid_day_phase_request")
        standard = [list(row) for row in solar.STANDARD]
        return {
            "available": True,
            "kind": "day",
            "standard": standard,
            **day_plan(day, weights, site),
        }
    year = body.get("year", reference.year)
    if type(year) is not int:
        raise ValueError("invalid_year")
    return {"available": True, "kind": "year", **year_check(year, weights, site)}


__all__ = ["answer", "day_plan", "weights_from", "year_check"]
