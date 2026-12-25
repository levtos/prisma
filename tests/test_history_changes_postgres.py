"""The history in one answer tells the same story as every stored row (#343, #344)."""

import json
import random
from datetime import timedelta
from time import perf_counter

import pytest

from core_contracts.api import history_origins
from core_contracts.clock import FakeClock
from core_contracts.history import timestamp
from core_contracts.history_changes import (
    MOST_NUMBERS,
    ChangesQuery,
    EventsQuery,
    changes_in_memory,
    events_in_memory,
)
from core_contracts.model import canonical

from .load.household import START, build, closed, opened, report_minutes
from .test_history_postgres import everything
from .test_postgres import database  # noqa: F401

pytestmark = pytest.mark.postgres
FULL = "contract_state_history"
OBSERVATIONS = "source_observation_history"
ONE = "load.consumer"


async def tables(store):
    return {
        table: {row.pop("id"): row for row in await everything(store, table)}
        for table in (FULL, OBSERVATIONS, "history_gap")
    }


def spoken(rows, name):
    """What a field said over time, read from every single row."""
    said = []
    for row in rows:
        field = row["fields"][name]
        new = (field["status"], canonical(field["value"]), field["quality"])
        if not said or said[-1][1] != new:
            said.append((timestamp(row), new))
    return said


@pytest.fixture
async def lived(database):  # noqa: F811
    clock = FakeClock(START)
    await build(database, clock, 20, 12)
    runtime, store = await opened(database, clock)
    number = 0
    for value in (2, 2, 4, 4, 4, 2, 2):
        clock.advance(300)
        number += 1
        await report_minutes(runtime, value, number)
    await runtime.submit("gap", "ha_disconnect")
    clock.advance(30)
    await closed(runtime, store)
    runtime, store = await opened(database, clock)
    for value in (2, 7, 7):
        clock.advance(300)
        number += 1
        await report_minutes(runtime, value, number)
    yield runtime, store, clock
    await closed(runtime, store)


async def test_the_answer_holds_every_change_of_the_stored_rows(lived):
    runtime, store, clock = lived
    stored = await tables(store)
    origins = history_origins(runtime.config)
    rows = sorted(
        (row for row in stored[FULL].values() if row["contract_id"] == ONE),
        key=lambda row: row["publication_seq"],
    )
    end = clock.now_utc() + timedelta(seconds=1)
    whole = await store.history_changes(
        ChangesQuery(contract_id=ONE, since=START - timedelta(days=1), until=end), origins
    )
    for name, item in whole["fields"].items():
        assert [
            (point["at"], (point["status"], canonical(point["value"]), point["quality"]))
            for point in item["points"]
            if point["status"]
        ][0] == (spoken(rows, name)[0][0].isoformat(), spoken(rows, name)[0][1])
        # Reasons alone are a change as well, so the answer may name more moments, never fewer.
        moments = {point["at"] for point in item["points"]}
        assert {at.isoformat() for at, _ in spoken(rows, name)} <= moments
    # The contract went on answering while Home Assistant was away.
    assert {gap["reason"] for gap in whole["gaps"]} == {"process_restart"}
    assert all(gap["at"] <= gap["until"] for gap in whole["gaps"])
    kinds = {cause["kind"] for causes in whole["causes"] for cause in causes}
    assert "source" in kinds

    borders = [timestamp(row) for row in rows]
    for since in (borders[1], borders[2] + timedelta(seconds=1), borders[-2]):
        for until in (borders[-1], end):
            query = ChangesQuery(contract_id=ONE, since=since, until=until)
            assert await store.history_changes(query, origins) == json.loads(
                json.dumps(changes_in_memory(stored, query, origins))
            )

            def told(answer):
                """The edge may stem from a confirmation, which the stored change stands for."""
                edge = {
                    kind: sorted(
                        (row.get("contract_id") or row["binding_id"], canonical(row.get("fields")))
                        for row in rows
                    )
                    for kind, rows in answer["edge"].items()
                }
                return {**answer, "edge": edge}

            events = EventsQuery(since=since, until=until)
            assert told(await store.history_events(events)) == told(
                json.loads(json.dumps(events_in_memory(stored, events)))
            )


async def test_the_state_at_the_left_edge_comes_from_before_the_window(lived):
    runtime, store, clock = lived
    now = clock.now_utc()
    answer = await store.history_changes(
        ChangesQuery(contract_id=ONE, since=now, until=now + timedelta(hours=1)),
        history_origins(runtime.config),
    )
    points = answer["fields"]["result"]["points"]
    assert len(points) == 1 and points[0]["at"] < now.isoformat()
    assert points[0]["status"] == "valid" and "cause" not in points[0]
    # The interruption ended long before, so nothing is missing in this window.
    assert answer["gaps"] == []


