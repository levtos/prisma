"""The read-only day phase views: plan of one day and the year check."""

from datetime import UTC, date, datetime
from uuid import uuid4

import pytest

from core_contracts import solar
from core_contracts.api import API
from core_contracts.day_phase_view import answer, day_plan, weights_from, year_check
from core_contracts.security import Tokens

from .test_solar import SITE

NOW = datetime(2027, 1, 20, 12, tzinfo=UTC)


@pytest.fixture
def site(monkeypatch):
    monkeypatch.setattr(solar, "SITE", SITE)


def test_day_plan_has_twelve_ordered_phases_between_two_sunrises_in_local_time():
    plan = day_plan(date(2027, 6, 21), solar.STANDARD, SITE)
    rows = plan["phases"]
    assert [row["phase"] for row in rows] == list(solar.PHASES)
    # Around the summer solstice the phases follow the summer form: they start within minutes of sunrise.
    assert (
        abs(
            (
                datetime.fromisoformat(rows[0]["start"]) - datetime.fromisoformat(plan["sunrise"])
            ).total_seconds()
        )
        < 600
    )
    assert all(a["end"] == b["start"] for a, b in zip(rows, rows[1:], strict=False))
    assert all(row["minutes"] > 0 for row in rows)
    assert plan["sunrise"].endswith("+02:00")


def test_weights_change_the_plan_and_the_standard_is_the_default():
    assert weights_from(None) == solar.STANDARD
    heavier = weights_from({"summer_0": 500})
    assert heavier[0][0] == 500 and heavier[1] == solar.STANDARD[1]
    standard = day_plan(date(2027, 6, 21), solar.STANDARD, SITE)["phases"][0]["minutes"]
    assert day_plan(date(2027, 6, 21), heavier, SITE)["phases"][0]["minutes"] > standard


@pytest.mark.parametrize(
    "parameters",
    [
        {"summer_12": 1},
        {"autumn_0": 1},
        {"summer_0": 0},
        {"summer_0": -1},
        {"summer_0": True},
        {"summer_0": "5"},
        {"summer_0": float("inf")},
        {"summer_0": float("nan")},
        [1],
    ],
)
def test_invalid_weights_are_refused(parameters):
    with pytest.raises(ValueError, match="invalid_solar_weights"):
        weights_from(parameters)


def test_year_check_reports_extremes_dst_changes_and_agrees_with_check_year():
    report = year_check(2027, solar.STANDARD, SITE)
    assert report["days"] == 365 and report["ok"] and report["problem_count"] == 0
    assert report["clock_changes"] == ["2027-03-28", "2027-10-31"]
    first = report["phases"][0]
    assert first["phase"] == "early_morning"
    assert first["earliest"]["value"] < first["latest"]["value"]
    assert first["shortest"]["value"] <= first["longest"]["value"]
    solar.check_year(2027, SITE, solar.STANDARD)  # the same weights pass the strict check
    assert year_check(2028, solar.STANDARD, SITE)["days"] == 366


def test_year_check_names_every_phase_that_is_too_short():
    weights = weights_from(
        {f"{form}_{i}": (0.001 if i == 3 else 100) for form in solar.FORMS for i in range(12)}
    )
    report = year_check(2027, weights, SITE)
    assert not report["ok"] and report["problem_count"] > 0
    assert all(
        problem["phase"] in solar.PHASES and problem["minutes"] < 30
        for problem in report["problems"]
    )
    assert len(report["problems"]) <= 50
    with pytest.raises(ValueError, match="min"):
        solar.check_year(2027, SITE, weights)  # the strict check refuses the same weights


def test_answer_without_a_site_says_so_and_with_a_site_defaults_to_today(site, monkeypatch):
    plan = answer({"kind": "day", "date": "2027-01-15"}, NOW)
    assert plan["available"] and plan["date"] == "2027-01-15" and len(plan["phases"]) == 12
    assert plan["standard"] == [list(row) for row in solar.STANDARD]
    assert answer({"kind": "day"}, NOW.replace(month=5, day=5))["date"] == "2027-05-05"
    monkeypatch.setattr(solar, "SITE", None)
    assert answer({"kind": "day"}, NOW) == {"available": False, "reason": "site_missing"}


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"kind": "month"},
        {"kind": "day", "extra": 1},
        {"kind": "day", "date": "x"},
        {"kind": "year", "year": "2027"},
        {"kind": "year", "year": 1800},
    ],
)
def test_answer_refuses_bad_requests(site, body):
    with pytest.raises(ValueError):
        answer(body, NOW)


async def test_route_is_admin_only_and_changes_nothing(
    runtime, aiohttp_client, tmp_path, monkeypatch
):
    monkeypatch.setattr(solar, "SITE", SITE)
    before = runtime.snapshot()
    client = await aiohttp_client(
        API(runtime, Tokens(tmp_path), str(uuid4()), ingress_address="127.0.0.1").application(
            ingress=True
        )
    )
    response = await client.post(
        "/api/v1/day-phase/plan", json={"kind": "day", "date": "2027-06-21"}
    )
    assert response.status == 200
    body = await response.json()
    assert len(body["phases"]) == 12 and body["available"] is True
    bad = await client.post(
        "/api/v1/day-phase/plan", json={"kind": "day", "parameters": {"summer_0": 0}}
    )
    assert bad.status == 400
    assert runtime.snapshot() == before
