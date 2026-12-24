"""Consumer facts derived from one revision of logical bindings."""

from datetime import datetime, timedelta
from typing import Any, Literal, Self

from pydantic import Field, model_validator

from . import declarative_models as dm
from . import manual_change, motion, slots
from .clock import berlin_zone
from .media_lead import lead
from .model import Model, checksum
from .quality import FieldValue, ReasonCode, derive, unknown


class Point(Model):
    level: float = Field(ge=0, le=255)
    lux: float = Field(ge=0, allow_inf_nan=False)


class Contribution(Model):
    lamps: list[str] = Field(min_length=1, max_length=64)
    points: list[Point] = Field(min_length=1, max_length=256)

    @model_validator(mode="after")
    def ordered(self) -> Self:
        levels = [p.level for p in self.points]
        if len(set(self.lamps)) != len(self.lamps) or levels != sorted(set(levels)):
            raise ValueError("ambiguous_calibration")
        return self

    def at(self, level: float) -> float:
        for i, p in enumerate(self.points):
            if p.level == level:
                return p.lux
            if i and p.level > level:
                q = self.points[i - 1]
                if q.level < level:
                    return q.lux + (level - q.level) * (p.lux - q.lux) / (p.level - q.level)
        raise ValueError("outside_calibration")


class Meter(Model):
    dark: float = Field(default=40, ge=0)
    bright: float = Field(default=90, ge=0)
    smoothing_s: int = Field(default=0, ge=0, le=3600)
    calibration: list[Contribution] = Field(default_factory=list, max_length=64)

    @model_validator(mode="after")
    def bounds(self) -> Self:
        if self.bright < self.dark:
            raise ValueError("invalid_hysteresis")
        return self

    def daylight(self, lux: float, lights: dict[str, float]) -> float:
        used: set[str] = set()
        for curve in self.calibration:
            if not lights.keys() >= set(curve.lamps):
                continue
            levels = {lights[name] for name in curve.lamps}
            if len(levels) != 1 or used.intersection(curve.lamps):
                raise ValueError("ambiguous_calibration")
            lux -= curve.at(levels.pop())
            used.update(curve.lamps)
        if used != lights.keys():
            raise ValueError("missing_calibration")
        return max(0.0, lux)


class Room(Model):
    room: Literal["living", "hall", "bath"]
    primary: Meter = Field(default_factory=Meter)
    secondary: Meter = Field(default_factory=Meter)
    hall: Meter = Field(default_factory=lambda: Meter(dark=100, bright=100))
    winter: Meter = Field(default_factory=lambda: Meter(dark=250, bright=400))
    transition: Meter = Field(default_factory=lambda: Meter(dark=350, bright=500))
    summer: Meter = Field(default_factory=lambda: Meter(dark=400, bright=550))
    bright_seconds: int = Field(default=300, ge=0, le=86400)


def targets(contract: Any, registry: Any) -> str:
    sources = {item.ref for item in contract.inputs}
    bindings = [b for b in registry.bindings if b.source_id in sources]
    entities = {b.adapter.ha_entity_id for b in bindings}
    if not sources or len(bindings) != len(sources) or len(entities) != 1 or None in entities:
        raise ValueError("resource_target_mismatch")
    return str(entities.pop())