async def test_a_week_of_eleven_thousand_rows_keeps_its_extremes(lived, capsys):
    runtime, store, clock = lived
    template = json.loads(
        await store.writer.fetchval(
            f"SELECT payload FROM {FULL} WHERE payload->>'contract_id'=$1 ORDER BY at DESC LIMIT 1",
            ONE,
        )
    )
    first = START + timedelta(days=10)
    numbers = random.Random(343)
    rows, level = [], 50.0
    for index in range(11_000):
        at = (first + timedelta(seconds=54 * index)).isoformat()
        level += numbers.uniform(-1, 1)
        row = json.loads(json.dumps(template))
        row |= {"publication_seq": 1_000_000 + index, "published_at": at, "computed_at": at}
        value = row["fields"]["result"]
        value["value"] = -900 if index == 4_321 else 900 if index == 8_765 else round(level, 3)
        if index in {2_000, 6_000}:
            value |= {"status": "unknown", "value": None, "quality": "unavailable"}
        rows.append((f"{row['publication_seq']}:{ONE}", canonical(row)))
    await store.writer.executemany(f"INSERT INTO {FULL}(key,payload) VALUES($1,$2::jsonb)", rows)
    query = ChangesQuery(contract_id=ONE, since=first, until=first + timedelta(days=7))
    begun = perf_counter()
    answer = await store.history_changes(query, history_origins(runtime.config))
    spent = perf_counter() - begun
    with capsys.disabled():
        size = len(json.dumps(answer))
        print(f"\n7 days, 11000 rows: {spent:.2f} s, {size / 1000:.0f} kB")
    item = answer["fields"]["result"]
    values = [point["value"] for point in item["points"]]
    assert item["thinned"] and len(values) < MOST_NUMBERS + 10
    assert {-900, 900} <= set(values)
    assert [point["status"] for point in item["points"]].count("unknown") == 2
    assert values[-1] == json.loads(rows[-1][1])["fields"]["result"]["value"]


async def test_a_door_in_the_morning_is_found_behind_a_day_of_measurements(lived, capsys):
    """#345: only the newest 200 rows of all contracts were read, and the door was gone."""
    runtime, store, clock = lived
    template = json.loads(
        await store.writer.fetchval(
            f"SELECT payload FROM {FULL} WHERE payload->>'contract_id'=$1 ORDER BY at DESC LIMIT 1",
            ONE,
        )
    )
    day = START + timedelta(days=20)
    field = {**template["fields"]["result"], "reasons": [], "status": "valid"}

    def row(contract, seq, minutes, value, health="healthy"):
        at = (day + timedelta(minutes=minutes)).isoformat()
        document = {
            **template,
            "contract_id": contract,
            "publication_seq": seq,
            "published_at": at,
            "computed_at": at,
            "contract_health": health,
            "fields": {"value": {**field, "value": value, "since_at": at}},
        }
        return f"{seq}:{contract}", canonical(document)

    rows = [
        row("synthetic.door", 1, -600, "closed"),
        row("synthetic.door", 2_000_000, 60, "open"),
        row("synthetic.door", 2_000_001, 61, "closed"),
        row("synthetic.fault", 3, -30, 1, "degraded"),
        row("synthetic.fault", 2_000_002, 90, 1),
    ]
    rows += [
        row(f"synthetic.meter{index % 60}", 3_000_000 + index, 120 + index / 20, index)
        for index in range(20_000)
    ]
    await store.writer.executemany(f"INSERT INTO {FULL}(key,payload) VALUES($1,$2::jsonb)", rows)
    query = EventsQuery(since=day, until=day + timedelta(days=1))
    begun = perf_counter()
    answer = await store.history_events(query)
    with capsys.disabled():
        print(f"\nevents of one day, 20000 rows: {perf_counter() - begun:.2f} s")
    told = [
        (item["contract_id"], item["fields"]["value"]["value"])
        for item in answer["contracts"]
        if "meter" not in item["contract_id"]
    ]
    assert told == [
        ("synthetic.fault", 1),
        ("synthetic.door", "closed"),
        ("synthetic.door", "open"),
    ]
    assert len(answer["contracts"]) == 60 + 3
    edge = {
        item["contract_id"]: (item["contract_health"], item["fields"]["value"]["value"])
        for item in answer["edge"]["contracts"]
    }
    assert edge == {"synthetic.door": ("healthy", "closed"), "synthetic.fault": ("degraded", 1)}
    assert answer["earlier"] is True

    short = await store.history_events(query.model_copy(update={"limit": 61}))
    # Too much for one answer: it covers less time and says so.
    assert len(short["contracts"]) == 61 and short["earlier"]
    assert short["since"] == short["contracts"][-1]["published_at"] > day.isoformat()
