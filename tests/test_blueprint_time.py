"""Clock, evidence and quality vectors shared by blueprint evaluations."""

from datetime import UTC, datetime, timedelta

import pytest

from core_contracts.clock import FakeClock, berlin_utc, manual_berlin_utc
from core_contracts.evidence import Freshness, assess
from core_contracts.fusion import Fusion
from core_contracts.quality import FieldValue, Reason, ReasonCode, unknown
from core_contracts.temporal import Temporal, TemporalState, age
from tests.test_blueprint_evaluation import event

NOW = datetime(2026, 1, 1, 12, tzinfo=UTC)
TICK = timedelta(microseconds=1)


def test_civil_time_gap_fold_and_restart():
    missing = datetime(2026, 3, 29, 2, 30, tzinfo=UTC).replace(tzinfo=None)
    assert berlin_utc(missing) == datetime(2026, 3, 29, 1, tzinfo=UTC)
    with pytest.raises(ValueError, match="invalid_local_time"):
        manual_berlin_utc(missing)
    twice = missing.replace(month=10, day=25)
    with pytest.raises(ValueError, match="ambiguous_local_time"):
        manual_berlin_utc(twice)
    first = manual_berlin_utc(twice, fold=0)
    second = manual_berlin_utc(twice, fold=1)
    assert berlin_utc(twice) == first == datetime(2026, 10, 25, 0, 30, tzinfo=UTC)
    assert second == first + timedelta(hours=1)
    restored = FakeClock(datetime.fromisoformat(second.isoformat()))
    assert first < restored.now_utc() == second


@pytest.mark.parametrize(
    "date,end",
    [("2024-02-29", "2024-03-01"), ("2026-04-30", "2026-05-01"), ("2026-12-31", "2027-01-01")],
)
def test_local_calendar_window(date, end):
    start = manual_berlin_utc(datetime.fromisoformat(date))
    finish = berlin_utc(datetime.fromisoformat(end))
    value = FieldValue(
        status="valid", value=0, quality="healthy", valid_from=start, valid_until=finish
    )
    assert finish - start == timedelta(days=1)
    assert not value.usable(start - TICK) and value.fresh_evidence(start)
    assert value.fresh_evidence(finish - TICK) and not value.usable(finish)


def test_quality_vectors_and_priority(runtime):
    observed = event(runtime, "a", False, 3)
    policy = Freshness(mode="periodic_ttl", interval_s=5, future_tolerance_s=0)
    end = NOW + timedelta(seconds=5)
    valid = assess(observed, policy, end, observed.source_id)
    assert valid.fresh_evidence(end) and valid.value is False
    assert valid.evidence == (observed.reference,) and age(valid, end).value == 5
    stale = assess(observed, policy, end + TICK, observed.source_id)
    assert stale.status == "unknown" and stale.quality == "degraded" and stale.value is None
    assert stale.reasons[0].code == ReasonCode.INPUT_STALE and stale.evidence == valid.evidence
    held = FieldValue(
        status="held",
        value=0,
        quality="healthy",
        measured_at=NOW,
        evidence=valid.evidence,
        held_until=end,
        grace_declared=True,
        reasons=(Reason(code=ReasonCode.GRACE, since=NOW, input="a"),),
    )
    assert held.usable(end - TICK) and not held.usable(end) and not held.fresh_evidence(NOW)
    assert age(held, end - TICK).value == 4.999999
    unresolved = FieldValue(status="unresolved", quality="degraded", reasons=stale.reasons)
    excluded = FieldValue(
        status="not_applicable", quality="healthy", positively_not_applicable=True
    )
    for absent in (unresolved, excluded):
        assert not absent.usable(NOW) and absent.value is None and not absent.evidence
        assert age(absent, NOW).status == "unknown"
    fusion = Fusion()
    yes = valid.model_copy(update={"value": True})
    assert fusion.evaluate("first_usable", [valid, yes], NOW).value is False
    assert fusion.evaluate("latest", [valid, yes], NOW).reasons[0].code == ReasonCode.CONFLICT
    result = fusion.evaluate("all_true", [valid, unresolved], NOW)
    assert result.value is False and result.quality == "degraded"
    assert ReasonCode.PARTIAL_EVIDENCE in {r.code for r in result.reasons}


def test_interrupted_duration_needs_new_continuous_proof():
    tool = Temporal(TemporalState(fingerprint="condition"))
    yes = FieldValue(status="valid", value=True, quality="healthy", measured_at=NOW)
    assert tool.stable_for(yes, 5, NOW).value is False
    at = NOW + timedelta(seconds=4)
    assert tool.stable_for(unknown(ReasonCode.INPUT_STALE, "a", at), 5, at).status == "unknown"
    assert tool.stable_for(yes, 5, at + timedelta(seconds=1)).value is False
    assert tool.stable_for(yes, 5, at + timedelta(seconds=6)).value is True
