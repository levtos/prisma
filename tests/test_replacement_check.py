"""The comparison on the installation itself: it reads, counts and gives nothing away."""

import copy
import json
from datetime import UTC, datetime
from decimal import Decimal

import pytest

from core_contracts import replacement_check
from core_contracts.blueprint_changes import HUMAN, execute
from core_contracts.clock import FakeClock
from core_contracts.contract_types import type_registry
from core_contracts.evidence import Observation
from core_contracts.persistence import MemoryStore, PostgresStore
from core_contracts.quality import FieldValue
from core_contracts.rules.replacements import BLUEPRINTS
from core_contracts.runtime import Runtime
from tests.conftest import activate
from tests.equivalence import cases
from tests.test_postgres import MIGRATIONS
from tests.test_postgres import database as database


async def play(runtime, steps):
    """The recorded past: arrivals, gaps, waiting and restarts, as in the comparison."""
    number = 0
    for step in steps:
        number += 1
        runtime.clock.advance(0.25)  # Real readings never share one exact moment.
        if step["do"] == "advance":
            runtime.clock.advance(step["seconds"])
            await runtime.submit("tick")
        elif step["do"] == "restart":
            await runtime.stop()
            runtime = Runtime(runtime.store, runtime.clock, runtime.types)
            await runtime.start()
        else:
            now = runtime.clock.now_utc()
            row = dict(
                adapter="ha_state",
                observation_kind="live_change",
                ha_time_fired=now,
                ha_last_reported=now,
                received_at=now,
                epoch_id=runtime.state.epoch_id,
                ingest_seq=number,
                source_id="source." + step["source"],
                binding_id="binding." + step["source"],
                value_raw=step["value"],
            )
            await runtime.submit(
                "observation", Observation.model_validate({**row, **step.get("more", {})})
            )
    return runtime


def branch(report, type_id):
    return next(row for row in report["branches"] if row["type"] == type_id + "@1")


CASES = {
    "climate": (cases.climate, {name: rows for name, (_, rows) in cases.CLIMATE.items()}),
    "homeoffice": (cases.homeoffice, cases.ACTIVITY),
}


@pytest.fixture
async def recorded(runtime, request):
    build, values = CASES[getattr(request, "param", "climate")]
    await activate(runtime, build())
    last = await play(runtime, cases.sequence(values, 3, 120))
    yield last
    await last.stop()


async def run(runtime):
    return await execute(runtime, "equivalence", {}, HUMAN)


@pytest.mark.parametrize("recorded", CASES, indirect=True)
async def test_every_recorded_answer_is_rebuilt_and_equal(recorded):
    """Gaps, held values, refused readings and restarts included."""
    asked = {row.type_id for row in recorded.config.contracts} - {"test.bridge"}
    for row in (await run(recorded))["branches"]:
        if row["type"].split("@")[0] in asked:
            assert row["verdict"] == "equal" and row["compared"] > 20, row
            assert row["open"] == row["differences"] == {}
        else:
            assert row["verdict"] == "no_cases"


async def test_another_answer_is_found_and_its_kind_named(recorded, monkeypatch):
    """The dew point against the blueprint for water in the air: the same inputs, wrong rule."""
    monkeypatch.setitem(
        replacement_check.BLUEPRINTS, ("climate.dew_point", 1), "climate_absolute_humidity"
    )
    row = branch(await run(recorded), "climate.dew_point")
    assert row["verdict"] == "different" and 0 < row["different"] < row["compared"]
    assert row["differences"]["value"] == row["different"]
    assert row["differences"].keys() <= FieldValue.model_fields.keys()


async def test_what_cannot_be_rebuilt_stays_open(recorded):
    """A stored answer that the built-in rule does not give again proves nothing."""
    history = recorded.store.state.tables["contract_state_history"]
    answers = [r["fields"]["value"] for r in history.values() if r["contract_id"] == "climate.dew"]
    next(field for field in answers if field["status"] == "valid")["value"] += 1e-12
    row = branch(await run(recorded), "climate.dew_point")
    assert row["verdict"] == "incomplete" and row["open"] == {"stored_answer_not_rebuilt": 1}

    for key in [k for k, r in history.items() if r["contract_id"] == "climate.bridged"]:
        del history[key]
    row = branch(await run(recorded), "climate.absolute_humidity")
    assert row["verdict"] == "incomplete" and row["compared"] == 0
    assert row["open"].keys() == {"earlier_answer_missing"}


