"""A yes that outlasts short pauses of its signal, chosen per contract (#345).

A coffee machine heats up again and again, a shower is turned off for a moment. The answer
begins with the first signal and ends only once the signal has been gone for the chosen time.
"""

from datetime import datetime, timedelta
from typing import Any

from .quality import FieldValue

# The answer itself. Facts beside it keep saying what is measured.
HELD_FIELD = "value"


def hold_answer(
    fields: dict[str, FieldValue], node: dict[str, Any], seconds: int | None, now: datetime
) -> dict[str, FieldValue]:
    """Keep the yes while its time runs; the end is stored with the contract and survives a start."""
    field = fields.get(HELD_FIELD)
    if seconds is None or field is None or field.status == "not_applicable":
        node.pop("hold", None)
        return fields
    if field.usable(now) and field.value is True:
        node["hold"] = {"until": None}
        return fields
    if "hold" not in node:
        return fields
    until = hold_due(node) or now + timedelta(seconds=seconds)
    if until <= now:
        node.pop("hold")
        return fields
    node["hold"] = {"until": until.isoformat()}
    if not field.usable(now) or field.value is not False:
        # Nobody knows what the signal does: that is said, and the time keeps running.
        return fields
    return {**fields, HELD_FIELD: field.model_copy(update={"value": True, "since_at": None})}


def hold_due(node: dict[str, Any]) -> datetime | None:
    until = (node.get("hold") or {}).get("until")
    return datetime.fromisoformat(until) if until else None
