"""Publication-level value intervals; producer-owned clocks retain their meaning."""

from datetime import datetime
from typing import Any

from .numeric_equivalence import equivalent
from .quality import FieldValue


def track_fields(
    fields: dict[str, FieldValue],
    previous: dict[str, Any],
    now: datetime,
    *,
    compatible: bool,
    restoring: bool,
) -> dict[str, FieldValue]:
    result = {}
    for name, field in fields.items():
        if field.since_at is not None:
            result[name] = field
            continue
        old = previous.get(name, {}) if compatible else {}
        same = old.get("status") == field.status and equivalent(old.get("value"), field.value)
        since = None
        if same and old.get("since_at"):
            try:
                candidate = datetime.fromisoformat(old["since_at"])
                if candidate.tzinfo is not None and candidate <= now:
                    since = candidate
            except TypeError, ValueError:
                pass
        # A restore interruption proves neither a fresh value nor the onset of
        # a newly held/unknown interval. A later genuine evaluation starts it.
        if restoring and field.status != "valid":
            if field.status != "held" or not same:
                since = None
        elif since is None and not (
            same
            and old.get("since_at") is None
            and field.status in {"unknown", "held", "unresolved"}
        ):
            since = now
        result[name] = field.model_copy(update={"since_at": since})
    return result


ANSWERED = frozenset({"valid", "not_applicable"})


def resume_fields(
    fields: dict[str, FieldValue],
    previous: dict[str, Any],
    lifecycle: dict[str, Any],
    *,
    compatible: bool,
    restoring: bool,
) -> tuple[dict[str, FieldValue], dict[str, Any]]:
    """Give an answer its beginning back when it is the same before and after a restart (#346).

    A restart leaves most answers unknown until their sources have reported again. The last
    answer waits meanwhile (``resume``); the first real one after it continues or replaces it.
    ``resumed`` remembers the beginning Prisma can prove itself: contracts that measure how
    long something lasts must not count the interruption.
    """
    waiting = dict(lifecycle.get("resume", {}))
    resumed = dict(lifecycle.get("resumed", {}))
    if restoring:
        waiting |= {
            name: {key: old.get(key) for key in ("status", "value", "since_at")}
            for name, old in previous.items()
            if old.get("status") in ANSWERED and old.get("since_at")
        }
    if not compatible or not (waiting or resumed):
        return fields, {}
    result = dict(fields)
    left: dict[str, Any] = {}
    kept: dict[str, Any] = {}
    for name in waiting.keys() | resumed.keys():
        field = fields.get(name)
        if field is None:
            continue
        old = waiting.get(name)
        if field.status not in ANSWERED:
            if old:
                left[name] = old
            continue
        if old is None:
            # The same answer as before keeps the beginning it was given back.
            before = previous.get(name, {})
            old = {**before, "since_at": resumed[name]["since_at"]}
            if field.since_at is None or field.since_at.isoformat() not in resumed[name].values():
                continue
        begun = datetime.fromisoformat(old["since_at"])
        if old.get("status") != field.status or not equivalent(old.get("value"), field.value):
            continue
        proven = datetime.fromisoformat(resumed[name]["proven"]) if name in resumed else None
        own = proven if field.since_at == begun and proven else field.since_at
        if own is None or begun < own:
            result[name] = field.model_copy(update={"since_at": begun})
            if own is not None:
                kept[name] = {"since_at": old["since_at"], "proven": own.isoformat()}
    return result, {
        **({"resume": left} if left else {}),
        **({"resumed": kept} if kept else {}),
    }
