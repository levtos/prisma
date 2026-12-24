"""Daily values: weighted by time, honest about gaps, right on days of 23 and 25 hours."""

from datetime import UTC, date, datetime, timedelta

import pytest

from core_contracts.history_days import condense_day, cutoff, day_start

DAY = date(2026, 5, 4)
START, END = day_start(DAY), day_start(DAY + timedelta(days=1))


def at(hours, day=START):
    return day + timedelta(hours=hours)


def answer(hours, value, status="valid", epoch="e", day=START):
    return at(hours, day), epoch, {"value": (status, value)}


def running(_epoch):
    return None


def test_an_average_counts_how_long_a_value_was_true():
    values, carry = condense_day(
        START, END, None, [answer(0, 10), answer(6, 30.5), answer(18, 0)], running
    )
    assert values["value"] == {
        "known_s": 86400.0,
        "gaps": [],
        "average": (10 * 6 + 30.5 * 12) / 24,
        "minimum": 0,
        "minimum_at": at(18).isoformat(),
        "maximum": 30.5,
        "maximum_at": at(6).isoformat(),
    }
    # Without any row the next day still has the last value, all day long.
    following, _ = condense_day(END, END + timedelta(days=1), carry, [], running)
    assert following["value"]["average"] == 0 and following["value"]["known_s"] == 86400


def test_time_without_a_value_counts_for_nothing_and_stays_visible():
    rows = [answer(6, 10), answer(12, None, "unknown"), answer(14, None, "unresolved")]
    values, carry = condense_day(START, END, None, [*rows, answer(18, 20, "held")], running)
    assert values["value"]["known_s"] == 12 * 3600
    assert values["value"]["average"] == 15
    assert values["value"]["gaps"] == [
        [START.isoformat(), at(6).isoformat()],
        [at(12).isoformat(), at(18).isoformat()],
    ]
    # A run that ended at 20 o'clock says nothing about the hours after it.
    values, carry = condense_day(START, END, None, [answer(0, 10)], {"e": at(20)}.get)
    assert values["value"]["known_s"] == 20 * 3600
    values, carry = condense_day(END, END + timedelta(days=1), carry, [], {"e": at(20)}.get)
    assert values["value"] == {
        "known_s": 0,
        "gaps": [[END.isoformat(), (END + timedelta(days=1)).isoformat()]],
    }
    values, _ = condense_day(
        END + timedelta(days=1),
        END + timedelta(days=2),
        carry,
        [answer(48 + 5, 7, epoch="next")],
        {"e": at(20)}.get,
    )
    assert values["value"]["known_s"] == 19 * 3600 and values["value"]["average"] == 7


def test_everything_else_keeps_each_change_and_only_changes():
    rows = [
        answer(1, "home"),
        answer(2, "home"),
        answer(3, "away"),
        answer(3, "home"),
        answer(5, None, "unknown"),
        answer(6, "home"),
    ]
    values, carry = condense_day(START, END, None, rows, running)
    assert [(c["at"], c["status"], c["value"]) for c in values["value"]["changes"]] == [
        (at(1).isoformat(), "valid", "home"),
        (at(3).isoformat(), "valid", "away"),
        (at(3).isoformat(), "valid", "home"),
        (at(5).isoformat(), "unknown", None),
        (at(6).isoformat(), "valid", "home"),
    ]
    quiet, carry = condense_day(END, END + timedelta(days=1), carry, [], running)
    assert quiet == {}
    # True and 1 differ, also across midnight.
    values, carry = condense_day(START, END, None, [answer(1, True)], running)
    assert "changes" in values["value"]
    values, _ = condense_day(END, END + timedelta(days=1), carry, [answer(25, 1)], running)
    assert [c["value"] for c in values["value"]["changes"]] == [1]


def test_a_field_that_is_no_longer_answered_ends():
    rows = [
        (at(0), "e", {"old": ("valid", 5), "text": ("valid", "a")}),
        (at(12), "e", {"text": ("valid", "a")}),
    ]
    values, carry = condense_day(START, END, None, rows, running)
    assert values["old"]["known_s"] == 12 * 3600 and values["old"]["average"] == 5
    assert len(values["text"]["changes"]) == 1
    assert "old" not in carry["fields"]


@pytest.mark.parametrize(
    ("day", "hours"), [(date(2026, 3, 29), 23), (date(2026, 10, 25), 25), (DAY, 24)]
)
def test_a_day_lasts_as_long_as_the_calendar_says(day, hours):
    start, end = day_start(day), day_start(day + timedelta(days=1))
    assert end - start == timedelta(hours=hours)
    values, _ = condense_day(
        start, end, None, [answer(0, 0, day=start), answer(hours - 1, 100, day=start)], running
    )
    assert values["value"]["known_s"] == hours * 3600
    assert values["value"]["average"] == pytest.approx(100 / hours)


def test_the_last_365_days_stay_complete():
    # Half past midnight at home is still the evening before in UTC.
    assert cutoff(datetime(2026, 12, 23, 23, 30, tzinfo=UTC)) == date(2025, 12, 24)
    assert cutoff(datetime(2026, 12, 23, 22, 30, tzinfo=UTC)) == date(2025, 12, 23)
