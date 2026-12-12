"""Small, bounded projections of the published state. No work on the writer lane."""

import math
import re
from datetime import datetime
from itertools import islice
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from .runtime import Runtime


class Empty(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Page(Empty):
    offset: int = Field(default=0, ge=0, le=100000)
    limit: int = Field(default=10, ge=1, le=25)


class Contract(Empty):
    id: str = Field(pattern=r"^[a-z][a-z0-9_.-]{0,127}$")
    field: str | None = Field(default=None, pattern=r"^[a-z][a-z0-9_.-]{0,127}$")


TOOLS: dict[str, tuple[type[Empty], str]] = {
    "zustand": (Empty, "Betriebszustand und Bestätigung der Prisma-Veröffentlichung."),
    "vertraege": (
        Page,
        "Logische Vertrags-IDs, Verfügbarkeit und Qualität der aktuellen Veröffentlichung.",
    ),
    "vertrag": (Contract, "Status, Zeit, Qualität und freigegebene skalare Werte eines Vertrags."),
    "regel_erklaerung": (
        Contract,
        "Veröffentlichte Qualitätsbefunde und Anzahl der Belege je Feld.",
    ),
    "herkunft": (
        Contract,
        "Explizit ausgewiesene Herkunft eines Vertrags, ohne Benutzerkennungen.",
    ),
    "luecken": (Page, "Zeitpunkte und Kategorien aktuell verfügbarer Historienlücken."),
}

_PRIVATE = re.compile(
    r"password|secret|token|key|credential|installation|title|media|user_id|url|address|latitude|longitude",
    re.I,
)
_STATUS = {
    "valid",
    "held",
    "stale",
    "unknown",
    "not_applicable",
    "unavailable",
    "invalid",
    "healthy",
    "degraded",
    "missing",
    "fresh",
    "expired",
    "conflict",
    "source_conflict",
    "error",
    "ok",
    "warning",
    "uncertain",
    "disabled",
    "unhealthy",
    "failed",
    "pending",
    "bad",
    "good",
}
_ORIGIN = {"known_automatic", "known_user", "unknown", "unattributed", "ha_user"}


def _id(name: str) -> bool:
    return bool(re.fullmatch(r"[a-z][a-z0-9_.-]{0,127}", name) and not _PRIVATE.search(name))


def _label(value: object, allowed: set[str] = _STATUS) -> str | None:
    return value if isinstance(value, str) and value in allowed else None


def _timestamp(value: object) -> str | None:
    if isinstance(value, str):
        try:
            stamp = datetime.fromisoformat(value)
            if stamp.tzinfo is not None:
                return stamp.isoformat()
        except ValueError:
            pass
    return None


def _field(field: dict[str, Any], include: bool) -> dict[str, Any]:
    result: dict[str, Any] = {
        "status": _label(field.get("status")),
        "quality": _label(field.get("quality")),
        "freshness": _label(field.get("freshness")),
        "since_at": _timestamp(field.get("since_at")),
        "measured_at": _timestamp(field.get("measured_at")),
        "evidence_count": len(field.get("evidence") or []),
        "reasons": [
            _label(
                reason,
                _STATUS
                | {
                    "no_source",
                    "no_data",
                    "timeout",
                    "not_ready",
                    "grace_period",
                    "out_of_range",
                    "no_evidence",
                    "invalid_value",
                },
            )
            or "other"
            for reason in (field.get("reasons") or [])[:8]
        ],
    }
    value = field.get("value")
    if include:
        if (
            value is None
            or type(value) is bool
            or (type(value) in (float, int) and math.isfinite(value))
        ):
            result["value"] = value
        else:
            result["value_redacted"] = True
    return result


def diagnose(runtime: Runtime, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    args = TOOLS[name][0].model_validate(arguments)
    state = runtime.state
    published = runtime.confirmed and runtime.ready
    result: dict[str, Any] = {
        "ready": runtime.ready,
        "publication_confirmed": runtime.confirmed,
        "publication_seq": state.publication_seq,
        "registry_revision": state.active_revision,
    }
    if name == "zustand":
        result.update(
            persistence=runtime.persistence,
            projection_paused=runtime.projection_paused,
            startup_attempts=runtime.startup_attempts,
        )
        return result
    if not published:
        raise RuntimeError("Publication unavailable")
    if isinstance(args, Page):
        table = "history_gap" if name == "luecken" else "contract_state_current"
        # Bypass mutable row leases, like Runtime.snapshot. Bound work to one page.
        items = dict.items(state.tables[table])
        rows: list[dict[str, Any]] = []
        for key, entry in islice(items, args.offset, args.offset + args.limit):
            if name == "luecken":
                rows.append(
                    {
                        "at": _timestamp(entry.get("at")),
                        "reason": _label(
                            entry.get("reason"),
                            {
                                "db_outage",
                                "database_older_than_last_shutdown",
                                "unclean_shutdown",
                                "restart",
                                "startup",
                                "storage_unavailable",
                            },
                        )
                        or "other",
                    }
                )
            elif _id(key):
                rows.append(
                    {
                        "id": key,
                        "available": entry.get("available") is True,
                        "health": _label(entry.get("contract_health")),
                    }
                )
        end = args.offset + args.limit
        result.update(items=rows, next_offset=end if len(items) > end else None)
        return result
    if not isinstance(args, Contract) or not _id(args.id):
        raise ValueError("Invalid contract")
    row = state.peek("contract_state_current", args.id)
    if row is None or row.get("enabled") is False:
        raise ValueError("Contract unavailable")
    result.update(
        id=args.id,
        health=_label(row.get("contract_health")),
        available=row.get("available") is True,
        published_at=_timestamp(row.get("published_at")),
    )
    fields = row.get("fields") or {}
    if args.field is not None:
        if not _id(args.field) or args.field not in fields:
            raise ValueError("Field unavailable")
        fields = {args.field: fields[args.field]}
    if name == "herkunft":
        result["origins"] = {
            key: _label(field.get("value"), _ORIGIN)
            for key, field in fields.items()
            if key in {"origin", "attribution", "origin_kind"}
        }
        return result
    result["fields"] = {
        key: _field(field, name == "vertrag")
        for key, field in islice(fields.items(), 32)
        if _id(key)
    }
    result["truncated"] = len(fields) > 32
    return result