def resource(ev: Any) -> dict[str, FieldValue]:
    ctx = ev.context
    if not ctx or not ctx.registry:
        return {}
    targets(ctx.contract, ctx.registry)
    revision = ctx.state.active_revision
    key = ctx.contract.contract_id
    primary = "power" if ev.definition.type_id == "resource.light" else "position"
    values = {name: v for name, v in ev.inputs.items() if v.usable(ev.now) and v.status == "valid"}
    actual = values.get(primary)
    if actual and primary == "position" and not 0 <= actual.value <= 100:
        return {}
    out = {
        "resource_id": derive(key, [], ev.now),
        "binding_revision": derive(str(revision), [], ev.now),
        "reachable": derive(actual is not None, [], ev.now),
    }
    if (
        ctx.origin in {"restore", "snapshot"}
        or not actual
        or ctx.node.get("resource_revision") != revision
    ):
        ctx.node.pop("manual_change", None)
    ctx.node["resource_revision"] = revision
    if not actual:
        return out
    out["value"] = actual
    snapshot = {name: v.value for name, v in values.items()}
    snapshot.update(
        resource=key,
        revision=revision,
        fields={
            n: {
                "status": v.status,
                "quality": v.quality,
                "at": v.measured_at.isoformat() if v.measured_at else None,
            }
            for n, v in ev.inputs.items()
        },
    )
    out["snapshot"] = derive(snapshot, [actual], ev.now)
    tracked = {primary, "brightness", "kelvin", "color", "color_mode", "movement"}
    sources = {i.ref for i in ctx.contract.inputs if i.name in tracked and i.name in values}
    if (
        ctx.origin not in {"restore", "snapshot"}
        and ctx.event
        and any(ctx.event.reference in v.evidence for n, v in values.items() if n in tracked)
    ):
        manual_change.remember(ctx, sources)
    raw = ctx.node.get("manual_change")
    if raw:
        change = manual_change.Change.model_validate(raw)
        out["observed_at"] = derive(change.changed_at.isoformat(), [actual], ev.now)
        out["observation_id"] = derive(checksum([key, revision, change.evidence]), [actual], ev.now)
        pending = manual_change.due({}, ctx.node, ev.now)
        if pending:
            ctx.node.setdefault("clock_due", []).append(pending.isoformat())
            out["origin"] = unknown(ReasonCode.ATTRIBUTION_PENDING, key, ev.now)
        elif change.automatic:
            out["origin"] = derive("automatic", [actual], ev.now)
            if change.producer_id:
                out["producer_id"] = derive(change.producer_id, [actual], ev.now)
        elif change.has_ha_user:
            out["origin"] = derive("manual", [actual], ev.now)
    return out


def group(ev: Any) -> dict[str, FieldValue]:
    refs = (
        {i.name: i.ref.removesuffix(".snapshot") for i in ev.context.contract.inputs}
        if ev.context
        else {}
    )
    members = {
        refs.get(k, k): v.value.get("power")
        if v.usable(ev.now) and isinstance(v.value, dict)
        else None
        for k, v in ev.inputs.items()
        if ev.context is None or k in refs
    }
    on = sum(v is True for v in members.values())
    off = sum(v is False for v in members.values())
    total = len(members)
    reach = "all" if on + off == total else "partial" if on + off else "none"
    state = "all" if on == total else "none" if off == total else "partial" if on and off else None
    data = {"reachability": reach, "members": members, "value": state}
    return {
        k: derive(v, [], ev.now).model_copy(
            update={"quality": "healthy" if reach == "all" else "degraded"}
        )
        for k, v in data.items()
        if v is not None
    }


def raw_readings(ev: Any) -> dict[str, FieldValue]:
    """What each meter read before any lamp is taken off, with its time and quality (#330).

    A meter the room does not have is not applicable; a connected one without a
    reading stays unknown.
    """
    contract = getattr(ev.context, "contract", None)
    connected = {item.name for item in contract.inputs} if contract else set(ev.inputs)
    found = {}
    for name in ("primary", "secondary", "outdoor"):
        signal = ev.inputs.get(name)
        if name not in connected:
            found["raw_" + name] = FieldValue(
                status="not_applicable", quality="healthy", positively_not_applicable=True
            )
        elif signal and signal.usable(ev.now) and signal.value >= 0:
            found["raw_" + name] = derive(signal.value, [signal], ev.now)
    return found


