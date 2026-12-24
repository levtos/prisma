"""Store an unchanged answer as its difference from the last full row, without loss.

A new reading with the same meaning still changes evidence and times. Such a row
only confirms the one before it. The store keeps what differs; reading rebuilds the
identical document, so history, replay and evidence never see the shorter form.
"""

from collections import Counter
from collections.abc import Iterator
from datetime import datetime
from typing import Any

from .model import canonical

Row = dict[str, Any]

# What an answer means to a reader. A change here always writes a full row.
MEANING = ("status", "value", "quality", "reasons")
# May differ between an answer and its confirmation; everything else must be equal.
MOVING = {"computed_at", "published_at", "publication_seq", "fields", "evaluation", "state_machine"}
# Publication is the row's own time and sequence, so a confirmation need not repeat them.
STAMPS = ("computed_at", "published_at")
# Above this share of the full row the short form is not worth a second lookup.
WORTH_IT = 0.6
# One reading is the evidence of many fields; a text this long is worth a reference.
SHARED_LENGTH = 16
MARK = "~"


def history_key(contract_id: str, sequence: int) -> str:
    return f"{sequence}:{contract_id}"


def parse_key(key: str) -> tuple[str, int] | None:
    sequence, separator, contract_id = key.partition(":")
    return (contract_id, int(sequence)) if separator and sequence.isdecimal() else None


def confirms(base: Row, row: Row) -> bool:
    """Same value, status, quality and reasons under the same rule, revision and epoch."""
    if {k: v for k, v in base.items() if k not in MOVING} != {
        k: v for k, v in row.items() if k not in MOVING
    }:
        return False
    old, new = base["fields"], row["fields"]
    if old.keys() != new.keys() or any(
        old[name].get(part) != field.get(part) for name, field in new.items() for part in MEANING
    ):
        return False
    before, after = base.get("state_machine"), row.get("state_machine")
    return {k: v for k, v in (before or {}).items() if k != "evidence"} == {
        k: v for k, v in (after or {}).items() if k != "evidence"
    }


def difference(base: Row, row: Row) -> Row:
    """Changed values, changed parts and removed names, each only when present."""
    changed: Row = {}
    inside: Row = {}
    for key, value in row.items():
        if key in base and base[key] == value:
            continue  # 1, 1.0 and True are equal here; the proof in shorten() tells them apart
        if key in base and isinstance(value, dict) and isinstance(base[key], dict):
            inside[key] = difference(base[key], value)
        else:
            changed[key] = value
    removed = [key for key in base if key not in row]
    return {
        **({"set": changed} if changed else {}),
        **({"in": inside} if inside else {}),
        **({"drop": removed} if removed else {}),
    }


def rebuild(base: Row, patch: Row) -> Row:
    drop = set(patch.get("drop", ()))
    inside = patch.get("in", {})
    result = {
        key: rebuild(value, inside[key]) if key in inside else value
        for key, value in base.items()
        if key not in drop
    }
    result.update(patch.get("set", {}))
    return result


def _texts(value: Any) -> Iterator[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from _texts(item)
    elif isinstance(value, list):
        for item in value:
            yield from _texts(item)


def _replace(value: Any, names: dict[str, str]) -> Any:
    if isinstance(value, str):
        return names.get(value, value)
    if isinstance(value, dict):
        return {key: _replace(item, names) for key, item in value.items()}
    if isinstance(value, list):
        return [_replace(item, names) for item in value]
    return value


def share(patch: Row) -> Row:
    """Write each repeated long text once."""
    counted = Counter(_texts(patch))
    repeated = [text for text, n in counted.items() if n > 1 and len(text) >= SHARED_LENGTH]
    if not repeated or any(text.startswith(MARK) for text in counted):
        return patch
    names = {text: f"{MARK}{number}" for number, text in enumerate(repeated)}
    return {**_replace(patch, names), "shared": repeated}


def unshare(patch: Row) -> Row:
    if "shared" not in patch:
        return patch
    names = {f"{MARK}{number}": text for number, text in enumerate(patch["shared"])}
    return {key: _replace(value, names) for key, value in patch.items() if key != "shared"}


def shorten(base: Row, row: Row, at: datetime) -> Row | None:
    """The confirmation of ``base``, or None when ``row`` needs a full row of its own."""
    if not confirms(base, row):
        return None
    patch = difference(base, row)
    changed = patch.get("set", {})
    changed.pop("publication_seq", None)
    for name in STAMPS:
        if changed.get(name) == stamp(at):
            del changed[name]
        else:
            # The base has another time: say explicitly that this row differs from its own.
            changed[name] = row[name]
    if not changed:
        patch.pop("set", None)
    patch = share(patch)
    if len(canonical(patch)) > WORTH_IT * len(canonical(row)):
        return None
    # Never trust the short form unproven: a lossy row must not reach the database.
    if canonical(lengthen(base, patch, row["publication_seq"], at)) != canonical(row):
        return None
    return patch


def lengthen(base: Row, patch: Row, sequence: int, at: datetime) -> Row:
    patch = unshare(patch)
    row = rebuild(base, patch)
    named = patch.get("set", {})
    row["publication_seq"] = sequence
    for name in STAMPS:
        if name not in named:
            row[name] = stamp(at)
    return row


def stamp(at: datetime) -> str:
    """The JSON form pydantic gives a UTC time."""
    return at.isoformat().replace("+00:00", "Z")
