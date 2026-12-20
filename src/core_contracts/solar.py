"""M9.2. Only explicit observations may establish a live phase."""

from datetime import UTC, date, datetime, time, timedelta
from functools import lru_cache
from math import isfinite
from typing import Any, NamedTuple

from astral import Observer
from astral.sun import sun_declination, sunrise, sunset

from .clock import berlin_zone

ZONE = berlin_zone()
DAY = timedelta(days=1)
PHASES = (
    "early_morning",
    "morning",
    "late_morning",
    "forenoon",
    "midday",
    "afternoon",
    "late_afternoon",
    "early_evening",
    "evening",
    "late_evening",
    "early_night",
    "night",
)
MAIN = ("morning",) * 3 + ("day",) * 4 + ("evening",) * 4 + ("night",)
# Each row starts at sunrise. The second segment starts at sunset.
ANCHORS = ((0, 9), (1, 8), (3, 6))
STANDARD = (
    (110, 111, 110, 111, 126, 142, 72, 71, 142, 89, 89, 267),
    (1, 1, 1, 1.2, 1.4, 0.7, 0.7, 1, 1, 1, 2.6, 1.4),
    (188, 126, 157, 54, 54, 108, 107, 108, 354, 61, 61, 62),
)
Weights = tuple[tuple[float, ...], ...]
Times = dict[date, datetime]


class SolarTimes(NamedTuple):
    rising: Times
    setting: Times


class Phase(NamedTuple):
    day: date
    detail: str
    main: str
    start: datetime
    end: datetime


class Floor(NamedTuple):
    at: datetime
    source: str
    provisional: bool


@lru_cache(maxsize=1024)
def season(day: date) -> float:
    # At 12:00 UTC the interval from J2000.0 is a whole number of days.
    # HA pins Astral 2.2, which has no astral.julian module.
    centuries = (day - date(2000, 1, 1)).days / 36525
    return max(-1.0, min(1.0, sun_declination(centuries) / 23.44))


def anchor(times: Times, day: date) -> datetime:
    stamp = times.get(day)
    if not stamp or stamp.utcoffset() is None or stamp.astimezone(ZONE).date() != day:
        raise ValueError("missing_solar_anchor")
    return stamp.astimezone(UTC)


def boundary(
    day: date, index: int, observations: SolarTimes, weights: Weights = STANDARD
) -> datetime:
    def start(form: int) -> datetime:
        first, evening = ANCHORS[form]
        row = weights[form]
        if first <= index < evening:
            a = anchor(observations.rising, day)
            if index == first:
                return a
            b = anchor(observations.setting, day)
            parts = row[: evening - first]
            pos = index - first
        else:
            night = day - DAY if index < first else day
            a = anchor(observations.setting, night)
            if index == evening:
                return a
            b = anchor(observations.rising, night + DAY)
            parts = row[evening - first :]
            pos = (index - evening) % 12
        if b <= a:
            raise ValueError("unordered_solar_anchors")
        return a + (b - a) * (sum(parts[:pos]) / sum(parts))

    s = season(day)
    if not s:
        return start(1)
    other = start(0 if s > 0 else 2)
    if abs(s) == 1:
        return other
    base = start(1)
    return base + (other - base) * abs(s)


def live(now: datetime, observations: SolarTimes, weights: Weights = STANDARD) -> Phase | None:
    if now.utcoffset() is None:
        return None
    now = now.astimezone(UTC)
    today = now.astimezone(ZONE).date()
    for day in (today, today - DAY):
        previous = None
        for i in range(13):
            try:
                stamp = boundary(day + DAY if i == 12 else day, i % 12, observations, weights)
            except ValueError:
                previous = None
                continue
            if previous is not None and previous <= now < stamp:
                return Phase(day, PHASES[i - 1], MAIN[i - 1], previous, stamp)
            previous = stamp
    return None


@lru_cache(maxsize=1024)
def local_sun(day: date, site: tuple[float, float]) -> tuple[datetime, datetime]:
    lat, lon = site
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise ValueError("invalid_site")
    observer = Observer(lat, lon)
    return sunrise(observer, day, ZONE), sunset(observer, day, ZONE)


def series(day: date, site: tuple[float, float]) -> SolarTimes:
    times = SolarTimes({}, {})
    for d in (day - DAY, day, day + DAY):
        times.rising[d], times.setting[d] = local_sun(d, site)
    return times


def wake_limit(
    day: date,
    observations: SolarTimes,
    site: tuple[float, float] | None,
    weights: Weights = STANDARD,
) -> Floor:
    try:
        return Floor(boundary(day, 0, observations, weights), "sun2", False)
    except ValueError:
        if site is not None:
            try:
                return Floor(boundary(day, 0, series(day, site), weights), "astronomy", True)
            except ValueError:
                pass
        return Floor(datetime.combine(day, time(5, 35), ZONE).astimezone(UTC), "fallback", True)


SITE: tuple[float, float] | None = None
FORMS = ("summer", "transition", "winter")


def set_site(config: Any) -> None:
    global SITE
    if isinstance(config, dict):
        lat, lon = config.get("latitude"), config.get("longitude")
        if (
            isinstance(lat, (float, int))
            and isinstance(lon, (float, int))
            and -90 <= lat <= 90
            and -180 <= lon <= 180
        ):
            SITE = (lat, lon)


def configured(parameters: dict[str, Any]) -> Weights:
    return tuple(
        tuple(parameters.get(f"{form}_{i}", part) for i, part in enumerate(row))
        for form, row in zip(FORMS, STANDARD, strict=True)
    )


@lru_cache(maxsize=32)
def check_year(year: int, site: tuple[float, float], weights: Weights, minimum: int = 30) -> None:
    if (
        len(weights) != 3
        or any(
            len(row) != 12 or not isfinite(sum(row)) or any(not isfinite(x) or x <= 0 for x in row)
            for row in weights
        )
        or minimum <= 0
    ):
        raise ValueError("invalid_solar_weights")
    day = date(year, 1, 1)
    while day.year == year:
        times = series(day, site)
        starts = [boundary(day, i, times, weights) for i in range(12)]
        starts.append(boundary(day + DAY, 0, times, weights))
        for i, (a, b) in enumerate(zip(starts, starts[1:], strict=False)):
            if b - a < timedelta(minutes=minimum):
                raise ValueError(f"{day} {PHASES[i]} {(b - a).total_seconds() / 60:.1f} min")
        day += DAY