def darkness(ev: Any) -> dict[str, FieldValue]:
    cfg = Room.model_validate(ev.parameters["measurement"])
    now = ev.now
    memory = ev.context.node.setdefault("room_lux", {}) if ev.context else {}
    # Independent of the decision: a missing lamp curve must not hide a reading.
    raw = raw_readings(ev)
    if cfg.room == "bath":
        return {**raw, "value": derive(True, [], now), "reason": derive("bath", [], now)}
    month = now.astimezone(berlin_zone()).month
    outdoor = (
        cfg.winter if month in (12, 1, 2) else cfg.summer if month in (6, 7, 8) else cfg.transition
    )
    sources = (
        [("primary", cfg.hall)]
        if cfg.room == "hall"
        else [("primary", cfg.primary), ("secondary", cfg.secondary), ("outdoor", outdoor)]
    )
    failures = []
    for name, meter in sources:
        signal = ev.inputs.get(name)
        if not signal or not signal.usable(now) or signal.value < 0:
            failures.append(name + "_missing")
            continue
        try:
            active = {}
            if name != "outdoor":
                for slot, v in ev.inputs.items():
                    if not slot.startswith("lamp_") or (
                        ev.context
                        and hasattr(ev.context, "contract")
                        and not any(i.name == slot for i in ev.context.contract.inputs)
                    ):
                        continue
                    if (
                        not v.usable(now)
                        or not isinstance(v.value, dict)
                        or type(v.value.get("power")) is not bool
                    ):
                        raise ValueError("lamp_unknown")
                    lamp = v.value
                    if lamp["power"]:
                        active[lamp["resource"]] = (
                            255 if lamp.get("color_mode") == "onoff" else lamp["brightness"]
                        )
            lux = meter.daylight(signal.value, active)
        except KeyError, ValueError, TypeError:
            failures.append(name + "_calibration")
            continue
        if memory.get("source") != name or (ev.context and ev.context.origin == "restore"):
            memory.clear()
            memory["source"] = name
        if meter.smoothing_s and "at" in memory:
            alpha = min(
                1.0,
                max(
                    0.0,
                    (now - datetime.fromisoformat(memory["at"])).total_seconds()
                    / meter.smoothing_s,
                ),
            )
            lux = memory["lux"] + alpha * (lux - memory["lux"])
        memory.update(at=now.isoformat(), lux=lux)
        if lux <= meter.bright:
            memory.pop("since", None)
        if lux < meter.dark:
            memory["dark"] = True
        elif lux > meter.bright or cfg.room == "hall" and lux == meter.bright:
            since = memory.setdefault("since", now.isoformat())
            end = datetime.fromisoformat(since) + timedelta(
                seconds=0 if cfg.room == "hall" else cfg.bright_seconds
            )
            if now >= end:
                memory["dark"] = False
            elif ev.context:
                ev.context.node.setdefault("clock_due", []).append(end.isoformat())
        result = {"value": memory.get("dark"), "lux": lux, "reason": ",".join([*failures, name])}
        return raw | {
            k: derive(v, [signal], now).model_copy(
                update={"quality": "degraded" if failures else signal.quality}
            )
            for k, v in result.items()
            if v is not None
        }
    memory.clear()
    return raw | {
        "reason": derive(",".join(failures), [], now).model_copy(update={"quality": "degraded"})
    }


HANDLERS = {
    "media.lead_device": lead,
    "presence.hallway": motion.hallway,
    "activity.homeoffice": motion.homeoffice,
    "activity.work_light": motion.work_light,
    "resource.light": resource,
    "resource.cover": resource,
    "light.group": group,
    "room.dark": darkness,
}


def check(
    rule: dm.ResourceRule, definition: Any, inputs: Any, args: Any, require: Any, scalar: Any
) -> Any:
    kind = definition.type_id
    if kind not in HANDLERS or rule.field not in definition.output_schema.fields:
        raise ValueError("unsupported_resource")
    if kind == "light.group" and (not inputs or any(i.type != "object" for i in inputs.values())):
        raise ValueError("invalid_group")
    return definition.output_schema.fields[rule.field]


def evaluate(ev: Any, rule: dm.ResourceRule) -> FieldValue:
    if "$facts" not in ev.plans:
        try:
            ev.plans["$facts"] = HANDLERS[ev.definition.type_id](ev)
        except KeyError, TypeError, ValueError, OverflowError:
            ev.plans["$facts"] = {}
    return ev.plans["$facts"].get(rule.field) or unknown(
        ReasonCode.INPUT_UNKNOWN, rule.field, ev.now
    )


slots.PARAMETER_MODELS["room_lux_v1"] = Room
slots.RULES[dm.ResourceRule] = slots.Rule(
    check=check,
    evaluate=evaluate,
    children=lambda rule: [],
    due=lambda *args: None,
    minimum_language=6,
)
