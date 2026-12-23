from datetime import date, datetime, timedelta
from types import SimpleNamespace

from core_contracts.extensions.wake.day import day_preview
from core_contracts.extensions.wake.operator import ZONE
from core_contracts.extensions.wake.settings import WakeSettings
from core_contracts.extensions.wake.wake_config import default_config
from core_contracts.quality import FieldValue

NOW = datetime(2027, 12, 21, 8, tzinfo=ZONE)
DAY = date(2027, 12, 23)


def settings(**patterns):
    raw = default_config().to_dict()
    return {**{k: v for k, v in raw.items() if k in WakeSettings.model_fields}, **patterns}


def feed(*titles, fetched=NOW):
    events = [
        {
            "summary": title,
            "start": "2027-12-23T00:00:00+01:00",
            "end": "2027-12-24T00:00:00+01:00",
            "all_day": True,
            "key": title,
        }
        for title in titles
    ]
    value = {
        "window_start": "2027-12-20T00:00:00+01:00",
        "window_end": "2028-01-04T00:00:00+01:00",
        "fetched_at": fetched.isoformat(),
        "expires_at": (fetched + timedelta(days=1)).isoformat(),
        "events": events,
    }
    return FieldValue(status="valid", quality="healthy", value=value)


def preview(appointments, holidays, day=DAY):
    contracts = [
        SimpleNamespace(
            enabled=True,
            type_id="sleep.flow",
            parameters={
                "wake_settings": settings(
                    vacation_pattern=["*Urlaub*"], absent_pattern=["*Reise*"], sick_pattern=[]
                )
            },
            inputs=(),
        ),
        SimpleNamespace(
            enabled=True,
            type_id="day.context_at",
            parameters={},
            inputs=tuple(
                SimpleNamespace(name=name, ref=f"calendar.{name}")
                for name in ("date", "appointments", "holidays")
            ),
        ),
    ]
    runtime = SimpleNamespace(
        clock=SimpleNamespace(now_utc=lambda: NOW),
        _inputs=lambda *_: {"appointments": appointments, "holidays": holidays},
    )
    return day_preview(runtime, None, SimpleNamespace(contracts=contracts), day)


def test_every_matching_rule_is_named_in_order_without_event_titles():
    result = preview(feed("Urlaub privat", "Reise privat"), feed())
    assert result == {
        "date": "2027-12-23",
        "status": "known",
        "kinds": ["absent", "vacation"],
        "source_id": None,
    }
    assert "privat" not in str(result)


def test_a_day_outside_the_calendar_is_unknown_not_a_workday():
    assert preview(feed(), feed(), date(2028, 2, 1)) == {
        "date": "2028-02-01",
        "status": "unknown",
        "kinds": [],
        "source_id": "calendar.appointments",
    }
    stale = preview(feed(), feed(fetched=NOW - timedelta(days=2)))
    assert stale["status"] == "unknown" and stale["source_id"] == "calendar.holidays"


def test_without_a_sleep_flow_there_is_no_answer():
    runtime = SimpleNamespace()
    assert day_preview(runtime, None, None, DAY)["status"] == "unavailable"
