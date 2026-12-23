"""Wake rule and parameter registrations."""

from datetime import date, datetime, timedelta
from typing import Any
from uuid import uuid4

from core_contracts import declarative_models as dm
from core_contracts import slots
from core_contracts.extensions.wake import phases as phases
from core_contracts.extensions.wake.day import check_day, day_preview, evaluate_day
from core_contracts.extensions.wake.legacy import WakeSettings as LegacySettings
from core_contracts.extensions.wake.operator import build_plan, local_start, manual_target
from core_contracts.extensions.wake.settings import PhaseWakeSettings, WakeSettings
from core_contracts.extensions.wake.upgrade import upgrade
from core_contracts.model import canonical, utc
from core_contracts.quality import ReasonCode, unknown
from core_contracts.rules.wake import WakeException


def check(
    rule: dm.WakePlanRule, definition: Any, inputs: Any, args: Any, require: Any, scalar: Any
) -> Any:
    wake_declaration = definition.parameter_schema.get(rule.settings_parameter)
    if not wake_declaration or wake_declaration.structured_schema not in {
        "wake_planning_v1",
        "wake_planning_v2",
        "wake_planning_v3",
    }:
        raise ValueError("wake_settings_parameter_required")
    for name, wake_kind in (
        (rule.date_input, "text"),
        (rule.calendar_input, "object"),
        (rule.holidays_input, "object"),
    ):
        if name not in inputs or inputs[name].type != wake_kind:
            raise ValueError("wake_input_required")
    if rule.exception_input and (
        rule.exception_input not in inputs or inputs[rule.exception_input].type != "object"
    ):
        raise ValueError("wake_exception_input_required")
    require(args[0], scalar("timestamp"))
    return scalar(
        "timestamp"
        if rule.field in {"next_wake_start", "window_start", "window_end", "floor_at"}
        else "bool"
        if rule.field in ("minimum_sleep_applied", "floor_provisional")
        else "text"
    )


def evaluate(evaluation: Any, rule: dm.WakePlanRule) -> Any:
    if rule.id not in evaluation.plans:
        state = evaluation.machine_snapshot()
        raw = evaluation.parameters[rule.settings_parameter]
        legacy = (
            evaluation.definition.parameter_schema[rule.settings_parameter].structured_schema
            == "wake_planning_v1"
        )
        previous = LegacySettings.model_validate(raw).model_dump(mode="json") if legacy else None
        settings = WakeSettings.model_validate(
            {**previous, "vacation_pattern": [previous["vacation_pattern"]]} if previous else raw
        )
        plan_result = build_plan(
            settings,
            evaluation.now,
            evaluation.inputs[rule.calendar_input],
            evaluation.inputs[rule.holidays_input],
            evaluation.inputs[rule.date_input],
            evaluation.evaluate(rule.sleep_since),
            evaluation.inputs.get(rule.exception_input) if rule.exception_input else None,
            state.consumed_absolute if state else (),
            legacy_settings=previous,
            limits=evaluation.inputs.get("wake_limits")
            or (
                unknown(ReasonCode.INPUT_ABSENT, "wake_limits", evaluation.now)
                if any(i.name == "wake_limits" for i in evaluation.definition.inputs)
                else None
            ),
            catch_up=bool(not legacy and state and state.state in ("pre_sleep", "sleep")),
        )
        if state and evaluation.context and state.state in ("pre_sleep", "sleep"):
            from core_contracts.clock import berlin_zone
            from core_contracts.quality import FieldValue

            today = evaluation.now.astimezone(berlin_zone()).date().isoformat()
            planned = plan_result.get("next_wake_start")
            target = (
                datetime.fromisoformat(planned.value)
                if planned and planned.usable(evaluation.now)
                else None
            )
            pending = state.pending_plan
            if (
                pending
                and pending.get("plan_date", "") < today
                and "all" not in plan_result
                and pending.get("minimum_sleep_applied")
            ):
                carried = datetime.fromisoformat(pending["next_wake_start"])
                if carried + timedelta(hours=1) > evaluation.now and (
                    not target or carried < target
                ):
                    for name, val in pending.items():
                        plan_result[name] = FieldValue(status="valid", quality="healthy", value=val)
        evaluation.plans[rule.id] = plan_result
    plan = evaluation.plans[rule.id]
    due(evaluation, rule, plan)
    return plan.get(rule.field, plan.get("all")) or unknown(
        ReasonCode.EVALUATION_ERROR, "wake_plan", evaluation.now
    )


