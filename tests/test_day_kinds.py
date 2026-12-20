from datetime import date, timedelta

from core_contracts.extensions.wake.operator import day_reasons, local_start
from core_contracts.extensions.wake.settings import WakeSettings
from core_contracts.extensions.wake.wake_config import default_config


def settings(**overrides):
    raw = default_config().to_dict()
    return WakeSettings.model_validate(
        {**{k: v for k, v in raw.items() if k in WakeSettings.model_fields}, **overrides}
    )


def test_priority_and_exclusive_end():
    day = date(2028, 1, 1)
    cfg = settings(absent_pattern=["*away*"])

    def event(summary):
        return dict(
            all_day=True,
            summary=summary,
            start=local_start(day),
            end=local_start(day + timedelta(days=2)),
            key=summary,
        )

    events = [event("Away"), event("krank"), event("URLAUB")]
    holidays = [event("holiday")]
    for expected in ["absent", "sick", "vacation", "holiday", "weekend"]:
        for delta in (0, 1):
            reasons = day_reasons(cfg, events, holidays, day + timedelta(days=delta))
            assert next(iter(reasons)) == expected
            assert "weekend" in reasons
            assert "Away" not in str(reasons)
        assert list(day_reasons(cfg, events, holidays, day + timedelta(days=2))) == ["workday"]
        if events:
            events.pop(0)
        else:
            holidays.clear()


def test_preserve_patterns():
    cfg = settings(vacation_pattern=[" *Krank* ", "*krank*", "*Urlaub*", "*Other*"])
    assert cfg.lists() == {"vacation": ["*Urlaub*", "*Other*"], "sick": ["*Krank*"], "absent": []}
    assert settings(vacation_pattern=[], sick_pattern=[]).lists() == {
        "vacation": [],
        "sick": [],
        "absent": [],
    }
    assert WakeSettings.model_validate_json(cfg.model_dump_json()).lists() == cfg.lists()
