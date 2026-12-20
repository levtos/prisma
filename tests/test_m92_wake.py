from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

from core_contracts.declarative_models import SleepParameterRule
from core_contracts.extensions.wake.day import evaluate_day
from core_contracts.extensions.wake.operator import build_plan
from core_contracts.quality import FieldValue

from .test_beta_wake import valid
from .test_day_kinds import settings


def test_limit_and_hand_time(monkeypatch):
    now = datetime(2027, 1, 4, 0, tzinfo=UTC)
    cache = valid(
        dict(
            window_start=(now - timedelta(days=1)).isoformat(),
            window_end=(now + timedelta(days=32)).isoformat(),
            fetched_at=now.isoformat(),
            expires_at=(now + timedelta(hours=1)).isoformat(),
            events=[],
        )
    )
    cfg = settings()
    cfg.profiles["weekday"] = cfg.profiles["weekday"].model_copy(update={"wake_time": "05:55"})

    def plan(limits, exception=None):
        return build_plan(
            cfg,
            now,
            cache,
            cache,
            valid("2027-01-04"),
            FieldValue(status="not_applicable", quality="healthy", positively_not_applicable=True),
            exception,
            limits=limits,
        )

    monkeypatch.setattr("core_contracts.solar.SITE", None)
    result = plan(valid({}))
    assert result["floor_source"].value == "fallback"
    assert result["next_wake_start"].value.startswith("2027-01-04T04:55")
    sun = valid(
        {"2027-01-04": {"source": "sun2", "at": "2027-01-04T05:30:00Z", "provisional": False}}
    )
    assert plan(sun)["next_wake_start"].value.startswith("2027-01-04T05:30")
    cache.value["window_end"] = (now + timedelta(days=1)).isoformat()
    cfg = settings(
        rules=[
            dict(id="first", name="Z", priority=200, wake_time="07:00", day_kinds=["workday"]),
            dict(id="second", name="A", priority=1, wake_time="09:00", day_kinds=["workday"]),
        ]
    )
    assert plan(sun)["next_wake_start"].value.startswith("2027-01-04T06:00")
    assert plan(sun, valid({"date": "2027-01-04", "wake_time": "03:00"}))[
        "next_wake_start"
    ].value.startswith("2027-01-04T02:00")


def test_permission_excludes_detail_morning():
    inputs = {"today_kind": valid("workday"), "today_workday": valid(True)}
    ev = SimpleNamespace(
        context=None, parameters={}, inputs=inputs, now=datetime(2027, 1, 4, 5, tzinfo=UTC)
    )
    rule = SleepParameterRule(op="sleep_parameter", field="permission")
    for phase, expected in [("night", True), ("early_morning", True), ("morning", False)]:
        inputs["phase"] = valid(phase)
        assert evaluate_day(ev, rule).value is expected
    inputs.update(phase=valid("early_morning"), today_kind=valid("absent"))
    assert evaluate_day(ev, rule).value is False
