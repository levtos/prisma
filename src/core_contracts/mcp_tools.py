"""Small, bounded projections of the published state. No work on the writer lane."""

import math
import re
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from itertools import islice
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from .history import HistoryQuery
from .persistence import Store
from .quality import ReasonCode
from .runtime import Runtime


class Empty(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Page(Empty):
    offset: int = Field(default=0, ge=0, le=100000)
    limit: int = Field(default=10, ge=1, le=25)


class Contract(Empty):
    id: str = Field(pattern=r"^[a-z][a-z0-9_.-]{0,127}$")
    field: str | None = Field(default=None, pattern=r"^[a-z][a-z0-9_.-]{0,127}$")


HistoryReader = Callable[[dict[str, Any]], Awaitable[dict[str, Any]]]


class History(Empty):
    id: str = Field(max_length=128)
    field: str = Field(max_length=128)
    since: str = Field(max_length=40, description="ISO 8601 mit Zeitzone, einschließlich")
    until: str = Field(max_length=40, description="ISO 8601 mit Zeitzone, einschließlich")
    limit: int = Field(default=10, ge=1, le=20)

    def query(self) -> HistoryQuery:
        if not _id(self.id) or not _id(self.field):
            raise ValueError("Invalid field")
        start, end = datetime.fromisoformat(self.since), datetime.fromisoformat(self.until)
        if start.tzinfo is None or end.tzinfo is None:
            raise ValueError("Missing timezone")
        try:
            start, end = start.astimezone(UTC), end.astimezone(UTC)
        except OverflowError:
            raise ValueError("Invalid interval") from None
        if not timedelta() <= end - start <= timedelta(hours=24):
            raise ValueError("Invalid interval")
        return HistoryQuery(contract_id=self.id, since=start, until=end, limit=self.limit)


TOOLS: dict[str, tuple[type[Empty], str]] = {
    "verlauf": (
        History,
        "Veröffentlichungen eines Vertragsfelds, neueste zuerst, maximal 24 Stunden.",
    ),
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
    "unresolved",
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
                reason.get("code") if isinstance(reason, dict) else reason,
                _STATUS
                | set(ReasonCode)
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
    configuration = field.get("configuration")
    if isinstance(configuration, dict) and configuration.get("complete") is False:
        result["configuration"] = {
            "complete": False,
            "hints": [
                _label(hint.get("code"), {"catalog_assignment_missing"}) or "other"
                for hint in (configuration.get("hints") or [])[:8]
                if isinstance(hint, dict)
            ],
        }
    value = field.get("value")
    if include:
        if (
            value is None
            or type(value) is bool
            or type(value) is int
            or (type(value) is float and math.isfinite(value))
        ):
            result["value"] = value
        else:
            result["value_redacted"] = True
    return result


def _epoch_ref(value: Any) -> str | None:
    try:
        return sha256(UUID(value).bytes).hexdigest() if isinstance(value, str) else None
    except ValueError:
        return None


def _gap(entry: dict[str, Any]) -> dict[str, Any]:
    return {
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
        "epoch_ref": _epoch_ref(entry.get("epoch_id")),
    }


async def history_projection(store: Store, arguments: dict[str, Any]) -> dict[str, Any]:
    """Runs inside the read worker. Only the reduced result enters the job journal."""
    args = History.model_validate(arguments)
    query = args.query()
    page = await store.history("contract_state_history", query)
    gaps = await store.history("history_gap", query.model_copy(update={"contract_id": None}))
    items = []
    for row in page["items"][: args.limit]:
        if row.get("contract_id") != args.id:
            raise RuntimeError("Unexpected contract")
        field = (row.get("fields") or {}).get(args.field)
        seq = row.get("publication_seq")
        items.append(
            {
                "published_at": _timestamp(row.get("published_at")),
                "publication_seq": seq if type(seq) is int else None,
                "epoch_ref": _epoch_ref(row.get("epoch_id")),
                "field": _field(field, True) if isinstance(field, dict) else None,
            }
        )
    return {
        "id": args.id,
        "field": args.field,
        "items": items,
        "truncated": bool(page.get("next_cursor")),
        "gaps": [_gap(entry) for entry in gaps["items"][: args.limit]],
        "gaps_truncated": bool(gaps.get("next_cursor")),
    }


async def diagnose(
    runtime: Runtime, name: str, arguments: dict[str, Any], history: HistoryReader | None
) -> dict[str, Any]:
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
    if isinstance(args, History):
        args.query()
        if history is None:
            raise RuntimeError("History unavailable")
        current = state.peek("contract_state_current", args.id)
        if (
            not current
            or current.get("enabled") is False
            or args.field not in (current.get("fields") or {})
        ):
            raise ValueError("Field unavailable")
        epoch = state.epoch_id
        page = await history(args.model_dump())
        latest = runtime.state.peek("contract_state_current", args.id)
        if (
            not runtime.confirmed
            or not runtime.ready
            or runtime.state.epoch_id != epoch
            or not latest
            or latest.get("enabled") is False
            or args.field not in (latest.get("fields") or {})
        ):
            raise RuntimeError("Publication changed")
        return page
    if isinstance(args, Page):
        table = "history_gap" if name == "luecken" else "contract_state_current"
        # Bypass mutable row leases, like Runtime.snapshot. Bound work to one page.
        items = dict.items(state.tables[table])
        rows: list[dict[str, Any]] = []
        for key, entry in islice(items, args.offset, args.offset + args.limit):
            if name == "luecken":
                rows.append(_gap(entry))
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
        contract_publication_seq=row.get("publication_seq")
        if type(row.get("publication_seq")) is int
        else None,
        epoch_ref=_epoch_ref(row.get("epoch_id")),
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