async def test_an_unbound_input_and_too_many_rows_are_named(runtime, monkeypatch):
    document = cases.homeoffice()
    next(r for r in document["contracts"] if r["contract_id"] == "activity.work")["inputs"].pop()
    await activate(runtime, document)
    row = branch(await run(runtime), "activity.homeoffice")
    assert row["open"]["incomplete_binding"] == 1 and row["verdict"] == "incomplete"
    monkeypatch.setattr(replacement_check, "PAGES", 0)
    assert "too_many_cases" in branch(await run(runtime), "activity.homeoffice")["open"]


async def test_nothing_is_written(recorded):
    before = copy.deepcopy(dict(recorded.state.tables))
    stored = copy.deepcopy(dict(recorded.store.state.tables))
    kept = {name: dict(getattr(recorded, name)) for name in ("_plans", "_structures", "latches")}
    clock, sequence = recorded.clock, recorded.state.publication_seq
    await run(recorded)
    assert dict(recorded.state.tables) == before
    assert dict(recorded.store.state.tables) == stored
    assert {name: dict(getattr(recorded, name)) for name in kept} == kept
    assert recorded.clock is clock and recorded.state.publication_seq == sequence


async def test_the_answer_holds_only_counts_and_codes(recorded):
    """Checked by shape: every text is a shipped name or a fixed code, all else a count."""
    config = recorded.config
    private = {c.contract_id for c in config.contracts} | {s.source_id for s in config.sources}
    private |= {b.adapter.ha_entity_id for b in config.bindings} | set(cases.CLIMATE)
    report = await run(recorded)
    assert report.keys() == {"days", "branches"}
    shipped = {f"{name}@{version}" for name, version in BLUEPRINTS}
    for row in report["branches"]:
        assert row["type"] in shipped and row["verdict"] in {"equal", "no_cases"}
        assert row["blueprint"].split("@")[0] in BLUEPRINTS.values()
        assert all(isinstance(row[name], int) for name in ("contracts", "compared", "different"))
        assert not private & {*row["open"], *row["differences"], *row}


def jsonb(value):
    """How PostgreSQL gives a document back: whole numbers written out, no minus zero."""
    if isinstance(value, dict):
        return {key: jsonb(item) for key, item in value.items()}
    if isinstance(value, list):
        return [jsonb(item) for item in value]
    if isinstance(value, float):
        return json.loads(format(Decimal(repr(value)) + 0, "f"))
    return value


async def test_numbers_come_back_as_the_database_writes_them(recorded, monkeypatch):
    """Found by the PostgreSQL test: a huge float returned as a whole number was not "equal"."""
    huge = -1.3135038945622034e42
    assert jsonb(huge) != huge
    assert replacement_check.written(jsonb(huge)) == replacement_check.written(huge)
    assert replacement_check.written(jsonb(huge)) != replacement_check.written(huge * (1 + 1e-15))
    assert replacement_check.written(True) is True

    def through_the_database(read):
        async def call(self, *args, **more):
            return jsonb(await read(self, *args, **more))

        return call

    for name in ("replay_page", "replay_evidence", "history"):
        monkeypatch.setattr(MemoryStore, name, through_the_database(getattr(MemoryStore, name)))
    for row in (await run(recorded))["branches"]:
        assert row["verdict"] == ("equal" if row["contracts"] else "no_cases"), row


@pytest.mark.postgres
async def test_the_real_database_gives_the_same_result(database):
    """The installation keeps its past in PostgreSQL, so the same cases must come out equal."""
    store = PostgresStore(database, MIGRATIONS, tls=False)
    await store.open()
    runtime = Runtime(store, FakeClock(datetime(2026, 1, 1, 12, tzinfo=UTC)), type_registry())
    try:
        await runtime.start()
        build, values = CASES["climate"]
        await activate(runtime, build())
        runtime = await play(runtime, cases.sequence(values, 3, 120))
        report = await run(runtime)
        for row in report["branches"]:
            wanted = "no_cases" if row["type"] == "activity.homeoffice@1" else "equal"
            assert row["verdict"] == wanted, row
    finally:
        await runtime.stop()
        await store.close()
