import csv
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path

import pytest

from core_contracts import solar as s

# Public reference point from #266, not the installation's location.
SITE = (51.256, 7.150)


def test_reference():
    with Path(__file__).with_name("fixtures").joinpath("m92-2027.csv").open(encoding="utf-8") as f:
        rows = list(csv.reader(f, delimiter=";"))[1:]
    assert len(rows) == 365
    for offset, row in enumerate(rows):
        day = date(2027, 1, 1) + offset * s.DAY
        assert row[0] == day.isoformat() and len(row) == 16
        solar = s.series(day, SITE)
        for i, stamp in enumerate(row[4:]):
            t = time.fromisoformat(stamp)
            expected = datetime.combine(day + s.DAY if i == 11 and t.hour < 12 else day, t, s.ZONE)
            actual = s.boundary(day, i, solar).astimezone(s.ZONE)
            assert (
                abs((actual.replace(second=0, microsecond=0) - expected).total_seconds()) <= 60
            ), (day, i, actual, expected)


@pytest.mark.parametrize("year", [2027, 2028])
def test_every_boundary(year):
    s.check_year(year, SITE, s.STANDARD)
    day = date(year, 1, 1)
    while day.year == year:
        times = s.series(day, SITE)
        for i, name in enumerate(s.PHASES):
            start = s.boundary(day, i, times)
            for delta in (-1, 0, 1):
                at = start + timedelta(seconds=delta)
                current = s.live(at, s.series(at.astimezone(s.ZONE).date(), SITE))
                assert current and current.detail == s.PHASES[i - 1 if delta < 0 else i], (
                    at,
                    name,
                    current,
                )
        day += s.DAY


def test_restart_and_floor():
    d = date(2028, 2, 29)
    now = datetime.combine(d, time(1), s.ZONE)
    full = s.series(d, SITE)
    partial = s.SolarTimes({d: full.rising[d]}, {d - s.DAY: full.setting[d - s.DAY]})
    assert s.live(now, partial) == s.live(now, full)
    assert s.live(now, partial).day == d - s.DAY
    missing = s.SolarTimes({}, {})
    assert s.live(now, missing) is None
    assert s.wake_limit(d, missing, SITE).at == s.wake_limit(d, full, SITE).at
    assert s.wake_limit(d, missing, SITE).provisional
    assert s.wake_limit(d, missing, None).at.astimezone(s.ZONE).time() == time(5, 35)
    assert s.live(now.astimezone(UTC), missing) is None


def test_invalid():
    for value in (0, 0.001, float("inf")):
        with pytest.raises(ValueError):
            s.check_year(2028, SITE, ((value, *s.STANDARD[0][1:]), *s.STANDARD[1:]))
