"""Replaceable measurements wait for a fixed date; everything else is calculated at once.

A blueprint may ask for a minimum interval between two calculations. The first value starts
one. Later numbers of the same standing wait for the next date, and only the newest of them
counts then; further values never move that date. A change of quality, a state, a text or a
due date is no replaceable measurement. Nothing here is stored: a start calculates anyway.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from .quality import FieldValue

type Limits = tuple[float, float]


@dataclass(frozen=True)
class Pace:
    """The start of the last calculation, its inputs, and until when newer ones wait."""

    at: datetime
    inputs: Mapping[str, FieldValue]
    due: datetime | None = None


def standing(inputs: Mapping[str, FieldValue]) -> dict[str, Any]:
    """Everything but the size of a measurement."""
    return {
        name: (
            field.status,
            field.quality,
            field.plausibility,
            field.configuration,
            [reason.code for reason in field.reasons],
            None if type(field.value) in (int, float) else field.value,
        )
        for name, field in inputs.items()
    }


def waits_until(
    pace: Pace,
    limits: Limits,
    inputs: Mapping[str, FieldValue],
    published: Mapping[str, Mapping[str, Any]],
    now: datetime,
    *,
    strained: bool,
) -> datetime | None:
    """The fixed date of the next calculation, or None to calculate now."""
    if standing(inputs) != standing(pace.inputs):
        return None
    due = pace.due
    if due is None:
        interval, longest = limits
        due = pace.at + timedelta(seconds=interval)
        if strained and due > now:
            due = max(due, now + timedelta(seconds=longest))
    # A published answer is renewed before it expires, never after.
    ends = (
        datetime.fromisoformat(end)
        for field in published.values()
        for name in ("valid_until", "held_until")
        if (end := field.get(name))
    )
    due = min([due, *ends])
    return due if due > now else None


def requested_inputs(
    pace: Pace, inputs: Mapping[str, FieldValue], now: datetime
) -> Mapping[str, FieldValue]:
    """The inputs a finished calculation was asked for, while they still hold."""
    if standing(inputs) != standing(pace.inputs) or any(
        field.status in ("valid", "held") and not field.usable(now)
        for field in pace.inputs.values()
    ):
        return inputs
    return pace.inputs