def due(evaluation: Any, rule: dm.WakePlanRule, plan: Any) -> None:
    if evaluation.context:
        due = evaluation.context.node.setdefault("clock_due", [])
        planned = plan.get("next_wake_start")
        if planned and planned.usable(evaluation.now):
            at = datetime.fromisoformat(planned.value) + timedelta(microseconds=1)
            if at > evaluation.now and at.isoformat() not in due:
                due.append(at.isoformat())
        for name in (rule.calendar_input, rule.holidays_input):
            cache = evaluation.inputs[name]
            if cache.usable(evaluation.now) and isinstance(cache.value, dict):
                expires = cache.value.get("expires_at")
                if isinstance(expires, str) and datetime.fromisoformat(expires) > evaluation.now:
                    if expires not in due:
                        due.append(expires)
        coverage = evaluation.inputs[rule.holidays_input].calendar_coverage
        if coverage:
            for at in (coverage.before, coverage.expires_at):
                stamp = at.isoformat()
                if at > evaluation.now and stamp not in due:
                    due.append(stamp)


def children(rule: dm.WakePlanRule) -> list[tuple[str, Any]]:
    return [("sleep_since", rule.sleep_since)]


def validate(rule: dm.WakePlanRule, plans: dict[str, str], issues: Any, error: Any) -> None:
    identity = canonical(rule.model_dump(exclude={"field"}))
    if rule.id in plans and plans[rule.id] != identity:
        issues.append(error("conflicting_plan_id", "/rules"))
    plans[rule.id] = identity


def manual(normalized: Any, end: datetime | None, now: datetime) -> tuple[Any, datetime]:
    exception = WakeException.model_validate(normalized)
    maximum_end = utc(local_start(date.fromisoformat(exception.date) + timedelta(days=1)))
    if end is not None and end != maximum_end:
        raise ValueError("exception_expiry")
    if not exception.skip:
        target = manual_target(exception.model_copy(update={"target_utc": None}))
        if target < now:
            raise ValueError("wake_time_past")
        exception = exception.model_copy(
            update={"target_utc": target.isoformat(), "exception_id": str(uuid4())}
        )
        maximum_end = max(maximum_end, target + timedelta(hours=1))
    if maximum_end <= now:
        raise ValueError("exception_expiry")
    end = maximum_end
    normalized = exception.model_dump(mode="json", exclude_none=True)
    return normalized, end


def calendar_day(runtime: Any, state: Any, config: Any, query: Any) -> dict[str, Any]:
    return day_preview(runtime, state, config, date.fromisoformat(query.get("date", "")))


slots.VIEWS["sources/calendar-day"] = calendar_day
slots.CONFIGURATION["sleep_upgrade"] = upgrade
slots.RULES[dm.SleepParameterRule] = slots.Rule(
    check=check_day,
    evaluate=evaluate_day,
    children=lambda rule: [],
    due=lambda *args: None,
    minimum_language=6,
)
slots.PARAMETER_MODELS["wake_planning_v1"] = LegacySettings
slots.PARAMETER_MODELS["wake_planning_v2"] = WakeSettings
slots.PARAMETER_MODELS["wake_planning_v3"] = PhaseWakeSettings
slots.RULES[dm.WakePlanRule] = slots.Rule(
    check=check,
    evaluate=evaluate,
    children=children,
    due=due,
    validate=validate,
    minimum_language=6,
)
slots.RULES[WakeException] = slots.Rule(manual=manual, manual_schema="wake_exception_v1")
