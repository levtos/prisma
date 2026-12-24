"""An unchanged answer is stored as its difference and read back as the same document."""

import copy
from datetime import UTC, datetime

import pytest

from core_contracts.history_rows import (
    confirms,
    history_key,
    lengthen,
    parse_key,
    shorten,
    stamp,
    unshare,
)
from core_contracts.model import canonical

AT = datetime(2026, 1, 1, 12, tzinfo=UTC)
LATER = datetime(2026, 1, 1, 12, 0, 13, 250000, tzinfo=UTC)


def answer(seq=7, at=AT, **field):
    value = {
        "status": "valid",
        "value": 21.5,
        "quality": "healthy",
        "reasons": [],
        "evidence": [f"v2:installation:epoch:binding.a:{seq}:x"],
        "measured_at": stamp(at),
        "since_at": stamp(AT),
        **field,
    }
    return {
        "contract_id": "room.temperature",
        "type": {"id": "test.echo", "version": 1},
        "fields": {"value": value, "note": {**value, "value": "x" * 400}},
        "state_machine": None,
        "computed_at": stamp(at),
        "published_at": stamp(at),
        "publication_seq": seq,
        "registry_revision": 3,
        "epoch_id": "epoch",
        "evaluation": {"start": {"slot": [1, 2]}, "lineage": {"a": "b"}, "event": f"e{seq}"},
    }


def round_trip(base, row, at=LATER):
    patch = shorten(base, row, at)
    assert patch is not None
    assert canonical(lengthen(copy.deepcopy(base), patch, row["publication_seq"], at)) == canonical(
        row
    )
    return patch


def test_a_confirmation_keeps_only_what_moved():
    base, row = answer(), answer(8, LATER)
    before = copy.deepcopy((base, row))
    patch = round_trip(base, row)
    assert patch["shared"] == [row["fields"]["value"]["evidence"][0], stamp(LATER)]
    patch = unshare(patch)
    assert patch["in"]["fields"]["in"]["value"]["set"].keys() == {"evidence", "measured_at"}
    assert patch["in"]["evaluation"] == {"set": {"event": "e8"}}
    assert "set" not in patch, "time and sequence belong to the row, not to its payload"
    assert (base, row) == before
    assert len(canonical(patch)) < len(canonical(row)) / 2


def test_a_text_that_looks_like_a_reference_survives():
    base, row = answer(), answer(8, LATER)
    row["evaluation"]["event"] = "~0"
    assert "shared" not in round_trip(base, row)


def test_added_and_removed_names_and_other_times_survive():
    base, row = answer(), answer(8, LATER)
    base["fields"]["value"]["valid_until"] = stamp(LATER)
    row["evaluation"]["origin"] = "tick"
    row["computed_at"] = stamp(AT)
    round_trip(base, row)


@pytest.mark.parametrize(
    "change",
    [
        {"value": 22},
        {"status": "held"},
        {"quality": "degraded"},
        {"reasons": [{"code": "stale"}]},
    ],
)
def test_a_changed_meaning_is_always_a_full_row(change):
    assert shorten(answer(), answer(8, LATER, **change), LATER) is None


def test_an_equal_number_of_another_kind_is_not_silently_replaced():
    base, row = answer(value=1), answer(8, LATER, value=1.0)
    assert confirms(base, row)
    assert shorten(base, row, LATER) is None


@pytest.mark.parametrize("key", ["epoch_id", "registry_revision", "type"])
def test_another_epoch_revision_or_rule_is_a_full_row(key):
    assert shorten(answer(), {**answer(8, LATER), key: "other"}, LATER) is None


def test_keys():
    assert parse_key(history_key("a:b", 12)) == ("a:b", 12)
    assert parse_key("no-key") is None
